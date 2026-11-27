"""Remove all Weather Advisor AWS resources owned by final_project."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,time
from stack.clients import AwsClients
from stack.config import Settings,read_env
from stack.infra import delete_stack

def main():
    p=argparse.ArgumentParser();p.add_argument('--env',default='.env');args=p.parse_args()
    cfg=Settings.from_file(args.env)
    started=cfg.root/'stack_outputs.env'
    timestamp=int(read_env(started).get('CREATED_AT_EPOCH',0)) if started.exists() else 0
    delete_stack(AwsClients.create(cfg.region,cfg.AWS_PROFILE or None),cfg)
    if timestamp:
        path=cfg.root/'budget_sessions.json'
        try: sessions=json.loads(path.read_text())
        except (OSError,ValueError):sessions=[]
        sessions.append({'start':timestamp,'end':int(time.time())})
        path.write_text(json.dumps(sessions,indent=2))
    started.unlink(missing_ok=True)
    print('Deleted final-project ASGs, EC2, ALB, target groups, roles and DynamoDB tables.')
    print('Reused Lab 06 SSM Gemini key and original app security group were preserved.')
if __name__=='__main__':main()
