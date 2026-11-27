"""Explicitly authorized chaos operations for a live deployed Weather Advisor.

All operations run in Python/boto3, are bounded, and use exact named resources.
"""
import argparse,time
from datetime import datetime,timezone
from stack.clients import AwsClients
from stack.config import Settings

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=['weather-outage-on','weather-outage-off','gemini-cap','terminate-weather'],required=True)
    p.add_argument('--confirm',action='store_true',help='Required for disruptive AWS changes')
    args=p.parse_args()
    if not args.confirm:raise SystemExit('Add --confirm only when you are ready for a controlled live chaos demonstration.')
    cfg=Settings.from_file();aws=AwsClients.create(cfg.region,cfg.AWS_PROFILE or None)
    if args.mode=='weather-outage-on':
        until=int(time.time()+180)
        import json
        aws.dynamodb.put_item(TableName=cfg.USAGE_TABLE,Item={'id':{'S':'chaos:open_meteo_disabled'},
            'payload':{'S':json.dumps({'expires':until})},'expires_at':{'N':str(until)}})
        print('Weather source outage enabled for at most 180 seconds; run --mode weather-outage-off after capturing evidence.')
    elif args.mode=='weather-outage-off':
        aws.dynamodb.delete_item(TableName=cfg.USAGE_TABLE,Key={'id':{'S':'chaos:open_meteo_disabled'}})
        print('Weather source outage flag removed.')
    elif args.mode=='gemini-cap':
        today=datetime.now(timezone.utc).date().isoformat()
        aws.dynamodb.put_item(TableName=cfg.USAGE_TABLE,Item={'id':{'S':'gemini:'+today},
            'count':{'N':cfg.GEMINI_DAILY_CAP},'expires_at':{'N':str(int(time.time()+86400*2))}})
        print('Gemini daily cap reached for UTC date '+today+'. New report keys use fallback; restart tomorrow to reset the daily cap.')
    elif args.mode=='terminate-weather':
        asg=aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[cfg.WEATHER_ASG_NAME])['AutoScalingGroups']
        if not asg or not asg[0]['Instances']:raise SystemExit('Weather Auto Scaling Group not running.')
        iid=asg[0]['Instances'][0]['InstanceId']
        started=time.monotonic()
        aws.autoscaling.terminate_instance_in_auto_scaling_group(InstanceId=iid,ShouldDecrementDesiredCapacity=False)
        print('Weather EC2 instance terminated to test ASG recovery. Old instance:',iid)
        deadline=time.monotonic()+480
        while time.monotonic()<deadline:
            group=aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[cfg.WEATHER_ASG_NAME])['AutoScalingGroups'][0]
            replacements=[x['InstanceId'] for x in group.get('Instances',[]) if x['InstanceId']!=iid]
            if replacements and any(x['LifecycleState']=='InService' and x['HealthStatus']=='Healthy' and x['InstanceId'] in replacements for x in group['Instances']):
                print('New instance in service:',replacements[0],'; elapsed seconds:',round(time.monotonic()-started,1))
                print('Also confirm the ALB weather target group is healthy before recording the recovery SLO result.')
                return
            time.sleep(8)
        raise SystemExit('Recovery still pending after 480 seconds; inspect target group health and cloud-init.')
if __name__=='__main__':main()
