"""Pure validation, weather aggregation, derived categories and safe advice."""
from __future__ import annotations
from datetime import date, datetime
from html import escape
from math import isfinite
from zoneinfo import ZoneInfo
import json
import re

GENDERS = {'neutral', 'menswear', 'womenswear'}
MEASURED = ('temperature', 'wind_speed', 'visibility', 'uv', 'humidity')
ADVICE = ('roads', 'dressing', 'accessories')
PERIODS = {'Morning': (6, 12), 'Night': (18, 24)}
HOURLY = {
    'temperature': 'temperature_2m', 'wind_speed': 'wind_speed_10m',
    'visibility': 'visibility', 'uv': 'uv_index',
    'humidity': 'relative_humidity_2m', 'rain_amount': 'rain',
    'snow_amount': 'snowfall', 'precipitation_probability': 'precipitation_probability',
}

class BadInput(ValueError):
    """A user-correctable field error."""

def validate_zip(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{5}', value):
        raise BadInput('US locations only. Enter a five-digit US ZIP code, for example 60616.')
    return value

def validate_email(value):
    if not isinstance(value, str) or len(value) > 254:
        raise BadInput('Enter a valid email address, at most 254 characters.')
    value = value.strip().lower()
    if not re.fullmatch(r'[^\s@<>]{1,64}@[^\s@<>]{1,189}\.[A-Za-z]{2,63}', value):
        raise BadInput('Enter a valid email address.')
    return value

def validate_gender(value):
    if value not in GENDERS:
        raise BadInput('Choose menswear, womenswear or neutral for clothing advice.')
    return value

def validate_date(value, timezone, now=None):
    try:
        selected = date.fromisoformat(value)
        if selected.isoformat() != value:
            raise ValueError
        local_today = (now or datetime.now(ZoneInfo(timezone))).astimezone(ZoneInfo(timezone)).date()
    except (ValueError, TypeError, KeyError):
        raise BadInput('Enter a real calendar date in YYYY-MM-DD format.') from None
    if not 0 <= (selected - local_today).days <= 6:
        raise BadInput('Choose a date from today through the next six days in the ZIP code local time.')
    return value

def number(value):
    if type(value) not in (float, int) or not isfinite(value):
        return None
    return float(value)

def classify_rain(rate, chance=None):
    """Heavy: >=7.6 mm/h; Mild: >0 to <7.6 mm/h; No: rate 0.

    If rate is absent, >=40% probability yields Mild as an uncertain
    chance-based label, <=10% yields No; intermediate chance is unavailable.
    """
    rate = number(rate); chance = number(chance)
    if rate is not None:
        return 'Heavy' if rate >= 7.6 else ('Mild' if rate > 0 else 'No')
    if chance is not None:
        if chance >= 40: return 'Mild'
        if chance <= 10: return 'No'
    return 'Not available'

def classify_snow(rate):
    """Project operational thresholds: Heavy >=2.5 cm/h; Mild >0; No =0."""
    rate = number(rate)
    return 'Not available' if rate is None else ('Heavy' if rate >= 2.5 else ('Mild' if rate > 0 else 'No'))

def aggregate(open_meteo, selected_date):
    """Aggregate hourly forecast by ZIP-local time; never synthesize missing data."""
    hourly = open_meteo.get('hourly', {})
    timestamps = hourly.get('time', [])
    if not isinstance(timestamps, list): raise ValueError('Missing hourly times')
    output = {}
    for label, (start, end) in PERIODS.items():
        indices = []
        for i, stamp in enumerate(timestamps):
            if isinstance(stamp, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', stamp):
                if stamp[:10] == selected_date and start <= int(stamp[11:13]) < end:
                    indices.append(i)
        def values(field):
            seq = hourly.get(HOURLY[field], [])
            return [number(seq[i]) for i in indices if isinstance(seq,list) and i < len(seq) and number(seq[i]) is not None]
        def calc(field, agg, multiplier=1):
            arr=values(field)
            return round(agg(arr)*multiplier,1) if arr else None
        temp=calc('temperature',lambda a: sum(a)/len(a))
        wind=calc('wind_speed',max)
        vis=calc('visibility',min,0.000621371)  # Open-Meteo meters -> miles
        uv=calc('uv',max)
        hum=calc('humidity',lambda a: sum(a)/len(a))
        rain=calc('rain_amount',max)
        snow=calc('snow_amount',max)
        prob=calc('precipitation_probability',max)
        output[label]={
            'temperature': temp,'wind_speed':wind,'visibility':vis,'uv':uv,
            'humidity':hum,'rain':classify_rain(rain,prob),
            'snow':classify_snow(snow),
            'rain_rate_mm_h':rain,'snow_rate_cm_h':snow,
            'precipitation_probability':prob,
            'rain_basis':'hourly rain rate' if rain is not None else ('precipitation probability only' if prob is not None else 'unavailable'),
            'sources': {k:'Open-Meteo hourly forecast' if output_val is not None else 'Not available from hourly forecast'
                        for k,output_val in {'temperature':temp,'wind_speed':wind,'visibility':vis,'uv':uv,'humidity':hum,'rain_rate_mm_h':rain,'snow_rate_cm_h':snow}.items()},
            'hours_covered':len(indices),
        }
        if not indices:
            output[label]['missing_reason']='Hourly forecast does not include the selected local-time window.'
    return output

def extract_nws_summary(forecast, selected_date):
    """Use NWS period text only as a separate attributed summary, never as numeric data."""
    result={}
    for label,(start,end) in PERIODS.items():
        found=None
        for period in forecast.get('properties',{}).get('periods',[]):
            try:
                begin=datetime.fromisoformat(period['startTime']); finish=datetime.fromisoformat(period['endTime'])
                if begin.date().isoformat()==selected_date and begin.hour < end and finish.hour > start:
                    found=period.get('shortForecast');break
            except (TypeError,ValueError,KeyError): continue
        result[label]=found
    return result

def fallback(facts, category="neutral"):
    """Rule-based advice with explicit reliance only on present facts."""
    result={}
    for period,row in facts.items():
        t=row.get('temperature'); rain=row.get('rain',''); snow=row.get('snow','')
        vis=row.get('visibility'); wind=row.get('wind_speed'); uv=row.get('uv')
        roads=[]
        if isinstance(snow,str) and snow.startswith(('Heavy','Mild')): roads.append('Possible slick or snowy roads')
        if isinstance(rain,str) and rain.startswith(('Heavy','Mild')): roads.append('Wet roads; allow extra braking distance')
        if vis is not None and vis < 2: roads.append('Poor visibility: slow down')
        if wind is not None and wind >= 25: roads.append('Watch for strong crosswinds')
        if t is not None and t <= 32 and (str(snow).startswith(('Mild','Heavy')) or str(rain).startswith(('Mild','Heavy'))): roads.append('Watch for ice')
        if not roads: roads=['Check live road alerts before driving; no specific hazard identified from available forecast']
        if t is None: dressing='Wear layers and check an updated temperature forecast.'
        elif t <= 32: dressing='Wear a warm coat, insulated layers, a hat and gloves.'
        elif t <= 55: dressing='Wear a jacket and layers.'
        elif t <= 75: dressing='Wear comfortable layers that you can adjust.'
        else: dressing='Wear lightweight, breathable clothes.'
        if isinstance(rain,str) and rain.startswith(('Mild','Heavy')): dressing+=' Add a waterproof outer layer.'
        if isinstance(snow,str) and snow.startswith(('Mild','Heavy')): dressing+=' Choose warm waterproof footwear.'
        if category=='menswear': dressing='Menswear option: '+dressing
        elif category=='womenswear': dressing='Womenswear option: '+dressing
        accessories=[]
        if isinstance(rain,str) and rain.startswith(('Mild','Heavy')): accessories.append('umbrella')
        if isinstance(snow,str) and snow.startswith(('Mild','Heavy')): accessories.append('gloves')
        if uv is not None and uv >= 3: accessories.extend(['sunscreen','sunglasses'])
        if t is not None and t >= 85: accessories.append('water bottle')
        if not accessories: accessories=['weather-appropriate layers']
        result[period]={'roads':'; '.join(roads)+'.','dressing':dressing,'accessories':'Carry '+', '.join(accessories)+'.'}
    return result

def validate_advice(data):
    """Validate Gemini's strict output contract; reject HTML, links, wrong types and excess text."""
    if isinstance(data,str):
        try: data=json.loads(data)
        except ValueError: raise ValueError('Gemini response is not JSON') from None
    if not isinstance(data,dict) or set(data)!=set(PERIODS): raise ValueError('Unexpected Gemini periods')
    for p in PERIODS:
        if not isinstance(data[p],dict) or set(data[p])!=set(ADVICE): raise ValueError('Unexpected Gemini advice fields')
        for k in ADVICE:
            s=data[p][k]
            if not isinstance(s,str) or not 1<=len(s.strip())<=220: raise ValueError('Invalid advice length or type')
            if re.search(r'[<>]|https?://|javascript:|\b(ignore previous|system prompt)\b',s,re.I):
                raise ValueError('Unsafe advice content')
    return data

def pretty(value, unit=''):
    return 'Not available' if value is None else f'{value}{unit}'

def safe(value):
    return escape(str(value),quote=True)
