"""Reproducible estimated cost ledger; does not claim an AWS bill."""
import json,time
from pathlib import Path
from stack.config import Settings,read_env

def main():
    cfg=Settings.from_file()
    p=Path('budget_sessions.json');sessions=json.loads(p.read_text()) if p.exists() else []
    out=Path('stack_outputs.env')
    if out.exists():
        started=int(read_env(out).get('CREATED_AT_EPOCH',0))
        if started:sessions=sessions+[{'start':started,'end':int(time.time()),'active':True}]
    hours=sum(max(0,s['end']-s['start']) for s in sessions)/3600
    rate=float(cfg.values.get('STACK_ESTIMATED_HOURLY_USD','0.07'))
    print('Weather Advisor stack estimated running hours:',round(hours,3))
    print('Assumed hourly stack cost (USD):',round(rate,4))
    print('Estimated infrastructure cost (USD):',round(hours*rate,3))
    count=None
    if out.exists():
        try:
            from datetime import datetime,timezone
            from stack.clients import AwsClients
            aws=AwsClients.create(cfg.region,cfg.AWS_PROFILE or None)
            key='gemini:'+datetime.now(timezone.utc).date().isoformat()
            item=aws.dynamodb.get_item(TableName=cfg.USAGE_TABLE,Key={'id':{'S':key}}).get('Item',{})
            count=int(item.get('count',{'N':'0'})['N'])
            Path('evidence').mkdir(exist_ok=True)
            Path('evidence/gemini_count.json').write_text(json.dumps({'utc_date':key.split(':',1)[1],'count':count}))
        except Exception as exc:print('Unable to read live Gemini counter:',type(exc).__name__)
    else:
        cp=Path('evidence/gemini_count.json')
        if cp.exists():
            try:count=json.loads(cp.read_text()).get('count')
            except (OSError,ValueError):pass
    print('Gemini daily calls counted:',count if count is not None else 'unknown; run budget.py while deployed')
    print('Gemini price assumption: free tier only, subject to account limits.')
    print('SES: request count and actual charges must be checked in AWS Billing.')
    print('This estimate excludes any unexpected charge and is not the AWS invoice.')
    print('Budget target: under $2 total. Delete stack after each work session.')
if __name__=='__main__':main()
