"""Python EC2 startup: signed private app code pulled from an S3 object."""
import json

APP_FILES=tuple('weather_advisor/'+f for f in ('__init__.py','logic.py','services.py','server.py'))

def build_bootstrap(settings,tier,weather_url,bucket,code_key='weather-advisor/code.zip'):
    if tier not in ('weather','advisor'):raise ValueError('Invalid tier')
    env={'TIER':tier,'PORT':settings.APP_PORT,'AWS_REGION':settings.AWS_REGION,
        'FACTS_TABLE':settings.FACTS_TABLE,'REPORTS_TABLE':settings.REPORTS_TABLE,'USAGE_TABLE':settings.USAGE_TABLE,
        'NWS_USER_AGENT':'(ITMO 544 Weather Advisor, '+settings.CONTACT_EMAIL+')',
        'CACHE_SECONDS':settings.CACHE_SECONDS,'STALE_SECONDS':settings.STALE_SECONDS,
        'UV_API_TIMEOUT_SECONDS':settings.UV_API_TIMEOUT_SECONDS}
    if tier=='advisor':env.update({'WEATHER_URL':weather_url,'GEMINI_MODEL':settings.GEMINI_MODEL,
        'GEMINI_PARAM_NAME':settings.GEMINI_PARAM_NAME,'GEMINI_DAILY_CAP':settings.GEMINI_DAILY_CAP,
        'SES_SENDER':settings.SES_SENDER})
    for k,v in env.items():
        if any(c in str(v) for c in '\r\n"\\'):raise ValueError('Unsafe config character for '+k)
    service_env='\n'.join('Environment='+json.dumps(k+'='+str(v)) for k,v in env.items())
    service=('''[Unit]
Description=Weather Advisor application
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
WorkingDirectory=/opt/weather-advisor
'''+service_env+'''
ExecStart=/opt/weather-advisor/venv/bin/python -m weather_advisor.server
Restart=on-failure
RestartSec=4
User=ec2-user
[Install]
WantedBy=multi-user.target
''')
    script='''#!/usr/bin/python3
"""Python EC2 startup. No shell interpretation or embedded secrets."""
import io,pathlib,subprocess,sys,zipfile
root=pathlib.Path('/opt/weather-advisor')
root.mkdir(parents=True,exist_ok=True)
subprocess.run(['dnf','install','-y','python3-pip'],check=True)
subprocess.run([sys.executable,'-m','venv',str(root/'venv')],check=True)
subprocess.run([str(root/'venv/bin/python'),'-m','pip','install','--disable-pip-version-check','boto3>=1.34,<2'],check=True)
site=next((root/'venv/lib').glob('python*/site-packages'))
sys.path.insert(0,str(site))
import boto3
payload=boto3.client('s3',region_name=REGION).get_object(Bucket=BUCKET,Key=CODE_KEY)['Body'].read()
with zipfile.ZipFile(io.BytesIO(payload)) as archive:
    for filename in archive.namelist():
        if filename not in ALLOWED:raise RuntimeError('Unexpected application file')
        out=root/filename;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(archive.read(filename))
service_path=pathlib.Path('/etc/systemd/system/weather-advisor.service')
service_path.write_text(SERVICE,encoding='utf-8')
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','weather-advisor.service'],check=True)
subprocess.run(['systemctl','restart','weather-advisor.service'],check=True)
'''
    for name,value in (('REGION',settings.region),('BUCKET',bucket),('CODE_KEY',code_key),('ALLOWED',set(APP_FILES)),('SERVICE',service)):
        script=script.replace(name,repr(value))
    if len(script.encode())>16384:raise ValueError('User-data too large')
    return script
