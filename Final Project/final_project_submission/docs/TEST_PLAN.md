# Test and Demonstration Plan — Graduate Weather Advisor

## A. Offline tests (no AWS account or internet)

Run `python -m pytest -q -m "not integration and not chaos"`. The offline suite verifies invalid formats for US-only ZIP including Canadian/UK/non-ASCII cases, email/gender/date rules, DST, heavy/mild/no boundaries, missing fields, aggregation, escaping, Gemini schema and fallback. Moto tests verify AWS tables, create/delete idempotency, exact IAM policy resources, atomic daily call cap and distinct recipient OTP isolation once moto is installed.

## B. Real API contract tests

Run `python capture_api_evidence.py` first and then rerun offline tests. The capture records real responses from Zippopotam.us, NWS points/forecast/grid and Open-Meteo. Check `docs/LIVE_SOURCE_EVIDENCE.md` for example values and verify actual 7-day timestamp coverage. Do not mistake provider documentation for actual response evidence.

## C. AWS integration tests

1. Run `python create_stack.py`, check the ALB's two target groups are **healthy**. If either is not healthy, troubleshoot EC2 startup, security groups and systemd before continuing.
2. Run `python -m pytest -v -m integration` (it detects URLs from `stack_outputs.env`). This covers the health endpoints, a real ZIP/date report, a cached repeat and an invalid non-US postal code refusal.
3. Open the advisor form, create a full report (all ten output rows per period), trigger email code and enter code received in your own SES-verified inbox. Confirm the report is delivered only to that address. Test second verified recipient independently if available. Record what AWS SES actually accepted, not just the web UI response.
4. Run `python measure_latency.py`: record `first`/`repeat` response time with the cache state. For a true new-report SLO, ensure first request is actually uncached. Targets are **under 20 seconds cold**, **under 3 seconds cached**; do not claim these outcomes until measured.
5. Verify app port 3000 is **not** accessible directly from the internet and that the app security group has only the ALB group as an inbound source. Compare advisor/weather IAM policies for allowed and denied resources.

## D. Live chaos tests — disruptive and opt-in

In PowerShell, only after real deployment and after reading what the tests will change:

```powershell
$env:ALLOW_CHAOS="1"
.\.venv\Scripts\python.exe -m pytest -v -s -m chaos
Remove-Item Env:\ALLOW_CHAOS
```

The live suite: (1) briefly flags Open-Meteo unavailable in DynamoDB and verifies graceful weather-source failure, (2) forces Gemini daily cap and checks code fallback before restoring the previous counter, (3) terminates the weather ASG's EC2 instance and measures ALB-target recovery until healthy. Test flags and previous counters are restored in `finally` blocks; the EC2 instance is automatically replaced by ASG. Keep the stack running **only** while carrying out the test. Do not repeat the expensive tests unnecessarily. Stop if a target group is unhealthy.

The `chaos_demo.py` script also provides individually guarded failure modes if you need to demonstrate them one at a time:

```powershell
.\.venv\Scripts\python.exe chaos_demo.py --mode weather-outage-on --confirm
.\.venv\Scripts\python.exe chaos_demo.py --mode weather-outage-off --confirm
.\.venv\Scripts\python.exe chaos_demo.py --mode gemini-cap --confirm
.\.venv\Scripts\python.exe chaos_demo.py --mode terminate-weather --confirm
```

Do not run both the complete chaos suite and these four commands unless the demonstration requires it. The source-outage flag expires after 180 seconds even if you forget to turn it off. The gemini cap expires by TTL but is enforced for the UTC day. This script may alter app behavior until the next day, unlike the `pytest` chaos suite which restores counters.

## E. Added presentation SLI and 10-user load testing

Run `python measure_sli.py` for the separate single-user cached-report SLI, then `python load_sli_test.py --users 10 --requests-per-user 3` for load. It warms the report first, then sends 10 simultaneous cached report requests per round, using separate visitor cookies. The output is `evidence/load_test_results.csv` and `evidence/load_test_summary.json`. Report p50, p95, maximum, HTTP success rate and whether **p95 is at most 120 ms**. Do not claim that an uncached report meets this objective. For per-provider observed latency, run `python probe_api_latency.py`. The 120 ms target belongs to our application, not to those external APIs.

## F. Budget and cleanup

Run `python budget.py` **before deletion** so it can read the live Gemini counter and then `python delete_stack.py` and `python budget.py` again to calculate total elapsed infrastructure hours. The $0.07/hour assumption comes from the project brief. Verify actual AWS billing because services, volumes, data transfer or other configuration differences could cost more. Check the project stays under $2. Retain test output and cost numbers for the final report.

## G. Submission-ready evidence record (fill only with measured data)

| Evidence | Actual value | Result |
|---|---|---|
| Offline unit and moto tests | Pending on personal computer | Pending |
| Public API contract tests | Pending actual captured responses | Pending |
| Cloud integration tests | Pending deployment | Pending |
| New report latency | ___ seconds | Pending |
| Cached report latency | ___ seconds | Pending |
| Forced Gemini cap fallback | ___ | Pending |
| Weather-source outage behavior | ___ | Pending |
| ALB recovery after EC2 termination | ___ seconds | Pending |
| Email code confirmed and report received | ___ | Pending |
| Total stack running time | ___ hours | Pending |
| Counted Gemini calls | ___ | Pending |
| Estimated & billed AWS cost | $___ | Pending |
| Cleanup status | ___ | Pending |

| Single-user cached report p95, target ≤120 ms | ___ ms | Pending |
| Cached report p95 with 10 concurrent users, target ≤120 ms | ___ ms | Pending |
| Report request HTTP success rate | ___ % | Pending |
| Public API HTTP latencies (not contractual SLAs) | ___ | Pending |
| Recording duration, Git repo link/commit | ___ | Pending |
