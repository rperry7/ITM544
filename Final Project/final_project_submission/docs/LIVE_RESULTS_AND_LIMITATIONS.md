# Verified live results and submission gaps

**Test session:** November 26–27, 2026. These values are from the user's live PowerShell testing and the archived result files. Do not portray unverified API performance or Gemini success as established results.

## Completed evidence

- Deployment: Advisor and Weather ALB target groups reported healthy; live report for US ZIP `60616` showed temperature, wind, visibility, UV, humidity, rain, snow, roads, dressing and accessories for both Morning and Night.
- SES sender verified and an actual confirmation code plus delivered report received. The confirmation email initially landed in Spam; this is not a delivery failure.
- Integration test: `tests/test_live.py::test_weather_and_advisor_health_and_live_zip` passed (1 passed, 56 deselected).
- Final local suite: 47 passed, 6 skipped, 4 deselected. The checked-in raw `LOCAL_TEST_RESULTS.txt` is from an **earlier** 44-pass run; the later 47-pass result was visible in PowerShell, not saved as a new console log in this archive.
- Chaos tests: `3 passed, 54 deselected`, with weather ASG recovery in **85.4 seconds**. Full output: `evidence/CHAOS_TEST_RESULTS.txt`.
- Load test: 10 simultaneous users, 3 rounds, 30 report requests, **30 succeeded (100%)**; mean **215.07 ms**, median (p50) **129.48 ms**, p95 **1,131.76 ms**, min **103.99 ms**, max **1,131.93 ms**. Target p95 <= 120 ms **NOT MET**. Raw CSV and JSON under `evidence/`.
- Single-user report SLI: 5 requests, 5 successful; p50 **165.06 ms**, p95 **204.10 ms**, target **NOT MET**. JSON under `evidence/sli_single/`.
- Cost model: **0.715 estimated running hours × $0.07/h**, about **$0.05** infrastructure estimate, **2** Gemini calls counted. This omits unanticipated usage or actual SES billing; it is not an invoice.
- Cleanup: `delete_stack.py` ultimately reported deleting final-project ASGs, EC2, ALB, target groups, roles and DynamoDB tables. Original Lab 06 SSM Gemini key and original app security group were intentionally preserved.

## Remaining/not yet verified

1. **Gemini live generation:** `gemini-2.5-flash` returned a model 404. Updated local model `gemini-3.8-flash` returned HTTP 503 followed by a timeout; real generated advice was not demonstrated. Rule-based fallback worked and was shown in the report. `.env.example` now uses `gemini-3.8-flash`, but that is a configuration update, **not** proof of a successful Gemini response or a deployed code update.
2. **API contract evidence:** No saved real `capture_api_evidence.py` responses or `docs/LIVE_SOURCE_EVIDENCE.md` were in the ZIP. The source-map report correctly marks real example values as pending.
3. **API provider SLA:** No verified numeric contractual response-time SLA for the free public endpoints. The 7-second Open-Meteo UV index request timeout is an application setting, **not** a provider SLA.
4. **SLO:** The end-to-end cached report test failed p95 <= 120 ms. Do not change the target or claim success. Direct health/Weather timing suggests significant network and/or server latency; more instrumentation would be needed to attribute the entire delay.
5. **Presentation recording:** The professor requires a minimum 10-minute screen capture of the full AWS lifecycle, the actual email and report, test execution, 10 concurrent users and deletion, plus the stated questions answered on-screen or by voice. Recording is **not included** and is due December 3, 2026.
6. **Deployment security:** This academic stack uses HTTP. For real-world production, add HTTPS and review private-data handling.

## Graduate UV API wait time

Open-Meteo `hourly.uv_index` is retrieved with other hourly weather fields. The configured HTTP timeout is `UV_API_TIMEOUT_SECONDS=7` (7 seconds). Show the relevant assignment and request call in `weather_advisor/services.py` during the final recording; do not describe it as a guaranteed upstream API response time.
