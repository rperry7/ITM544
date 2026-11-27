"""Offline deterministic app tests. Does not contact AWS or any public API."""
from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from weather_advisor.logic import (validate_zip,validate_date,validate_gender,validate_email,
    classify_rain,classify_snow,aggregate,validate_advice,fallback,safe,BadInput,extract_nws_summary)
from weather_advisor.server import Handler

@pytest.mark.parametrize('value',['M5V 3L9','SW1A 1AA','6061','123456','abcde','',
                                '60616<script>',' 60616','0000-0','22222'*100])
def test_non_us_zip_rejected(value):
    with pytest.raises(BadInput):validate_zip(value)

@pytest.mark.parametrize('value',['60616','00501','99999'])
def test_five_digit_zip_format_accepted(value):assert validate_zip(value)==value

def test_email_gender_validation():
    assert validate_email(' Test@Example.Com ')=='test@example.com'
    assert validate_gender('neutral')=='neutral'
    for value in ('other','female<script>',''):
        with pytest.raises(BadInput):validate_gender(value)
    for value in ('a@b','a<@example.com','a'*300+'@example.com'):
        with pytest.raises(BadInput):validate_email(value)

def test_dates_across_dst():
    now=datetime(2026,3,8,9,0,tzinfo=ZoneInfo('UTC'))
    assert validate_date('2026-03-08','America/Chicago',now)=='2026-03-08'
    assert validate_date('2026-03-14','America/Chicago',now)=='2026-03-14'
    with pytest.raises(BadInput):validate_date('2026-03-15','America/Chicago',now)
    with pytest.raises(BadInput):validate_date('2026-02-29','America/Chicago',now)
    with pytest.raises(BadInput):validate_date('2026-03-06','America/Chicago',now)

@pytest.mark.parametrize('rate,prob,expected',[(0,None,'No'),(0.01,None,'Mild'),(7.59,None,'Mild'),
  (7.6,None,'Heavy'),(7.61,None,'Heavy'),(None,55,'Mild'),
  (None,0,'No'),(None,None,'Not available')])
def test_rain_boundaries(rate,prob,expected):assert classify_rain(rate,prob)==expected

@pytest.mark.parametrize('rate,expected',[(0,'No'),(0.1,'Mild'),(2.49,'Mild'),(2.5,'Heavy'),
 (2.51,'Heavy'),(None,'Not available')])
def test_snow_boundaries(rate,expected):assert classify_snow(rate)==expected

def sample(date='2026-11-23'):
    ts=[f'{date}T{h:02d}:00' for h in range(24)]
    return {'timezone':'America/Chicago','hourly':{
      'time':ts,'temperature_2m':[50]*24,'wind_speed_10m':[9]*24,
      'visibility':[9000]*24,'uv_index':[0]*24,'relative_humidity_2m':[40]*24,
      'rain':[0]*24,'snowfall':[0]*24,'precipitation_probability':[0]*24}}

def test_aggregate_all_ten_outputs_two_periods():
    m=sample();m['hourly']['rain'][6]=8.0;m['hourly']['snowfall'][18]=3.0
    rows=aggregate(m,'2026-11-23')
    assert set(rows)=={'Morning','Night'}
    assert rows['Morning']['hours_covered']==6
    assert rows['Night']['hours_covered']==6
    assert rows['Morning']['rain']=='Heavy'
    assert rows['Night']['snow']=='Heavy'
    assert rows['Morning']['temperature']==50.0
    assert rows['Night']['visibility']==5.6
    assert len(rows['Morning']['sources'])>=7
    assert set(fallback(rows)['Morning'])=={'roads','dressing','accessories'}

def test_missing_field_never_zero():
    m=sample();del m['hourly']['uv_index']
    data=aggregate(m,'2026-11-23')
    assert data['Morning']['uv'] is None
    assert data['Night']['uv'] is None


def test_nws_period_text_and_missing():
    f={'properties':{'periods':[{'startTime':'2026-11-23T06:00:00-06:00',
       'endTime':'2026-11-23T12:00:00-06:00','shortForecast':'Sunny'}]}}
    assert extract_nws_summary(f,'2026-11-23')=={'Morning':'Sunny','Night':None}

def test_gemini_output_contract():
    good={'Morning':{'roads':'Wet roads.','dressing':'Wear layers.','accessories':'Umbrella.'},
          'Night':{'roads':'Take care.','dressing':'Warm jacket.','accessories':'Gloves.'}}
    assert validate_advice(good)==good
    import copy
    bad=copy.deepcopy(good);bad['Morning']['roads']='<script>alert(1)</script>'
    with pytest.raises(ValueError):validate_advice(bad)
    bad=copy.deepcopy(good);bad['Night']['accessories']=42
    with pytest.raises(ValueError):validate_advice(bad)
    bad=copy.deepcopy(good);bad['Morning']['roads']='A'*221
    with pytest.raises(ValueError):validate_advice(bad)
    with pytest.raises(ValueError):validate_advice('not json')

def test_html_escaping():assert '&lt;img' in safe('<img src=x>')

def test_plain_email_report_has_one_recipient_report_only():
    rows=aggregate(sample(),'2026-11-23')
    report={'city':'Chicago','state':'IL','date':'2026-11-23','timezone':'America/Chicago',
        'advice_source':'rule-based fallback','periods':rows,'advice':fallback(rows)}
    output=Handler.report_text(report)
    assert 'Night:' in output and 'Morning:' in output
    assert 'other@example.com' not in output

def test_fallback_clothing_categories_affect_dressing():
    p=aggregate(sample(),'2026-11-23')
    assert fallback(p,'menswear')['Morning']['dressing'] != fallback(p,'womenswear')['Morning']['dressing']
