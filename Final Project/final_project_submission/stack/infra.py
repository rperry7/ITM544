"""Idempotent Python-only two-tier AWS infrastructure from the Lab 06 pattern."""
from __future__ import annotations
import base64
import io
import json
import time
import zipfile
from .boot import APP_FILES
from botocore.exceptions import ClientError
from .network import default_vpc_id,subnet_in_az,find_security_group
from .util import error_code
from .boot import build_bootstrap


def absent(call,*codes):
    try:return call()
    except ClientError as e:
        if error_code(e) in codes:return None
        raise

def policy_for(tier,account,cfg,bucket=None):
    """IAM only for exact tables, sender identity and a single secret."""
    region=cfg.region
    arn=lambda name:f'arn:aws:dynamodb:{region}:{account}:table/{name}'
    if not bucket:bucket=bucket_name(cfg,account)
    if tier=='weather':
        statements=[{'Effect':'Allow','Action':['dynamodb:GetItem','dynamodb:PutItem'],
            'Resource':arn(cfg.FACTS_TABLE)},
            {'Effect':'Allow','Action':['dynamodb:GetItem'],'Resource':arn(cfg.USAGE_TABLE)}]
    elif tier=='advisor':
        statements=[{'Effect':'Allow','Action':['dynamodb:GetItem','dynamodb:PutItem'],
            'Resource':arn(cfg.REPORTS_TABLE)},
            {'Effect':'Allow','Action':['dynamodb:GetItem','dynamodb:PutItem','dynamodb:UpdateItem','dynamodb:DeleteItem'],
            'Resource':arn(cfg.USAGE_TABLE)},
            {'Effect':'Allow','Action':['ssm:GetParameter'],
            'Resource':f"arn:aws:ssm:{region}:{account}:parameter{cfg.GEMINI_PARAM_NAME}"},
            {'Effect':'Allow','Action':['ses:SendEmail'],
            'Resource':f'arn:aws:ses:{region}:{account}:identity/{cfg.SES_SENDER}'}]
    else:raise ValueError('Unknown tier')
    statements.append({'Effect':'Allow','Action':['s3:GetObject'],
          'Resource':f'arn:aws:s3:::{bucket}/weather-advisor/code.zip'})
    return {'Version':'2012-10-17','Statement':statements}


def bucket_name(cfg, account):
    """Globally unique project-owned S3 deployment bucket; no secrets in its name."""
    return cfg.values.get('APP_CODE_BUCKET') or f'itmo544-final-{account}-{cfg.region}'

def ensure_code_archive(aws,cfg,bucket):
    """Create a private artifact bucket; upload only the four expected Python files."""
    try:aws.s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if error_code(exc) not in ('404','NoSuchBucket','NotFound'):raise
        params={'Bucket':bucket}
        if cfg.region!='us-east-1':params['CreateBucketConfiguration']={'LocationConstraint':cfg.region}
        aws.s3.create_bucket(**params)
    aws.s3.put_public_access_block(Bucket=bucket,PublicAccessBlockConfiguration={
        'BlockPublicAcls':True,'IgnorePublicAcls':True,'BlockPublicPolicy':True,'RestrictPublicBuckets':True})
    aws.s3.put_bucket_encryption(Bucket=bucket,ServerSideEncryptionConfiguration={
        'Rules':[{'ApplyServerSideEncryptionByDefault':{'SSEAlgorithm':'AES256'}}]})
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for filename in APP_FILES:
            archive.write(cfg.root/filename,arcname=filename)
    aws.s3.put_object(Bucket=bucket,Key='weather-advisor/code.zip',Body=data.getvalue(),ServerSideEncryption='AES256')

def delete_code_archive(aws,bucket):
    """Delete the one deployment artifact, then the owned empty bucket."""
    absent(lambda:aws.s3.delete_object(Bucket=bucket,Key='weather-advisor/code.zip'),'NoSuchBucket')
    absent(lambda:aws.s3.delete_bucket(Bucket=bucket),'NoSuchBucket')

def ensure_table(aws,name,wait=True):
    found=absent(lambda:aws.dynamodb.describe_table(TableName=name),'ResourceNotFoundException')
    if found is None:
        aws.dynamodb.create_table(TableName=name,AttributeDefinitions=[{'AttributeName':'id','AttributeType':'S'}],
            KeySchema=[{'AttributeName':'id','KeyType':'HASH'}],BillingMode='PAY_PER_REQUEST')
    if wait:aws.dynamodb.get_waiter('table_exists').wait(TableName=name,WaiterConfig={'Delay':5,'MaxAttempts':40})
    status=aws.dynamodb.describe_time_to_live(TableName=name).get('TimeToLiveDescription',{}).get('TimeToLiveStatus')
    if status not in ('ENABLING','ENABLED'):
        aws.dynamodb.update_time_to_live(TableName=name,TimeToLiveSpecification={'Enabled':True,'AttributeName':'expires_at'})

