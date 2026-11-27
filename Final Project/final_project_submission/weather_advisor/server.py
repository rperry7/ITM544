"""Two simple Python HTTP services. Start with TIER=weather or TIER=advisor."""
from __future__ import annotations
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, urlencode
from urllib.request import Request, urlopen
from http.cookies import SimpleCookie
from html import escape
from datetime import datetime, timezone
import hashlib
import json
import os
import secrets
import time
from .logic import BadInput, validate_zip, validate_date, validate_gender, validate_email, pretty, safe, PERIODS
from .services import ServiceError, clients, Store, WeatherService, AdviceService

COLUMNS=[('Temperature','temperature','°F'),('Wind speed','wind_speed',' mph'),('Visibility','visibility',' miles'),
         ('UV index','uv',''),('Humidity','humidity','%'),('Rain','rain',''),('Snow','snow',''),
         ('Suggested road conditions','roads',''),('Suggested dressing','dressing',''),
         ('Suggested accessories','accessories','')]


def render_form(note=''):
    now=datetime.now(timezone.utc).date().isoformat()
    return f'''<h1>Weather Advisor</h1><p>US ZIP codes only. Morning: 6:00–11:59 a.m.; Night: 6:00–11:59 p.m. in the ZIP's local time.</p>
    <form method="POST" action="/report" class="inputs">
    <label>Date <input required type="date" name="date"></label>
    <label>Five-digit US ZIP <input required name="zip" inputmode="numeric" pattern="[0-9]{{5}}" maxlength="5" placeholder="60616"></label>
    <label>Clothing category <select name="gender"><option value="neutral">Neutral</option><option value="menswear">Menswear</option><option value="womenswear">Womenswear</option></select></label>
    <label>Email for optional report delivery <input required type="email" maxlength="254" name="email" placeholder="you@example.com"></label>
    <button>Create my report</button></form><p class="status">{safe(note)}</p>
    <p class="small">We send public weather facts and a clothing category to Google Gemini for advice, but never your email address. We do not store your email with your report. Emailing requires a confirmation code. Today is interpreted using the ZIP code's local time.</p>'''


def report_html(report,email,notice=''):
    cells=[]
    for label,key,unit in COLUMNS:
        values=[]
        for period in PERIODS:
            value=(report['advice'][period].get(key) if key in ('roads','dressing','accessories')
                   else report['periods'][period].get(key))
            values.append(f'<td>{safe(pretty(value,unit))}</td>')
        cells.append('<tr><th scope="row">'+safe(label)+'</th>'+''.join(values)+'</tr>')
    rid=safe(report['id']);em=safe(email)
    nws_context=''.join('<p class="small"><strong>NWS '+safe(period)+':</strong> '+
        safe(report['periods'][period].get('nws_summary') or 'Not available for this period')+'</p>' for period in PERIODS)
    return f'''<h1>Weather report</h1><p><a href="/">Create another</a></p>
    <h2>{safe(report['city'])}, {safe(report['state'])} — {safe(report['date'])}</h2>
    <p>Time zone: {safe(report['timezone'])}. Advice: {safe(report['advice_source'])}.</p>
    <table><thead><tr><th>Item</th><th>Morning</th><th>Night</th></tr></thead><tbody>{''.join(cells)}</tbody></table>
    {nws_context}
    <p class="small">Cache: {safe(report['cache'])}; age: {int(report.get('age_seconds',0))} seconds. NWS: {safe(report['nws_status'])}.</p>
    <p class="small">Data: Open-Meteo (https://open-meteo.com/; CC BY 4.0) hourly forecast (temperature °F average, wind mph maximum, visibility miles minimum, UV maximum, humidity average); rain maximum mm/h and snow maximum cm/h determine categories. NWS contextual text is independent. Missing values are displayed as unavailable, never zero.</p>
    <h2>Email your report</h2><p>{safe(notice)}</p><form method="POST" action="/verify">
    <input type="hidden" name="report_id" value="{rid}"><label>Email <input type="email" name="email" maxlength="254" required value="{em}"></label>
    <button>Send confirmation code</button></form>
    <p class="small">A report will only be sent after you confirm you control the email inbox. AWS SES sandbox recipients must be verified in AWS first.</p>'''


def code_html(rid,email,notice=''):
    return f'''<h1>Confirm email address</h1><p>{safe(notice or 'Check your inbox for the 6-digit code, then enter it here.')}</p>
    <form method="POST" action="/send"><input type="hidden" name="report_id" value="{safe(rid)}">
    <input type="hidden" name="email" value="{safe(email)}">
    <label>Six-digit code <input name="code" inputmode="numeric" pattern="[0-9]{{6}}" maxlength="6" required></label>
    <button>Email my report</button></form><p><a href="/">Start over</a></p>'''


