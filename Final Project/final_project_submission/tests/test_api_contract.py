"""Parsing tests against public API recordings. Run capture_api_evidence.py first."""
from pathlib import Path
import json
import pytest
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from weather_advisor.logic import aggregate,extract_nws_summary

DATA=Path(__file__).resolve().parents[1]/'evidence'/'api_contract'

@pytest.mark.parametrize('source,essential',[('zip','places'),('nws_points','properties'),
    ('nws_forecast','properties'),('nws_grid','properties'),('open_meteo','hourly')])
def test_real_api_shape(source,essential):
    f=DATA/(source+'.json')
    if not f.exists():pytest.skip('Run python capture_api_evidence.py on a networked machine')
    payload=json.loads(f.read_text())
    assert essential in payload


def test_open_meteo_recorded_sample_aggregation():
    f=DATA/'open_meteo.json'
    if not f.exists():pytest.skip('Real Open-Meteo recording not yet captured')
    data=json.loads(f.read_text())
    selected=(datetime.now(ZoneInfo(data['timezone'])).date()+timedelta(days=1)).isoformat()
    result=aggregate(data,selected)
    assert all(result[p]['hours_covered']>=1 for p in result)
