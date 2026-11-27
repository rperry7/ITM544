"""Live tests. Run only after deployed with INTEGRATION_* environment variables."""
import json,os,time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from datetime import datetime,timedelta
import pytest

@pytest.mark.integration
def test_weather_and_advisor_health_and_live_zip():
    weather=os.getenv('INTEGRATION_WEATHER_URL');advisor=os.getenv('INTEGRATION_ADVISOR_URL')
    if not weather or not advisor:
        from pathlib import Path
        from stack.config import read_env
        p=Path(__file__).resolve().parents[1]/'stack_outputs.env'
        if p.exists():
            values=read_env(p);weather=weather or values.get('WEATHER_URL');advisor=advisor or values.get('ADVISOR_URL')
    if not weather or not advisor:pytest.skip('Deploy first, or set integration URLs')
    for base,tier in ((weather,'weather'),(advisor,'advisor')):
        with urlopen(base+'/health',timeout=10) as response:
            assert json.load(response)['tier']==tier
    dt=(datetime.today()+timedelta(days=1)).date().isoformat()
    params=urlencode({'zip':'60616','date':dt})
    for n in range(2):
        with urlopen(weather+'/weather?'+params,timeout=25) as response:
            data=json.load(response)
        assert set(data['periods'])=={'Morning','Night'}
        assert all('temperature' in v and 'rain' in v and 'snow' in v for v in data['periods'].values())
        if n==1:assert data['cache'] in ('hit','miss')
    try:urlopen(weather+'/weather?zip=M5V%203L9&date='+dt,timeout=10)
    except HTTPError as e:assert e.code==400
    else:pytest.fail('Non-US ZIP accepted')