def document(inner):
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Weather Advisor</title><style>body{font:16px system-ui,sans-serif;max-width:960px;margin:3rem auto;padding:0 1rem;color:#192234;background:#f7f9fc}
    h1{font-size:2rem;color:#10345e}h2{margin-top:2rem}.inputs{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem}
    label{display:block;margin:.8rem 0;font-weight:600}input,select{display:block;padding:.65rem;width:100%;box-sizing:border-box;border:1px solid #8a9db6;border-radius:6px;background:white}
    button{background:#17569d;color:white;border:none;border-radius:6px;padding:.75rem 1.1rem;cursor:pointer;font-size:1rem;margin-top:1rem}
    table{border-collapse:collapse;background:white;width:100%}th,td{border:1px solid #cad4e2;padding:.9rem;text-align:left;vertical-align:top}th{background:#eaf1fa}
    .small{font-size:.85rem;color:#4c5d70}.status{color:#a21919}</style></head><body>'''+inner+'</body></html>'

class Handler(BaseHTTPRequestHandler):
    tier=os.getenv('TIER','advisor')
    @property
    def store(self):
        if not hasattr(self.server,'store'):
            c=clients();self.server.store=Store(c['db']);self.server.aws=c
        return self.server.store

    def log_message(self,format,*args):
        # Deliberately do not log paths, query strings, headers or request bodies.
        print('request',self.command,'status_not_logged',flush=True)

    def reply(self,body,status=200,json_mode=False,cookie=None):
        data=(json.dumps(body).encode() if json_mode else document(body).encode())
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8' if json_mode else 'text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        if cookie:self.send_header('Set-Cookie','visitor='+cookie+'; HttpOnly; SameSite=Lax; Path=/')
        self.end_headers();self.wfile.write(data)

    def fields(self):
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not (0<length<=4096):raise BadInput('Request too large or empty.')
            decoded=self.rfile.read(length).decode('utf-8','strict')
            params=parse_qs(decoded,keep_blank_values=True,max_num_fields=12)
            return {k:v[0] for k,v in params.items() if len(v)==1}
        except (UnicodeDecodeError,ValueError):raise BadInput('Invalid form submission.') from None

    def visitor(self):
        try:
            c=SimpleCookie();c.load(self.headers.get('Cookie',''))
            value=c['visitor'].value
            if 20<=len(value)<=90 and all(s.isalnum() or s in '-_' for s in value):return value,None
        except (KeyError,ValueError):pass
        value=secrets.token_urlsafe(25)
        return value,value

    def limit(self,visitor,action,cap=8,window=3600):
        key='rate:'+action+':'+hashlib.sha256(visitor.encode()).hexdigest()+':'+str(int(time.time()//window))
        if not self.store.increment(key,cap,window*2):raise ServiceError('Request limit reached. Try again later.',429)

    def do_GET(self):
        url=urlparse(self.path)
        if url.path=='/health':return self.reply({'status':'ok','tier':self.tier},json_mode=True)
        if self.tier=='weather':
            if url.path!='/weather':return self.reply({'service':'weather','path':'/weather?zip=60616&date=YYYY-MM-DD'},json_mode=True)
            try:
                q=parse_qs(url.query)
                zip_code=validate_zip(q.get('zip',[''])[0]);date_string=q.get('date',[''])[0]
                data=WeatherService(self.store).report(zip_code,date_string)
                return self.reply(data,json_mode=True)
            except BadInput as e:return self.reply({'error':'invalid_input','message':str(e)},400,True)
            except ServiceError as e:return self.reply({'error':'weather_unavailable','message':str(e)},e.code,True)
            except Exception as e:
                print('weather_error',type(e).__name__,flush=True)
                return self.reply({'error':'weather_unavailable','message':'Weather data unavailable.'},502,True)
        if url.path!='/':return self.reply('<h1>Page not found</h1>',404)
        _,cookie=self.visitor();return self.reply(render_form(),cookie=cookie)

    def do_POST(self):
        if self.tier!='advisor':return self.reply({'error':'not_found'},404,True)
        try:
            visitor,cookie=self.visitor()
            fields=self.fields()
            path=urlparse(self.path).path
            if path=='/report':
                zip_code=validate_zip(fields.get('zip'))
                category=validate_gender(fields.get('gender'))
                email=validate_email(fields.get('email'))
                dt=fields.get('date','')
                self.limit(visitor,'report',8,3600)
                url=os.environ['WEATHER_URL'].rstrip('/')+'/weather?'+urlencode({'zip':zip_code,'date':dt})
                with urlopen(Request(url,headers={'User-Agent':'WeatherAdvisor/1.0'}),timeout=15) as r:
                    facts=json.load(r)
                validate_date(dt,facts['timezone'])
                advisor=AdviceService(self.store,self.server.aws['ssm'])
                report=advisor.get(facts,category)
                return self.reply(report_html(report,email),cookie=cookie)
            rid=fields.get('report_id','')
            if not isinstance(rid,str) or len(rid)>70 or not rid:return self.reply(render_form('Report ID missing.'),400,cookie=cookie)
            report=self.store.get(self.store.reports,'id:'+rid)
            if not report:return self.reply(render_form('Report expired. Create a new one.'),410,cookie=cookie)
            email=validate_email(fields.get('email'))
            ehash=hashlib.sha256(email.encode()).hexdigest()
            key='verify:'+rid+':'+ehash
            if path=='/verify':
                self.limit(visitor,'verify',3,3600)
                self.limit(visitor,'emails',6,86400)
                code=f'{secrets.randbelow(1000000):06d}';salt=secrets.token_hex(16)
                entry={'salt':salt,'hash':hashlib.sha256((salt+code).encode()).hexdigest(),
                      'expires':int(time.time()+600),'state':'issued'}
                ses=self.server.aws['ses']
                ses.send_email(Source=os.environ['SES_SENDER'],Destination={'ToAddresses':[email]},
                  Message={'Subject':{'Data':'Weather Advisor confirmation code'},'Body':{'Text':{'Data':
                   'Your Weather Advisor code is '+code+'. It expires after 10 minutes. If you did not request this, ignore it.'}}})
                self.store.put(self.store.usage,key,entry,600)
                return self.reply(code_html(rid,email),cookie=cookie)
            if path=='/send':
                self.limit(visitor,'send',6,3600)
                code=fields.get('code','')
                if len(code)!=6 or not code.isascii() or not code.isdigit():raise BadInput('Enter the six-digit confirmation code.')
                if not self.store.claim_code(key,code):raise BadInput('Invalid, expired or already-used code.')
                plain=self.report_text(report)
                try:
                    self.server.aws['ses'].send_email(Source=os.environ['SES_SENDER'],Destination={'ToAddresses':[email]},
                      Message={'Subject':{'Data':'Your Weather Advisor report'},'Body':{'Text':{'Data':plain}}})
                except Exception:
                    self.store.remove(self.store.usage,key)
                    raise ServiceError('Email sending failed. Please request a new confirmation code.',502)
                self.store.remove(self.store.usage,key)
                return self.reply('<h1>Report accepted for delivery</h1><p>AWS SES accepted your report for the confirmed email address.</p><p><a href="/">Create another report</a></p>',cookie=cookie)
            return self.reply(render_form('Unknown action.'),404,cookie=cookie)
        except BadInput as e:return self.reply(render_form(str(e)),400)
        except ServiceError as e:return self.reply(render_form(str(e)),e.code)
        except Exception as e:
            from urllib.error import HTTPError
            if isinstance(e,HTTPError):
                if e.code==404:return self.reply(render_form('ZIP code not found.'),404)
                if e.code==400:return self.reply(render_form('Invalid date or ZIP code.'),400)
            print('advisor_error',type(e).__name__,flush=True)
            return self.reply(render_form('Weather or email service is temporarily unavailable. Please try again.'),502)

    @staticmethod
    def report_text(report):
        lines=['Weather Advisor: '+report['city']+', '+report['state']+' '+report['date'],
               'Time zone: '+report['timezone'],'Advice source: '+report['advice_source'],'']
        for label in PERIODS:
            lines.append(label+':')
            for title,key,unit in COLUMNS:
                v=report['advice'][label].get(key) if key in ('roads','dressing','accessories') else report['periods'][label].get(key)
                lines.append('  '+title+': '+pretty(v,unit))
            lines.append('')
        lines.append('NWS contextual forecast:')
        for period in PERIODS:
            lines.append('  '+period+': '+(report['periods'][period].get('nws_summary') or 'Not available for this period'))
        lines.append('Weather numbers: Open-Meteo hourly forecast. NWS: contextual forecast. Missing fields are not assumed to be zero.')
        return '\n'.join(lines)

def main():
    port=int(os.getenv('PORT','3000'))
    server=ThreadingHTTPServer(('0.0.0.0',port),Handler)
    print('Weather Advisor service started tier='+Handler.tier,flush=True)
    server.serve_forever()

if __name__=='__main__':main()
