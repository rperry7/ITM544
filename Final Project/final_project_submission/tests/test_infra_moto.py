"""Graduate-level moto infrastructure build/idempotence/teardown checks."""
import pytest
moto=pytest.importorskip('moto')
from moto import mock_aws
import boto3
from stack.clients import AwsClients
from stack.config import Settings
from stack.infra import create_stack,delete_stack,policy_for
from pathlib import Path

@mock_aws
def test_full_create_idempotent_then_delete():
    cfg=Settings.from_values({'AWS_REGION':'us-east-2','AZ_A':'us-east-2a','AZ_B':'us-east-2b',
      'AMI_ID':'ami-12345678','INSTANCE_TYPE':'t3.micro','KEY_NAME':'classroom-key',
      'APP_SECURITY_GROUP_ID':'placeholder','CONTACT_EMAIL':'student@example.com',
      'SES_SENDER':'student@example.com','ALB_NAME':'test-final-alb',
      'ALB_SG_NAME':'test-final-alb-sg','WEATHER_ROLE_NAME':'test-final-weather-role',
      'ADVISOR_ROLE_NAME':'test-final-advisor-role',
      'WEATHER_PROFILE_NAME':'test-final-weather-profile','ADVISOR_PROFILE_NAME':'test-final-advisor-profile',
      'WEATHER_ASG_NAME':'test-final-weather-asg','ADVISOR_ASG_NAME':'test-final-advisor-asg',
      'WEATHER_TG_NAME':'test-final-weather-tg','ADVISOR_TG_NAME':'test-final-advisor-tg',
      'WEATHER_LT_NAME':'test-final-weather-lt','ADVISOR_LT_NAME':'test-final-advisor-lt',
      'FACTS_TABLE':'test-final-facts','REPORTS_TABLE':'test-final-reports',
      'USAGE_TABLE':'test-final-usage','GEMINI_PARAM_NAME':'/test-final/gemini'},
      root=Path(__file__).resolve().parents[1])
    aws=AwsClients.create(cfg.region)
    vpcs=aws.ec2.describe_vpcs(Filters=[{'Name':'isDefault','Values':['true']}])['Vpcs']
    if vpcs:vpc=vpcs[0]['VpcId']
    else:vpc=aws.ec2.create_default_vpc()['Vpc']['VpcId']
    for idx,az in enumerate(('us-east-2a','us-east-2b'),1):
        found=aws.ec2.describe_subnets(Filters=[{'Name':'vpc-id','Values':[vpc]},
            {'Name':'availability-zone','Values':[az]}])['Subnets']
        if not found:aws.ec2.create_subnet(VpcId=vpc,CidrBlock=f'10.0.{idx}.0/24',AvailabilityZone=az)
    sg=aws.ec2.create_security_group(GroupName='test-final-app-sg',Description='app',VpcId=vpc)['GroupId']
    cfg=Settings.from_values({**cfg.values,'APP_SECURITY_GROUP_ID':sg},root=cfg.root)
    aws.ssm.put_parameter(Name=cfg.GEMINI_PARAM_NAME,Value='fake-key-only-for-moto',Type='SecureString')
    first=create_stack(aws,cfg,wait=False,sleep=lambda _:None)
    second=create_stack(aws,cfg,wait=False,sleep=lambda _:None)
    assert first['ALB_DNS_NAME']==second['ALB_DNS_NAME']
    for table in (cfg.FACTS_TABLE,cfg.REPORTS_TABLE,cfg.USAGE_TABLE):
        item=aws.dynamodb.describe_table(TableName=table)['Table']
        assert item['BillingModeSummary']['BillingMode']=='PAY_PER_REQUEST'
    group=aws.ec2.describe_security_groups(GroupIds=[sg])['SecurityGroups'][0]
    ports=[p for p in group['IpPermissions'] if p['IpProtocol']=='tcp' and p['FromPort']==3000]
    assert not any(x.get('IpRanges') for x in ports)
    assert delete_stack(aws,cfg,wait=False,sleep=lambda _:None) is True
