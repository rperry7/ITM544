"""Measure the cached full-report SLI using 10 concurrent simulated visitors.

No credentials or recipient mail is sent. Requests are POST /report only; /verify
and /send are never called. Every simulated visitor has an independent cookie.
This is an end-to-end client-observed latency test, not an external API SLA.
"""
from __future__ import annotations

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta, datetime, timezone
import http.cookiejar
import json
from pathlib import Path
import statistics
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request

from stack.config import read_env


def percentile_nearest_rank(values: list[float], pct: float) -> float:
    """Nearest-rank percentile, which is appropriate for small load-test samples."""
    if not values or not 0 < pct <= 100:
        raise ValueError('Nonempty values and a percentile between 0 and 100 required')
    from math import ceil
    return sorted(values)[max(0, ceil(len(values) * pct / 100) - 1)]


def summarize(samples: list[dict], slo_ms: float, expected_users: int) -> dict:
    """Compute response-time SLI only from completed, successful HTML reports."""
    good = [s for s in samples if s['ok']]
    times = [s['latency_ms'] for s in good]
    all_ok = len(good) == len(samples)
    return {
        'sample_count':len(samples), 'successful_reports':len(good),
        'success_rate_percent':round(len(good) / len(samples) * 100,2) if samples else 0,
        'users':expected_users, 'slo_ms':slo_ms,
        'p50_ms':round(percentile_nearest_rank(times,50),2) if times else None,
        'p95_ms':round(percentile_nearest_rank(times,95),2) if times else None,
        'mean_ms':round(statistics.mean(times),2) if times else None,
        'min_ms':round(min(times),2) if times else None,
        'max_ms':round(max(times),2) if times else None,
        'slo_met': bool(times and all_ok and percentile_nearest_rank(times,95)<=slo_ms)
    }


def make_visitor(base: str, timeout: float):
    """Open a new cookie jar for one simulated browser session."""
    opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(base+'/',timeout=timeout) as resp:
        if resp.status!=200:
            raise RuntimeError('Advisor home page did not return HTTP 200')
        resp.read()
    return opener


def post_report(opener, base, body, timeout, visitor_id, round_no, gate=None):
    """POST report form and measure from request start through complete body download."""
    if gate is not None:
        gate.wait(timeout=timeout + 10)
    request=Request(base+'/report', data=body,
        headers={'Content-Type':'application/x-www-form-urlencoded'},method='POST')
    started=time.perf_counter()
    status=None
    error=''
    ok=False
    try:
        with opener.open(request,timeout=timeout) as resp:
            status=resp.status
            content=resp.read(500_000)
            ok=(status==200 and b'<h1>Weather report</h1>' in content)
            if not ok:error='Did not receive HTML weather report'
    except HTTPError as ex:
        status=ex.code;error=f'HTTP {ex.code}'
    except (URLError,TimeoutError,OSError) as ex:
        error=type(ex).__name__
    except Exception as ex:
        error=type(ex).__name__
    elapsed=(time.perf_counter()-started)*1000
    return {'user':visitor_id,'round':round_no,'status':status or 0,
            'latency_ms':round(elapsed,2),'ok':ok,'error':error}


def run(base: str, zip_code: str, selected_date: str, users=10,
        requests_per_user=3, timeout=25.0, slo_ms=120.0, evidence_dir='evidence'):
    """Warm one report, then issue exactly one concurrent request per user per round."""
    if users<1 or requests_per_user<1:raise ValueError('Use at least one user and one request per user')
    if not base.startswith(('http://','https://')):raise ValueError('Invalid HTTP URL')
    base=base.rstrip('/')
    body=urlencode({'zip':zip_code,'date':selected_date,'gender':'neutral',
        'email':'load-test@example.com'}).encode()
    visitors=[make_visitor(base,timeout) for _ in range(users)]
    # Warm the DynamoDB facts and advisor report caches before latency measurement.
    warm=post_report(visitors[0],base,body,timeout,0,0)
    if not warm['ok']:
        raise RuntimeError(f'Cache warm-up failed: {warm["error"]} (status {warm["status"]})')
    print(f'Cache warm-up completed in {warm["latency_ms"]:.2f} ms (excluded from SLI).')
    rows=[]
    for round_no in range(1,requests_per_user+1):
        barrier=threading.Barrier(users)
        with ThreadPoolExecutor(max_workers=users) as pool:
            futures=[pool.submit(post_report,visitors[i],base,body,timeout,i+1,round_no,barrier)
                     for i in range(users)]
            rows.extend(f.result() for f in as_completed(futures))
        successful=sum(s['ok'] for s in rows if s['round']==round_no)
        print(f'Round {round_no}: {users} simultaneous visitors, {successful}/{users} reports succeeded.')
    summary=summarize(rows,slo_ms,users)
    summary.update({'timestamp_utc':datetime.now(timezone.utc).isoformat(),
                    'endpoint':base+'/report', 'test_type':'cached full report POST',
                    'requests_per_user':requests_per_user,'cold_warmup_ms':warm['latency_ms'],
                    'definition':'end-to-end client-observed elapsed time for 200 HTML report',
                    'note':'120 ms p95 target applies to cached reports here; cold reports measured separately.'})
    dest=Path(evidence_dir);dest.mkdir(parents=True,exist_ok=True)
    with (dest/'load_test_results.csv').open('w',newline='',encoding='utf-8') as fp:
        writer=csv.DictWriter(fp,fieldnames=['user','round','status','latency_ms','ok','error'])
        writer.writeheader();writer.writerows(rows)
    (dest/'load_test_summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2))
    print(f'Saved {dest / "load_test_results.csv"} and {dest / "load_test_summary.json"}')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',help='Advisor URL, otherwise read stack_outputs.env')
    parser.add_argument('--zip',default='60616',help='Real five-digit US ZIP')
    parser.add_argument('--date',default=(date.today()+timedelta(days=1)).isoformat())
    parser.add_argument('--users',type=int,default=10)
    parser.add_argument('--requests-per-user',type=int,default=3)
    parser.add_argument('--timeout-seconds',type=float,default=25.0)
    parser.add_argument('--slo-ms',type=float,default=120.0)
    args=parser.parse_args()
    url=args.url or read_env('stack_outputs.env')['ADVISOR_URL']
    summary=run(url,args.zip,args.date,args.users,args.requests_per_user,
                args.timeout_seconds,args.slo_ms)
    if not summary['slo_met']:
        print('SLO NOT MET in this run. Report the result accurately; do not change the target.')
    return 0 if summary['slo_met'] else 2


if __name__=='__main__':
    raise SystemExit(main())
