"""External-service adapters. No personal email or gender is logged."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import hashlib
import json
import os
import secrets
import time
import boto3
from botocore.exceptions import ClientError
from .logic import aggregate, extract_nws_summary, validate_date, validate_zip, fallback, validate_advice

class ServiceError(Exception):
    def __init__(self, message, code=502): super().__init__(message); self.code=code

def json_fetch(url, user_agent, timeout=6):
    with urlopen(Request(url,headers={'User-Agent':user_agent,'Accept':'application/json'}),timeout=timeout) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000: raise ServiceError('Weather API response is too large')
        return json.loads(raw)

def clients(region=None):
    reg=region or os.getenv('AWS_REGION','us-east-2')
    return {'db':boto3.client('dynamodb',region_name=reg),
            'ssm':boto3.client('ssm',region_name=reg),
            'ses':boto3.client('ses',region_name=reg)}

class Store:
    def __init__(self,ddb, facts=None, reports=None, usage=None):
        self.ddb=ddb
        self.facts=facts or os.environ['FACTS_TABLE']
        self.reports=reports or os.environ['REPORTS_TABLE']
        self.usage=usage or os.environ['USAGE_TABLE']

    def get(self,table,key):
        result=self.ddb.get_item(TableName=table,Key={'id':{'S':key}},ConsistentRead=True)
        item=result.get('Item')
        if not item:return None
        expires=item.get('expires_at',{}).get('N')
        if expires and float(expires)<time.time():return None
        try:return json.loads(item['payload']['S'])
        except (KeyError,ValueError,TypeError):return None

    def put(self,table,key,value,ttl_seconds):
        self.ddb.put_item(TableName=table,Item={'id':{'S':key},'payload':{'S':json.dumps(value,separators=(',',':'))},
             'expires_at':{'N':str(int(time.time()+ttl_seconds))}})

    def remove(self,table,key):
        self.ddb.delete_item(TableName=table,Key={'id':{'S':key}})

    def increment(self,key,cap,ttl_seconds=86400):
        """One atomic DynamoDB conditional update, including concurrent requests."""
        if cap<1:return False
        try:
            self.ddb.update_item(TableName=self.usage,Key={'id':{'S':key}},
                UpdateExpression='SET #n=if_not_exists(#n,:zero)+:one, expires_at=:exp',
                ConditionExpression='attribute_not_exists(#n) OR #n < :cap',
                ExpressionAttributeNames={'#n':'count'},
                ExpressionAttributeValues={':zero':{'N':'0'},':one':{'N':'1'},
                    ':cap':{'N':str(cap)},':exp':{'N':str(int(time.time()+ttl_seconds))}})
            return True
        except ClientError as e:
            if e.response['Error']['Code']=='ConditionalCheckFailedException':return False
            raise

    def claim_code(self,key,code):
        """Check code and atomically prevent a second concurrent send."""
        entry=self.get(self.usage,key)
        if not entry or entry.get('expires',0)<time.time() or entry.get('state')!='issued':return False
        digest=hashlib.sha256((entry['salt']+code).encode()).hexdigest()
        if not secrets.compare_digest(digest,entry['hash']):return False
        try:
            self.ddb.update_item(TableName=self.usage,Key={'id':{'S':key}},
              UpdateExpression='SET #p=:p, #s=:s',ConditionExpression='#p=:old',
              ExpressionAttributeNames={'#p':'payload','#s':'expires_at'},
              ExpressionAttributeValues={':p':{'S':json.dumps({**entry,'state':'sending'})},
                  ':s':{'N':str(entry['expires'])},':old':{'S':json.dumps(entry,separators=(',',':'))}})
            return True
        except ClientError as e:
            if e.response['Error']['Code']=='ConditionalCheckFailedException':return False
            raise

class WeatherService:
    def __init__(self,store, fetch=json_fetch, clock=time.time):
        self.store=store;self.fetch=fetch;self.clock=clock
        self.ua=os.getenv('NWS_USER_AGENT','(ITMO544 Weather Advisor, student@example.com)')
        self.fresh=int(os.getenv('CACHE_SECONDS','600'))
        self.stale=int(os.getenv('STALE_SECONDS','7200'))

    def report(self,zip_code,date_string):
        validate_zip(zip_code)
        try:
            datetime.strptime(date_string,'%Y-%m-%d')
            if len(date_string)!=10:raise ValueError
        except ValueError: raise ServiceError('Enter a valid date in YYYY-MM-DD format.',400) from None
        key=f'facts:{zip_code}:{date_string}'
        cached=self.store.get(self.store.facts,key)
        age=self.clock()-cached['created_at'] if cached else None
        if cached and 0<=age<=self.fresh:
            result={**cached['data'],'cache':'hit','age_seconds':int(age)}
            validate_date(date_string,result['timezone'])
            return result
        try:
            try:lookup=self.fetch('https://api.zippopotam.us/us/'+zip_code,self.ua)
            except HTTPError as exc:
                if exc.code==404:raise ServiceError('ZIP code not found.',404) from None
                raise
            if not lookup or not lookup.get('places'):raise ServiceError('ZIP code not found.',404)
            location=lookup['places'][0]
            lat=float(location['latitude']);lon=float(location['longitude'])
            if not (-90<=lat<=90 and -180<=lon<=180):raise ServiceError('Invalid ZIP coordinates')
            with ThreadPoolExecutor(max_workers=2) as pool:
                om_future=pool.submit(self._open_meteo,lat,lon)
                nws_future=pool.submit(self._nws,lat,lon)
                om=om_future.result()
                try: nws=nws_future.result(); nws_note='Available'
                except Exception: nws={};nws_note='NWS was unavailable; numerical forecasts are from Open-Meteo.'
            tz=om.get('timezone')
            if not isinstance(tz,str):raise ServiceError('Weather data does not contain location time zone.')
            validate_date(date_string,tz)
            rows=aggregate(om,date_string)
            nws_summaries=extract_nws_summary(nws.get('forecast',{}),date_string) if nws else {}
            for label in rows:
                rows[label]['nws_summary']=nws_summaries.get(label)
            data={'zip':zip_code,'date':date_string,'city':str(location.get('place name',''))[:80],
                'state':str(location.get('state abbreviation',''))[:10],'timezone':tz,
                'periods':rows,'nws_status':nws_note,
                'attribution':['NWS API: contextual forecast text','Open-Meteo: hourly measured/model forecasts'],
                'generated_utc':datetime.now(timezone.utc).isoformat()}
            self.store.put(self.store.facts,key,{'data':data,'created_at':self.clock()},self.stale)
            return {**data,'cache':'miss','age_seconds':0}
        except ServiceError as e:
            if e.code in (400,404):raise
            err=e
        except ValueError as e:
            # Date and timezone errors are user input, not upstream outages.
            from .logic import BadInput
            if isinstance(e,BadInput):raise ServiceError(str(e),400) from None
            err=e
        except (HTTPError,URLError,TimeoutError,OSError,KeyError,TypeError) as e:err=e
        if cached and age is not None and 0<=age<=self.stale:
            return {**cached['data'],'cache':'stale','age_seconds':int(age),'stale_reason':'Fresh weather source unavailable.'}
        raise ServiceError('Weather data is unavailable right now; please try again later.') from err

    def _open_meteo(self,lat,lon):
        fault=self.store.get(self.store.usage,'chaos:open_meteo_disabled')
        if fault and fault.get('expires',0)>time.time():
            raise ServiceError('Weather source intentionally unavailable for controlled chaos demonstration')
        params={'latitude':lat,'longitude':lon,'timezone':'auto','forecast_days':7,
          'temperature_unit':'fahrenheit','wind_speed_unit':'mph','precipitation_unit':'mm',
          'hourly':'temperature_2m,wind_speed_10m,relative_humidity_2m,visibility,uv_index,rain,snowfall,precipitation_probability'}
        # Graduate presentation: the UV index is obtained from Open-Meteo's
        # hourly uv_index field, so this is also the maximum UV API wait time.
        uv_wait_seconds=int(os.getenv('UV_API_TIMEOUT_SECONDS','7'))
        return self.fetch('https://api.open-meteo.com/v1/forecast?'+urlencode(params),
                          self.ua,timeout=uv_wait_seconds)

    def _nws(self,lat,lon):
        point=self.fetch(f'https://api.weather.gov/points/{lat:.4f},{lon:.4f}',self.ua,timeout=6)
        url=point.get('properties',{}).get('forecast')
        if not url or not url.startswith('https://api.weather.gov/'):raise ServiceError('NWS point unavailable')
        return {'forecast':self.fetch(url,self.ua,timeout=6)}

class AdviceService:
    def __init__(self,store,ssm,post=None):
        self.store=store;self.ssm=ssm;self.post=post or self._post
        self.model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')

    def get(self,facts,category):
        from .logic import validate_gender
        validate_gender(category)
        key=f"report:{facts['zip']}:{facts['date']}:{category}"
        existing=self.store.get(self.store.reports,key)
        if existing and existing.get('expires',0)>time.time():return existing['report']
        advice=fallback(facts['periods'],category);source='rule-based fallback'
        cap=int(os.getenv('GEMINI_DAILY_CAP','25'))
        day=datetime.now(timezone.utc).date().isoformat()
        if self.store.increment('gemini:'+day,cap,2*86400):
            try:
                param=self.ssm.get_parameter(Name=os.environ['GEMINI_PARAM_NAME'],WithDecryption=True)['Parameter']['Value']
                answer=self.post(param, facts, category)
                advice=validate_advice(answer);source='Gemini'
            except Exception as exc:
                # Do not expose secrets or prompt contents in logs.
                print('gemini_call_failed:',type(exc).__name__,flush=True)
        else: print('gemini_daily_cap_reached',flush=True)
        report={'id':secrets.token_urlsafe(20),'date':facts['date'],'zip':facts['zip'],
            'city':facts['city'],'state':facts['state'],'timezone':facts['timezone'],
            'periods':facts['periods'],'advice':advice,'advice_source':source,
            'cache':facts['cache'],'age_seconds':facts.get('age_seconds',0),
            'nws_status':facts['nws_status'],'attribution':facts['attribution']}
        self.store.put(self.store.reports,'id:'+report['id'],report,900)
        self.store.put(self.store.reports,key,{'report':report,'expires':time.time()+300},300)
        return report

    def _post(self,key,facts,category):
        import urllib.request
        safe_facts={name:{k:row.get(k) for k in ('temperature','wind_speed','visibility','uv','humidity','rain','snow','precipitation_probability')}
                    for name,row in facts['periods'].items()}
        prompt=json.dumps({'facts':safe_facts,'clothing_category':category})
        body={'systemInstruction':{'parts':[{'text':'Return exactly one JSON object with Morning and Night objects containing roads, dressing and accessories. Each a short practical sentence no longer than 220 characters. These are advice only. Never give new measured weather numbers, links or HTML. Do not claim safety guarantees.'}]},
            'contents':[{'parts':[{'text':prompt}]}],
            'generationConfig':{'responseMimeType':'application/json','maxOutputTokens':650}}
        url='https://generativelanguage.googleapis.com/v1beta/models/'+self.model+':generateContent'
        req=Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key},method='POST')
        with urlopen(req,timeout=9) as response:data=json.load(response)
        raw=''.join(p.get('text','') for p in data.get('candidates',[{}])[0].get('content',{}).get('parts',[]))
        return json.loads(raw)
