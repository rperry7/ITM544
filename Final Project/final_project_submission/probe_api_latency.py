"""Record observed HTTP response times for public APIs used by Weather Advisor.

These are point-in-time measurements, NOT vendors' contractual SLA promises.
No Gemini calls or SES email sends are made by this script.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime,timezone
from pathlib import Path
import statistics
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from stack.config import read_env


def probes():
    uv=urlencode({'latitude':41.8458,'longitude':-87.6272,'hourly':'uv_index',
                  'timezone':'America/Chicago','forecast_days':7})
    return {
      'Zippopotam.us':('https://api.zippopotam.us/us/60616',6),
      'NWS points':('https://api.weather.gov/points/41.8458,-87.6272',6),
      'Open-Meteo UV':('https://api.open-meteo.com/v1/forecast?'+uv,7),
    }


def run(count=3,output='evidence/api_response_times.json'):
    conf=read_env('.env') if Path('.env').exists() else {}
    agent='(ITMO544 Weather Advisor, '+conf.get('CONTACT_EMAIL','student@example.com')+')'
    results=[]
    for name,(url,limit) in probes().items():
        for iteration in range(1,count+1):
            request=Request(url,headers={'User-Agent':agent,'Accept':'application/json'})
            start=time.perf_counter(); status=None;error=None
            try:
                with urlopen(request,timeout=limit) as response:
                    status=response.status
                    response.read(1_000_000)
            except HTTPError as exc:
                status=exc.code;error=f'HTTP {exc.code}'
            except (URLError,TimeoutError,OSError) as exc:
                error=type(exc).__name__
            elapsed=round((time.perf_counter()-start)*1000,2)
            results.append({'api':name,'sample':iteration,'latency_ms':elapsed,
                'status':status,'ok':status==200,'error':error,'client_timeout_seconds':limit})
            print(f'{name}: {elapsed:.2f} ms, status {status}, error {error or "none"}')
    grouped={}
    for name in probes():
        successful=[item['latency_ms'] for item in results if item['api']==name and item['ok']]
        grouped[name]={'samples':count,'successes':len(successful),
            'mean_success_ms':round(statistics.mean(successful),2) if successful else None,
            'max_success_ms':round(max(successful),2) if successful else None,
            'published_response_time_SLA':'Not established by this benchmark'}
    report={'observed_utc':datetime.now(timezone.utc).isoformat(),
        'description':'client-observed one-off HTTP timings, not contract SLAs',
        'vendors':grouped,'samples':results,'gemini_ses_note':'Not probed to avoid quotas and email sends'}
    dest=Path(output);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Saved '+output)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,default=3)
    args=p.parse_args()
    if not (1<=args.count<=20):p.error('count must be between 1 and 20')
    run(args.count)


if __name__=='__main__': main()
