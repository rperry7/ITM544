"""Record honest API timing/cache evidence from the deployed stack."""
from datetime import datetime,timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import json,time
from stack.config import read_env


def main():
    outputs=read_env('stack_outputs.env')
    url=outputs['WEATHER_URL']+'/weather?'+urlencode({'zip':'60616',
        'date':(datetime.today().date()+timedelta(days=1)).isoformat()})
    results=[]
    for run in ('first','repeat'):
        start=time.monotonic()
        with urlopen(url,timeout=25) as r:response=json.load(r)
        elapsed=round(time.monotonic()-start,3)
        entry={'run':run,'seconds':elapsed,'cache':response.get('cache'),
            'age_seconds':response.get('age_seconds')}
        print(entry)
        results.append(entry)
    dest=Path('evidence');dest.mkdir(exist_ok=True)
    (dest/'latency_measurements.json').write_text(json.dumps(results,indent=2))
    print('Recorded evidence/latency_measurements.json')
    print('A first request with cache=hit is not an uncached timing result; test another ZIP/date.')
if __name__=='__main__':main()