def ensure_role(aws,role,profile,policy):
    if not absent(lambda:aws.iam.get_role(RoleName=role),'NoSuchEntity'):
        aws.iam.create_role(RoleName=role,AssumeRolePolicyDocument=json.dumps({
            'Version':'2012-10-17','Statement':[{'Effect':'Allow',
              'Principal':{'Service':'ec2.amazonaws.com'},'Action':'sts:AssumeRole'}]}))
    if not absent(lambda:aws.iam.get_instance_profile(InstanceProfileName=profile),'NoSuchEntity'):
        aws.iam.create_instance_profile(InstanceProfileName=profile)
    current=aws.iam.get_instance_profile(InstanceProfileName=profile)['InstanceProfile']
    if role not in [r['RoleName'] for r in current.get('Roles',[])]:
        aws.iam.add_role_to_instance_profile(InstanceProfileName=profile,RoleName=role)
    aws.iam.put_role_policy(RoleName=role,PolicyName=role+'-policy',PolicyDocument=json.dumps(policy))

def ingress(aws,group,port,source=None,cidr=None,remove=False):
    perm={'IpProtocol':'tcp','FromPort':int(port),'ToPort':int(port)}
    if source:perm['UserIdGroupPairs']=[{'GroupId':source}]
    else:perm['IpRanges']=[{'CidrIp':cidr}]
    func=aws.ec2.revoke_security_group_ingress if remove else aws.ec2.authorize_security_group_ingress
    try:func(GroupId=group,IpPermissions=[perm])
    except ClientError as e:
        if error_code(e) not in ('InvalidPermission.Duplicate','InvalidPermission.NotFound','InvalidGroup.NotFound'):raise

def ensure_security(aws,cfg,vpc):
    alb_sg=find_security_group(aws,cfg.ALB_SG_NAME,vpc)
    if not alb_sg:
        alb_sg=aws.ec2.create_security_group(GroupName=cfg.ALB_SG_NAME,
                  Description='Final Weather Advisor ALB only',VpcId=vpc)['GroupId']
    for port in (cfg.ADVISOR_LISTENER_PORT,cfg.WEATHER_LISTENER_PORT):
        ingress(aws,alb_sg,port,cidr='0.0.0.0/0')
    ingress(aws,cfg.APP_SECURITY_GROUP_ID,cfg.APP_PORT,cidr='0.0.0.0/0',remove=True)
    ingress(aws,cfg.APP_SECURITY_GROUP_ID,cfg.APP_PORT,source=alb_sg)
    return alb_sg

def group_arn(aws,name):
    obj=absent(lambda:aws.elbv2.describe_target_groups(Names=[name]),'TargetGroupNotFound')
    return obj['TargetGroups'][0]['TargetGroupArn'] if obj else None

def ensure_target(aws,name,vpc,port):
    arn=group_arn(aws,name)
    if arn:return arn
    out=aws.elbv2.create_target_group(Name=name,Protocol='HTTP',Port=int(port),VpcId=vpc,
      TargetType='instance',HealthCheckProtocol='HTTP',HealthCheckPath='/health',
      HealthCheckIntervalSeconds=15,HealthCheckTimeoutSeconds=5,
      HealthyThresholdCount=2,UnhealthyThresholdCount=2)
    return out['TargetGroups'][0]['TargetGroupArn']

def alb_info(aws,name):
    obj=absent(lambda:aws.elbv2.describe_load_balancers(Names=[name]),'LoadBalancerNotFound')
    return obj['LoadBalancers'][0] if obj else None

def ensure_alb(aws,cfg,subnets,sg,wait=True):
    alb=alb_info(aws,cfg.ALB_NAME)
    if not alb:
        alb=aws.elbv2.create_load_balancer(Name=cfg.ALB_NAME,Subnets=subnets,
          SecurityGroups=[sg],Scheme='internet-facing',Type='application')['LoadBalancers'][0]
    if wait:aws.elbv2.get_waiter('load_balancer_available').wait(LoadBalancerArns=[alb['LoadBalancerArn']],WaiterConfig={'Delay':15,'MaxAttempts':40})
    return alb_info(aws,cfg.ALB_NAME) or alb

