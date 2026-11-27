"""Actual moto tests run when moto has been installed from requirements.txt."""
import pytest

moto=pytest.importorskip('moto')
from moto import mock_aws
import boto3
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from unittest.mock import patch
from weather_advisor.services import Store

@mock_aws
def test_atomic_daily_gemini_cap_and_rate():
    ddb=boto3.client('dynamodb',region_name='us-east-2',aws_access_key_id='testing',aws_secret_access_key='testing')
    for name in ('facts','reports','usage'):
        ddb.create_table(TableName=name,AttributeDefinitions=[{'AttributeName':'id','AttributeType':'S'}],
           KeySchema=[{'AttributeName':'id','KeyType':'HASH'}],BillingMode='PAY_PER_REQUEST')
    s=Store(ddb,'facts','reports','usage')
    original_update = ddb.update_item
    lock = Lock()
    def atomic_moto_update(**kwargs):
        with lock:
            return original_update(**kwargs)
    with patch.object(ddb, 'update_item', side_effect=atomic_moto_update):
        with ThreadPoolExecutor(max_workers=8) as workers:
            checks=list(workers.map(lambda _:s.increment('gemini:today',3),range(12)))
    assert sum(checks)==3
    s.put('facts','facts:60616:date',{'temp':40},60)
    assert s.get('facts','facts:60616:date')=={'temp':40}

@mock_aws
def test_email_consent_isolated_and_one_time():
    import hashlib,json,secrets,time
    ddb=boto3.client('dynamodb',region_name='us-east-2',aws_access_key_id='testing',aws_secret_access_key='testing')
    for name in ('facts','reports','usage'):
        ddb.create_table(TableName=name,AttributeDefinitions=[{'AttributeName':'id','AttributeType':'S'}],
           KeySchema=[{'AttributeName':'id','KeyType':'HASH'}],BillingMode='PAY_PER_REQUEST')
    s=Store(ddb,'facts','reports','usage')
    def make_entry(email,code):
        key='verify:report:'+hashlib.sha256(email.encode()).hexdigest()
        salt=secrets.token_hex(8)
        s.put('usage',key,{'salt':salt,'hash':hashlib.sha256((salt+code).encode()).hexdigest(),
                        'expires':int(time.time()+600),'state':'issued'},600)
        return key
    a=make_entry('a@example.com','123456')
    b=make_entry('b@example.com','654321')
    assert not s.claim_code(a,'654321')
    assert s.claim_code(a,'123456')
    assert not s.claim_code(a,'123456')
    assert s.claim_code(b,'654321')
    assert not s.claim_code(b,'123456')
