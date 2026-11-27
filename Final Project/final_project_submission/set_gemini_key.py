"""Interactive encrypted SSM key setup. Never stores or prints the actual key."""
import getpass
from stack.config import Settings
from stack.clients import AwsClients

def main():
    cfg=Settings.from_file()
    value=getpass.getpass('Paste your Google Gemini API key (input hidden): ').strip()
    if not value:raise SystemExit('No key provided; nothing changed.')
    aws=AwsClients.create(cfg.region,cfg.AWS_PROFILE or None)
    aws.ssm.put_parameter(Name=cfg.GEMINI_PARAM_NAME,Value=value,Type='SecureString',Overwrite=True)
    print('Encrypted Gemini key saved in AWS SSM Parameter Store: '+cfg.GEMINI_PARAM_NAME)
    value=None
if __name__=='__main__':main()
