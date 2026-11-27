"""Deploy the two-tier Weather Advisor stack. Run only after offline tests pass."""
from pathlib import Path
import argparse,json,time
from stack.clients import AwsClients
from stack.config import Settings,read_env
from stack.infra import create_stack

def main():
    p=argparse.ArgumentParser();p.add_argument('--env',default='.env');args=p.parse_args()
    cfg=Settings.from_file(args.env)
    clients=AwsClients.create(cfg.region,cfg.AWS_PROFILE or None)
    out_file=cfg.root/'stack_outputs.env'
    old=read_env(out_file) if out_file.exists() else {}
    out=create_stack(clients,cfg)
    if old.get('CREATED_AT_EPOCH'):out['CREATED_AT_EPOCH']=old['CREATED_AT_EPOCH']
    out_file.write_text(''.join(f'{k}={v}\n' for k,v in out.items()),encoding='utf-8')
    print('Advisor:',out['ADVISOR_URL'])
    print('Weather:',out['WEATHER_URL'])
    print('Deployment created. Check that both target groups are healthy before integration testing.')
if __name__=='__main__':main()