def ensure_listener(aws,alb,port,target):
    ls=aws.elbv2.describe_listeners(LoadBalancerArn=alb).get('Listeners',[])
    for listener in ls:
        if listener['Port']==int(port):
            # Idempotent reconcile if previous run pointed to another target.
            action=listener['DefaultActions'][0]
            if action.get('TargetGroupArn')!=target:
                aws.elbv2.modify_listener(ListenerArn=listener['ListenerArn'],
                    DefaultActions=[{'Type':'forward','TargetGroupArn':target}])
            return
    aws.elbv2.create_listener(LoadBalancerArn=alb,Protocol='HTTP',Port=int(port),
        DefaultActions=[{'Type':'forward','TargetGroupArn':target}])

def ensure_launch_template(aws,cfg,tier,script):
    name=getattr(cfg,tier.upper()+'_LT_NAME')
    profile=getattr(cfg,tier.upper()+'_PROFILE_NAME')
    data={'ImageId':cfg.AMI_ID,'InstanceType':cfg.INSTANCE_TYPE,'KeyName':cfg.KEY_NAME,
      'SecurityGroupIds':[cfg.APP_SECURITY_GROUP_ID],'IamInstanceProfile':{'Name':profile},
      'UserData':base64.b64encode(script.encode()).decode(),
      'TagSpecifications':[{'ResourceType':'instance','Tags':[{'Key':'Name','Value':'final-'+tier}]}]}
    obj=absent(lambda:aws.ec2.describe_launch_templates(LaunchTemplateNames=[name]),'InvalidLaunchTemplateName.NotFoundException')
    if obj is None:
        aws.ec2.create_launch_template(LaunchTemplateName=name,LaunchTemplateData=data)
        return
    current=aws.ec2.describe_launch_template_versions(LaunchTemplateName=name,Versions=['$Latest'])['LaunchTemplateVersions'][0]
    if all(current['LaunchTemplateData'].get(k)==v for k,v in data.items()):return
    v=aws.ec2.create_launch_template_version(LaunchTemplateName=name,
          SourceVersion=str(current['VersionNumber']),LaunchTemplateData=data)['LaunchTemplateVersion']['VersionNumber']
    aws.ec2.modify_launch_template(LaunchTemplateName=name,DefaultVersion=str(v))

def ensure_asg(aws,cfg,tier,target,subnets):
    name=getattr(cfg,tier.upper()+'_ASG_NAME');lt=getattr(cfg,tier.upper()+'_LT_NAME')
    groups=aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[name])['AutoScalingGroups']
    if groups:return
    aws.autoscaling.create_auto_scaling_group(AutoScalingGroupName=name,
      LaunchTemplate={'LaunchTemplateName':lt,'Version':'$Latest'},MinSize=1,MaxSize=1,
      DesiredCapacity=1,VPCZoneIdentifier=','.join(subnets),TargetGroupARNs=[target],
      HealthCheckType='ELB',HealthCheckGracePeriod=180,
      Tags=[{'ResourceId':name,'ResourceType':'auto-scaling-group','Key':'Name',
             'Value':'final-'+tier,'PropagateAtLaunch':True}])

def create_stack(aws,cfg,wait=True,sleep=time.sleep):
    """Create tables first, then IAM, ALB, templates and ASGs; reusable/idempotent."""
    if not absent(lambda:aws.ssm.get_parameter(Name=cfg.GEMINI_PARAM_NAME),'ParameterNotFound'):
        raise ValueError('Gemini key missing in SSM. Reuse your existing Lab 06 key or set it with set_gemini_key.py.')
    acct=aws.sts.get_caller_identity()['Account']
    bucket=bucket_name(cfg,acct)
    ensure_code_archive(aws,cfg,bucket)
    for name in (cfg.FACTS_TABLE,cfg.REPORTS_TABLE,cfg.USAGE_TABLE):ensure_table(aws,name,wait=wait)
    for tier in ('weather','advisor'):
        ensure_role(aws,getattr(cfg,tier.upper()+'_ROLE_NAME'),
                    getattr(cfg,tier.upper()+'_PROFILE_NAME'),policy_for(tier,acct,cfg,bucket))
    if wait:sleep(12)
    vpc=default_vpc_id(aws)
    subnets=[subnet_in_az(aws,vpc,az) for az in (cfg.AZ_A,cfg.AZ_B)]
    alb_sg=ensure_security(aws,cfg,vpc)
    targets={tier:ensure_target(aws,getattr(cfg,tier.upper()+'_TG_NAME'),vpc,cfg.APP_PORT)
             for tier in ('weather','advisor')}
    alb=ensure_alb(aws,cfg,subnets,alb_sg,wait=wait)
    for tier in ('weather','advisor'):
        ensure_listener(aws,alb['LoadBalancerArn'],getattr(cfg,tier.upper()+'_LISTENER_PORT'),targets[tier])
    w_url=f"http://{alb['DNSName']}:{cfg.WEATHER_LISTENER_PORT}"
    for tier in ('weather','advisor'):
        script=build_bootstrap(cfg,tier,w_url,bucket)
        ensure_launch_template(aws,cfg,tier,script)
        ensure_asg(aws,cfg,tier,targets[tier],subnets)
    return {'ALB_DNS_NAME':alb['DNSName'],'WEATHER_URL':w_url,
        'ADVISOR_URL':f"http://{alb['DNSName']}:{cfg.ADVISOR_LISTENER_PORT}",
        'CREATED_AT_EPOCH':str(int(time.time()))}

