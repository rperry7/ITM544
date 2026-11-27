"""Non-secret settings from a local .env file; never evaluate it as shell code."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

DEFAULTS={
 'WEATHER_ROLE_NAME':'itmo544-final-weather-role','WEATHER_PROFILE_NAME':'itmo544-final-weather-profile',
 'WEATHER_LT_NAME':'itmo544-final-weather-lt','WEATHER_TG_NAME':'itmo544-final-weather-tg',
 'WEATHER_ASG_NAME':'itmo544-final-weather-asg','WEATHER_LISTENER_PORT':'8081',
 'ADVISOR_ROLE_NAME':'itmo544-final-advisor-role','ADVISOR_PROFILE_NAME':'itmo544-final-advisor-profile',
 'ADVISOR_LT_NAME':'itmo544-final-advisor-lt','ADVISOR_TG_NAME':'itmo544-final-advisor-tg',
 'ADVISOR_ASG_NAME':'itmo544-final-advisor-asg','ADVISOR_LISTENER_PORT':'8080',
 'ALB_NAME':'itmo544-final-alb','ALB_SG_NAME':'itmo544-final-alb-sg',
 'FACTS_TABLE':'itmo544-final-facts','REPORTS_TABLE':'itmo544-final-reports',
 'USAGE_TABLE':'itmo544-final-usage','APP_PORT':'3000',
 'CACHE_SECONDS':'600','STALE_SECONDS':'7200', 'UV_API_TIMEOUT_SECONDS':'7',
 'GEMINI_PARAM_NAME':'/itmo-444-544/gemini-api-key','GEMINI_MODEL':'gemini-3.8-flash',
 'GEMINI_DAILY_CAP':'25','SES_SENDER':'',
 'CONTACT_EMAIL':'', 'AWS_PROFILE':'',
}
REQUIRED=('AWS_REGION','AZ_A','AZ_B','AMI_ID','INSTANCE_TYPE','KEY_NAME','APP_SECURITY_GROUP_ID','SES_SENDER','CONTACT_EMAIL')

def read_env(path):
    values={}
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if line and not line.startswith('#') and '=' in line:
            k,v=line.split('=',1);values[k.strip()]=v.strip().strip('"').strip("'")
    return values

@dataclass(frozen=True)
class Settings:
    values:dict
    root:Path
    @classmethod
    def from_file(cls,path='.env'):
        path=Path(path).resolve()
        if not path.is_file():raise ValueError(f'Missing {path}. Copy lab06 .env to final_project .env and add final settings.')
        return cls.from_values(read_env(path),path.parent)
    @classmethod
    def from_values(cls,values,root='.'):
        merged={**DEFAULTS,**values}
        missing=[k for k in REQUIRED if not merged.get(k) or merged[k].startswith('YOUR_')]
        if missing:raise ValueError('Missing .env settings: '+', '.join(missing))
        if merged['AZ_A']==merged['AZ_B']:raise ValueError('AZ_A and AZ_B must be distinct')
        for k in ('APP_PORT','WEATHER_LISTENER_PORT','ADVISOR_LISTENER_PORT','CACHE_SECONDS','STALE_SECONDS','GEMINI_DAILY_CAP','UV_API_TIMEOUT_SECONDS'):
            if not str(merged[k]).isdigit() or int(merged[k])<1:raise ValueError(k+' must be positive integer')
        if int(merged['APP_PORT'])!=3000:raise ValueError('ALB target group port must match the app (3000)')
        if len(merged['SES_SENDER'])>254 or '@' not in merged['SES_SENDER']:
            raise ValueError('SES_SENDER must be a verified SES sender email')
        return cls(merged,Path(root).resolve())
    def __getattr__(self,k):
        if k in self.values:return self.values[k]
        raise AttributeError(k)
    @property
    def region(self):return self.AWS_REGION
    @property
    def app_sg_id(self):return self.APP_SECURITY_GROUP_ID
    @property
    def app_port(self):return int(self.APP_PORT)
    @property
    def alb_sg_name(self):return self.ALB_SG_NAME
    @property
    def tiers(self):
        @dataclass(frozen=True)
        class Tier:
            name:str;listener_port:int
        return (Tier('advisor',int(self.ADVISOR_LISTENER_PORT)),Tier('weather',int(self.WEATHER_LISTENER_PORT)))
