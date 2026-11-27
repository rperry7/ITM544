# Professor's Additional Final Presentation Requirements — Due December 3, 2026

The assignment requires a screen-recorded **minimum 10-minute presentation submitted directly into the project's Git repository**. The recording must show the full workflow: AWS resource creation, application demonstration, integration/SLI/load tests, emailed notification + report, and infrastructure deletion. Do **not** submit a video that ends before teardown.

## Performance terms to say correctly

- **SLI** (Service Level Indicator): observed HTTP response time, from the client's request start until the full response body is received, in **milliseconds**. We measure cached **POST `/report`** so the metric covers a real, rendered advisor report rather than a trivial `/health` check.
- **SLO** (Service Level Objective): **p95 at most 120 ms** during **10 concurrent simulated users**, with zero unsuccessful report responses in the sample. This is a testing interpretation of the professor's 120 ms objective; distinguish it from the instructor's original cold-report (under 20 sec) and cached-report (under 3 sec) targets. If the p95 exceeds 120 ms, report that it failed and what needs optimization, not a made-up success. The load tester uses 10 independent cookie jars, one simultaneous request per visitor in each round, and repeats the rounds three times (30 measured requests total).
- **SLA** (Service Level Agreement): a **provider's contractual commitment**. A client timeout, observed API latency or internal SLO is **not** a vendor SLA. Public free endpoints used in this build do not have a verified contractual **response-time** SLA in the reviewed provider materials. State that accurately. Record one-off timings separately with `probe_api_latency.py` rather than inventing guarantees.
- **External sources:** Zippopotam.us geocodes the ZIP; NWS provides contextual forecast; Open-Meteo provides hourly weather facts **including `uv_index`**; Gemini generates advice only. SES sends confirmation email and the report.
- **Graduate UV API wait:** the Open-Meteo **hourly `uv_index`** is retrieved along with other hourly forecast variables. We use **7 seconds** maximum per Open-Meteo HTTP request, configurable with `UV_API_TIMEOUT_SECONDS=7` in `.env` and set in `weather_advisor/services.py` under `WeatherService._open_meteo`. It is **not** an extra artificial delay and it is **not** the vendor's response-time SLA. This is a client-side *timeout*. The NWS point and forecast calls each use a 6-second request timeout and the Gemini call uses 9 seconds. Do not infer those as guaranteed API latencies.

## Commands to show while recording (PowerShell in final_project)

**Start the recording before creating AWS resources; don't show secret values, API keys, or local `.env` contents.** Keep AWS region and budget in mind. Set up dependencies, identity/SES verification, and code locally **before** recording.

```powershell
# 1. Deploy from empty project-owned resources
.\.venv\Scripts\python.exe create_stack.py

# 2. Run integration tests (real AWS)
.\.venv\Scripts\python.exe -m pytest -v -m integration

# 3. Measure original cold/cached weather timings
.\.venv\Scripts\python.exe measure_latency.py

# 4. Measure a separate single-user full-report SLI
.\.venv\Scripts\python.exe measure_sli.py

# 5. Measure FULL cached advisor report under 10 simultaneous users, 120 ms SLO
.\.venv\Scripts\python.exe load_sli_test.py --users 10 --requests-per-user 3 --slo-ms 120

# 6. Record observed latencies of the public weather/ZIP APIs (not contractual SLAs)
.\.venv\Scripts\python.exe probe_api_latency.py

# 7. Optional: explicitly required fault/chaos demo from original final brief
$env:ALLOW_CHAOS="1"
.\.venv\Scripts\python.exe -m pytest -v -s -m chaos
Remove-Item Env:\ALLOW_CHAOS

# 8. Capture cost while counters/resources still exist
.\.venv\Scripts\python.exe budget.py

# 9. DELETE the infrastructure before ending the recording
.\.venv\Scripts\python.exe delete_stack.py
.\.venv\Scripts\python.exe budget.py
```

**During the recording between steps 1 and 2:** Show ALB and both healthy target groups; then open the advisor web page, fill in the four fields, generate a real 10-item morning/night report, request email verification, open your inbox to show the actual notification, confirm the six-digit code and show the delivered report. Avoid displaying the Gemini API key or sensitive account/credential details. If the SES sandbox rejects an unverified recipient, explain that it must first be verified in the same AWS region; do not describe rejected mail as sent.

**Important:** `load_sli_test.py` exits with code 2 if the 120 ms SLO is missed; the timing results are still saved and this is *not* a script crash. Explain the result honestly. Single-user SLI results are in `evidence/sli_single/`; ten-user results are in `evidence/load_test_summary.json` and `evidence/load_test_results.csv`. The probe saves `evidence/api_response_times.json`. Retain actual pytest output, email proof and costs for final submission. You may perform a rehearsal before recording, but **tear down after every rehearsal**.

