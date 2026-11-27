"""Single-user cached full-report response-time SLI, 120 ms p95 objective.

Run separately from the 10-concurrent-user load experiment; neither number
is a third-party API SLA, and neither is a cold report duration.
"""
from datetime import date,timedelta
from stack.config import read_env
from load_sli_test import run


def main():
    url=read_env('stack_outputs.env')['ADVISOR_URL']
    result=run(url,'60616',(date.today()+timedelta(days=1)).isoformat(),
               users=1,requests_per_user=5,slo_ms=120.0,
               evidence_dir='evidence/sli_single')
    print('Single-user 120 ms SLO:', 'MET' if result['slo_met'] else 'NOT MET')
    print('Ten-concurrent-user SLI is a separate run: python load_sli_test.py --users 10')
    return 0 if result['slo_met'] else 2

if __name__=='__main__':raise SystemExit(main())
