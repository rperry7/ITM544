"""Make a safe final_project/.env from lab06/.env without modifying Lab 06."""
from pathlib import Path
from stack.config import DEFAULTS,read_env
import argparse

CARRY=('AWS_REGION','AZ_A','AZ_B','AMI_ID','INSTANCE_TYPE','KEY_NAME','APP_SECURITY_GROUP_ID',
       'AWS_PROFILE','CONTACT_EMAIL','GEMINI_PARAM_NAME')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab06_folder',help='Path to the unmodified original lab06 folder')
    args=p.parse_args()
    source=Path(args.lab06_folder).expanduser().resolve()/'.env'
    if not source.exists():raise SystemExit('Lab 06 .env not found: '+str(source))
    target=Path(__file__).resolve().parent/'.env'
    if target.exists():raise SystemExit('final_project/.env already exists. Nothing was overwritten.')
    previous=read_env(source)
    selected={k:previous[k] for k in CARRY if k in previous and previous[k]}
    values={**DEFAULTS,**selected}
    values['SES_SENDER']=selected.get('CONTACT_EMAIL','')
    header='# Final project, derived from Lab 06. No secret API key belongs here.\n'
    header+='# SES_SENDER must be verified using the AWS SES console before demo.\n'
    target.write_text(header+''.join(f'{k}={v}\n' for k,v in values.items()),encoding='utf-8')
    try:target.chmod(0o600)
    except OSError:pass
    print('Created private final_project/.env. Original Lab 06 file unchanged.')
    print('Review CONTACT_EMAIL, SES_SENDER, AWS_PROFILE and GEMINI_MODEL before deployment.')
if __name__=='__main__':main()