def delete_stack(aws,cfg,wait=True,sleep=time.sleep):
    """Delete owned resources, tolerating already-deleted entries."""
    for tier in ('advisor','weather'):
        name=getattr(cfg,tier.upper()+'_ASG_NAME')
        if aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[name])['AutoScalingGroups']:
            absent(lambda:aws.autoscaling.delete_auto_scaling_group(AutoScalingGroupName=name,ForceDelete=True),'ValidationError')
            if wait:
                for attempt in range(60):
                    if not aws.autoscaling.describe_auto_scaling_groups(AutoScalingGroupNames=[name])['AutoScalingGroups']:break
                    if attempt==59:raise TimeoutError('Could not delete ASG '+name)
                    sleep(10)
    alb=alb_info(aws,cfg.ALB_NAME)
    if alb:
        for listener in aws.elbv2.describe_listeners(LoadBalancerArn=alb['LoadBalancerArn']).get('Listeners', []):
            absent(lambda a=listener['ListenerArn']:aws.elbv2.delete_listener(ListenerArn=a),
                   'ListenerNotFound', 'LoadBalancerNotFound')
        aws.elbv2.delete_load_balancer(LoadBalancerArn=alb['LoadBalancerArn'])
        if wait:aws.elbv2.get_waiter('load_balancers_deleted').wait(LoadBalancerArns=[alb['LoadBalancerArn']],WaiterConfig={'Delay':15,'MaxAttempts':40})
    for tier in ('advisor','weather'):
        arn=group_arn(aws,getattr(cfg,tier.upper()+'_TG_NAME'))
        if arn:
            for attempt in range(20):
                try:
                    aws.elbv2.delete_target_group(TargetGroupArn=arn)
                    break
                except ClientError as e:
                    if error_code(e)=='TargetGroupNotFound': break
                    if error_code(e)!='ResourceInUse' or attempt==19: raise
                    sleep(5)
    vpc=default_vpc_id(aws)
    alb_sg=find_security_group(aws,cfg.ALB_SG_NAME,vpc)
    if alb_sg:
        ingress(aws,cfg.APP_SECURITY_GROUP_ID,cfg.APP_PORT,source=alb_sg,remove=True)
        for attempt in range(20):
            try:aws.ec2.delete_security_group(GroupId=alb_sg);break
            except ClientError as e:
                if error_code(e)=='InvalidGroup.NotFound':break
                if error_code(e)!='DependencyViolation' or attempt==19:raise
                sleep(10)
    for tier in ('advisor','weather'):
        lt=getattr(cfg,tier.upper()+'_LT_NAME')
        absent(lambda n=lt:aws.ec2.delete_launch_template(LaunchTemplateName=n),
               'InvalidLaunchTemplateName.NotFoundException')
        role=getattr(cfg,tier.upper()+'_ROLE_NAME');profile=getattr(cfg,tier.upper()+'_PROFILE_NAME')
        absent(lambda:aws.iam.remove_role_from_instance_profile(InstanceProfileName=profile,RoleName=role),'NoSuchEntity')
        absent(lambda:aws.iam.delete_instance_profile(InstanceProfileName=profile),'NoSuchEntity')
        absent(lambda:aws.iam.delete_role_policy(RoleName=role,PolicyName=role+'-policy'),'NoSuchEntity')
        absent(lambda:aws.iam.delete_role(RoleName=role),'NoSuchEntity')
    for table in (cfg.FACTS_TABLE,cfg.REPORTS_TABLE,cfg.USAGE_TABLE):
        if absent(lambda t=table:aws.dynamodb.describe_table(TableName=t),'ResourceNotFoundException'):
            aws.dynamodb.delete_table(TableName=table)
            if wait:aws.dynamodb.get_waiter('table_not_exists').wait(TableName=table,WaiterConfig={'Delay':5,'MaxAttempts':45})
    bucket=bucket_name(cfg,aws.sts.get_caller_identity()['Account'])
    delete_code_archive(aws,bucket)
    return True
