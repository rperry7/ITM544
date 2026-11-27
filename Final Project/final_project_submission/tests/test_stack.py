"""Offline Python boot and least-privilege policy checks."""
import pytest
from stack.config import Settings
from stack.boot import build_bootstrap
from stack.infra import policy_for

@pytest.fixture
def cfg():
    return Settings.from_values({'AWS_REGION':'us-east-2','AZ_A':'us-east-2a','AZ_B':'us-east-2b',
      'AMI_ID':'ami-demo','INSTANCE_TYPE':'t3.micro','KEY_NAME':'demo-key',
      'APP_SECURITY_GROUP_ID':'sg-demo','CONTACT_EMAIL':'student@example.com',
      'SES_SENDER':'student@example.com'},'.')

def test_boot_python_only(cfg):
    for tier in ('weather','advisor'):
        code=build_bootstrap(cfg,tier,'http://example:8081','itmo544-final-demo')
        assert code.startswith('#!/usr/bin/python3')
        assert '#!/bin/bash' not in code
        assert 'GEMINI_API_KEY' not in code
        assert len(code.encode())<=16384
        compile(code,'boot','exec')

def test_exact_iam_resources(cfg):
    for tier in ('weather','advisor'):
        policy=policy_for(tier,'123456789012',cfg)
        assert all('*' not in str(s['Resource']) and '*' not in str(s['Action']) for s in policy['Statement'])
    weather=str(policy_for('weather','123456789012',cfg))
    assert 'ses:SendEmail' not in weather and 'ssm:GetParameter' not in weather
    advisor=str(policy_for('advisor','123456789012',cfg))
    assert 'ses:SendEmail' in advisor and 'ssm:GetParameter' in advisor


def test_settings_require_valid_regions(cfg):
    with pytest.raises(ValueError):Settings.from_values({**cfg.values,'AZ_B':cfg.AZ_A})
