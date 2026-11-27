"""Capture REAL public API responses to meet the project's source-evidence requirement.

This command needs ordinary internet access but no AWS credentials or Gemini key.
The output contains only public forecast/ZIP details, not personal input.
"""
from datetime import datetime,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo
from urllib.error import HTTPError
import json
import time
from stack.config import Settings
from weather_advisor.logic import aggregate

ROOT=Path(__file__).resolve().parent
DEST=ROOT/'evidence'/'api_contract'

def request(url,ua):
    with urlopen(Request(url,headers={'User-Agent':ua,'Accept':'application/json'}),timeout=12) as r:
        raw=r.read(3_500_001)
        if len(raw)>3_500_000:raise ValueError('Oversize API response')
        return json.loads(raw)

def main():
    cfg=Settings.from_file()
    ua='(ITMO 544 project evidence, '+cfg.CONTACT_EMAIL+')'
    zip_code='60616'
    loc=request('https://api.zippopotam.us/us/'+zip_code,ua)
    place=loc['places'][0]
    lat=float(place['latitude']);lon=float(place['longitude'])
    point=request(f'https://api.weather.gov/points/{lat:.4f},{lon:.4f}',ua)
    props=point['properties']
    forecast=request(props['forecast'],ua)
    grid=request(props['forecastGridData'],ua)
    from urllib.parse import urlencode
    query={'latitude':lat,'longitude':lon,'timezone':'auto','forecast_days':7,
      'temperature_unit':'fahrenheit','wind_speed_unit':'mph','precipitation_unit':'mm',
      'hourly':'temperature_2m,wind_speed_10m,relative_humidity_2m,visibility,uv_index,rain,snowfall,precipitation_probability'}
    meteo_url='https://api.open-meteo.com/v1/forecast?'+urlencode(query)
    meteo=request(meteo_url,ua)
    day=(datetime.now(ZoneInfo(meteo['timezone'])).date()+timedelta(days=1)).isoformat()
    rows=aggregate(meteo,day)
    DEST.mkdir(parents=True,exist_ok=True)
    for name,payload in {'zip':loc,'nws_points':point,'nws_forecast':forecast,'nws_grid':grid,'open_meteo':meteo}.items():
        (DEST/(name+'.json')).write_text(json.dumps(payload,indent=2),encoding='utf-8')
    fields={'Temperature':('temperature','temperature_2m','°F'),
      'Wind speed':('wind_speed','wind_speed_10m','mph'),
      'Visibility':('visibility','visibility','m converted to miles'),
      'UV index':('uv','uv_index','index'),
      'Humidity':('humidity','relative_humidity_2m','%'),
      'Rain':('rain','rain','mm/h'),
      'Snow':('snow','snowfall','cm/h')}
    lines=['# Captured public API evidence',
      'ZIP: 60616; selected date: '+day+'; timezone: '+meteo['timezone'],
      'Captured UTC: '+datetime.now(ZoneInfo('UTC')).isoformat(),
      'Open-Meteo endpoint: '+meteo_url,
      'NWS endpoints: '+props['forecast']+' and '+props['forecastGridData'],'',
      '| Output | Source and API field | Unit | Morning result | Night result | Gap handling |',
      '|---|---|---|---|---|---|']
    for label,(name,field,unit) in fields.items():
        values=[rows[p].get(name) for p in ('Morning','Night')]
        lines.append('| '+label+' | Open-Meteo `hourly.'+field+'` | '+unit+' | '+str(values[0])+
                     ' | '+str(values[1])+' | Display Not available; never assume zero |')
    for label in ['Road conditions','Dressing','Accessories']:
        lines.append('| '+label+' | Gemini advice, or code fallback | text | Run app for evidence | Run app for evidence | Rule-based fallback |')
    lines+=['','NWS grid forecast fields available: '+', '.join(sorted(grid.get('properties',{}).keys())[:45]),
      '', 'The 7-day horizon is verified by the saved hourly timestamps; inspect if any requested period is absent.']
    (ROOT/'docs'/'LIVE_SOURCE_EVIDENCE.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Captured real responses into evidence/api_contract/ and docs/LIVE_SOURCE_EVIDENCE.md')
    print('Selected local date:',day)
if __name__=='__main__':main()