## Suggested recording order (target at least 11 minutes)

| Recording window | Show on screen | Explain |
|---|---|---|
| 0:00–1:15 | Diagram, architecture, code | Two tiers, least privilege, data vs advice |
| 1:15–3:00+ | Python deployment and AWS ALB/ASG/DynamoDB | State that AWS creation is real; wait for health |
| 3:00–4:00 | `services.py`, UV code and `.env.example` | The 7-second *timeout* for Open-Meteo `uv_index` |
| 4:00–5:45 | User form, two-column report | Inputs, all 10 items, timezone, missing-data handling |
| 5:45–7:00 | SES inbox confirmation and received report | Consent, correct recipient, mail status |
| 7:00–8:45 | Integration + load/SLI + API probes | 10 users, p95 vs 120 ms, actual external HTTP timings |
| 8:45–9:45 | Chaos test / fallback / cost | Demonstrate failures, recovery, cost |
| 9:45–11:30+ | Delete script and AWS resource absence | Explicitly verify cleanup before ending recording |

These timestamps are **guidance, not a claim about real execution time**. Actual AWS deployment and chaos recovery may require a longer video. Include the true uninterrupted workflow even if it exceeds 10 minutes.

## Sample answers during the presentation (fill results after executing tests)

**Q: What is your application's response-time SLI?**

> We measure end-to-end response time to generate a complete cached weather report using POST `/report`. Under ten simultaneous users and ___ successful requests, our measured p50 was ___ ms, p95 ___ ms, and maximum ___ ms. Our SLO is p95 no higher than 120 ms. The test [met/did not meet] that objective. The cold-report measurement was ___ seconds, reported separately.

**Q: What is the SLA response time of the APIs used?**

> The free public endpoints do not provide a documented contractual response-time SLA in the official materials we reviewed. Instead, we measured real HTTP request times: ZIP lookup ___ ms, NWS ___ ms, Open-Meteo/UV ___ ms. Our application's configured timeouts control how long we wait, but are not API SLAs. Gemini/SES latency was not separately probed by this script; the full report timing includes Gemini only on an uncached request.

**Q (graduate): What wait time did you configure for the new UV API?**

> The Open-Meteo hourly forecast endpoint provides `uv_index`. In `weather_advisor/services.py`, the `_open_meteo` method reads `UV_API_TIMEOUT_SECONDS`, which we set to 7, and passes it to `self.fetch(..., timeout=uv_wait_seconds)`. Thus we wait at most seven seconds for the Open-Meteo response, including the UV index, before reporting an error or using cached data.

**Q: Show email notification and report.**

> Here is the AWS SES confirmation message received in the authorized test inbox. After entering its code in the application, here is the separately received Weather Advisor report containing both Morning and Night sections. I verified that the report went only to the confirmed address.

## Direct Git repository delivery

Place the final `final_project` source, generated evidence, documentation and **video file** in your course Git repository (not just a link to a video hosted elsewhere unless the instructor approves). Never commit `.env`, AWS credentials, `.pem`, `.venv`, or secret keys. Example after your local repository and remote are set:

```powershell
# After recording, save the actual video under presentation/Weather_Advisor_Demo.mp4
# Use Git LFS first when it is a large file and installed on your computer:
git lfs install
git lfs track "*.mp4"
git add .gitattributes
git add final_project presentation/Weather_Advisor_Demo.mp4
git commit -m "Complete Weather Advisor project and presentation"
git push
```

If `final_project` itself is your repository root, run `git add . presentation/Weather_Advisor_Demo.mp4` instead. Adjust paths to your repository layout. Confirm the recording opens from the repository, not merely that `git push` prints success. On GitHub, regular Git warns above 50 MiB and rejects files above 100 MiB, so use Git LFS for large MP4s. Your institution may host a non-GitHub Git server with different limits.

## References reviewed on Nov 25, 2026

- National Weather Service API: https://www.weather.gov/documentation/services-web-api
- Open-Meteo free tier/uptime terms: https://open-meteo.com/en/pricing and https://open-meteo.com/en/terms
- Open-Meteo UV documentation: https://open-meteo.com/en/docs
- Zippopotam.us documentation: https://docs.zippopotam.us/docs/getting-started/
- Gemini Developer API pricing/free tier: https://ai.google.dev/gemini-api/docs/pricing
- AWS SES delivery semantics: https://docs.aws.amazon.com/ses/latest/dg/send-email-concepts-process.html
- GitHub file limits: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
