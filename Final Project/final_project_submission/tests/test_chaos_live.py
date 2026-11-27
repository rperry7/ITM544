"""Live failure-injection tests. Never run without explicit ALLOW_CHAOS=1."""
import json
import os
import time
from datetime import datetime,timedelta,timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import pytest
from stack.clients import AwsClients
from stack.config import Settings,read_env

ROOT=os.path.dirname(os.path.dirname(__file__))

def setup():
    if os.getenv('ALLOW_CHAOS')!='1':pytest.skip('Set ALLOW_CHAOS=1 to perform real AWS disruption')
    cfg=Settings.from_file(os.path.join(ROOT,'.env'))
    out=read_env(os.path.join(ROOT,'stack_outputs.env'))
    return cfg,AwsClients.create(cfg.region,cfg.AWS_PROFILE or None),out

@pytest.mark.chaos
def test_open_meteo_outage_fallback_and_cleanup():
    cfg,aws,out=setup()
    dt=(datetime.today()+timedelta(days=2)).date().isoformat()
    # Delete only the dedicated test key so it cannot bypass fault injection via cache.
    zipcode='72701'
    aws.dynamodb.delete_item(TableName=cfg.FACTS_TABLE,Key={'id':{'S':f'facts:{zipcode}:{dt}'}})
    key={'id':{'S':'chaos:open_meteo_disabled'}}
    payload=json.dumps({'expires':int(time.time()+120)})
    try:
        aws.dynamodb.put_item(TableName=cfg.USAGE_TABLE,Item={**key,'payload':{'S':payload},
            'expires_at':{'N':str(int(time.time()+120))}})
        url=out['WEATHER_URL']+'/weather?'+urlencode({'zip':zipcode,'date':dt})
        with pytest.raises(HTTPError) as caught:urlopen(url,timeout=25)
        assert caught.value.code==502
    finally:
        aws.dynamodb.delete_item(TableName=cfg.USAGE_TABLE,Key=key)

@pytest.mark.chaos
def test_gemini_cap_rule_based_fallback_and_restore():
    cfg,aws,out=setup()
    dt=(datetime.today()+timedelta(days=1)).date().isoformat()
    key={'id':{'S':'gemini:'+datetime.now(timezone.utc).date().isoformat()}}
    old=aws.dynamodb.get_item(TableName=cfg.USAGE_TABLE,Key=key).get('Item')
    aws.dynamodb.delete_item(TableName=cfg.REPORTS_TABLE,
        Key={'id':{'S':f'report:60616:{dt}:neutral'}})
    try:
        aws.dynamodb.put_item(TableName=cfg.USAGE_TABLE,Item={**key,
            'count':{'N':cfg.GEMINI_DAILY_CAP},'expires_at':{'N':str(int(time.time()+172800))}})
        form=urlencode({'date':dt,'zip':'60616','gender':'neutral','email':cfg.CONTACT_EMAIL}).encode()
        req=Request(out['ADVISOR_URL']+'/report',data=form,method='POST',headers={
            'Content-Type':'application/x-www-form-urlencoded'})
        with urlopen(req,timeout=40) as response:page=response.read().decode()
        assert 'rule-based fallback' in page
    finally:
        if old:aws.dynamodb.put_item(TableName=cfg.USAGE_TABLE,Item=old)
        else:aws.dynamodb.delete_item(TableName=cfg.USAGE_TABLE,Key=key)

@pytest.mark.chaos
def test_weather_asg_recovery_time():
    cfg,aws,out=setup()
    groups=aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[cfg.WEATHER_ASG_NAME])['AutoScalingGroups']
    if not groups or not groups[0]['Instances']:pytest.skip('No live weather instance')
    old=groups[0]['Instances'][0]['InstanceId'];started=time.monotonic()
    aws.autoscaling.terminate_instance_in_auto_scaling_group(InstanceId=old,ShouldDecrementDesiredCapacity=False)
    deadline=time.monotonic()+480
    tg=aws.elbv2.describe_target_groups(Names=[cfg.WEATHER_TG_NAME])['TargetGroups'][0]['TargetGroupArn']
    while time.monotonic()<deadline:
        new=aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[cfg.WEATHER_ASG_NAME])['AutoScalingGroups'][0]['Instances']
        ids={x['InstanceId'] for x in new if x['InstanceId']!=old}
        health=aws.elbv2.describe_target_health(TargetGroupArn=tg)['TargetHealthDescriptions']
        if any(x['Target']['Id'] in ids and x['TargetHealth']['State']=='healthy' for x in health):
            print('Weather tier ASG recovery elapsed seconds:',round(time.monotonic()-started,1))
            return
        time.sleep(10)
    pytest.fail('Weather ASG did not become ALB-healthy within 480 seconds')
