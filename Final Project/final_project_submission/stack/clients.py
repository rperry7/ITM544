"""Typed-ish central creation of AWS service clients."""
from dataclasses import dataclass
import boto3

@dataclass
class AwsClients:
    ec2:object;iam:object;elbv2:object;autoscaling:object;dynamodb:object;ssm:object;sts:object;ses:object;s3:object
    @classmethod
    def create(cls,region,profile=None):
        settings={'region_name':region}
        if profile:settings['profile_name']=profile
        s=boto3.session.Session(**settings)
        return cls(**{name:s.client(name) for name in cls.__dataclass_fields__})
