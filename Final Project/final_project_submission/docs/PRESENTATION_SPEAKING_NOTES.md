# Graduate Weather Advisor — Presentation Speaking Notes

**Use these as prompts while sharing the real screen, not as evidence of tests already completed.** Any actual result must be copied from your live test output. Your recording must be **at least ten minutes** and include the full create-to-delete workflow.

## Opening: what the application does

"For my ITMO 544 graduate final project, I built a Weather Advisor that accepts a date, a five-digit US ZIP code, a clothing category and an email address. For the selected day, the app produces Morning and Night reports, each with temperature, wind, visibility, UV index, humidity, rain and snow categories, suggested road conditions, clothing and accessories. Users can receive the report by email after confirming their address. The key technical goal is to keep forecast facts separate from AI advice. Gemini never generates the numerical weather facts."

## Architecture and creating resources

"This solution builds on my previous two-tier Lab 06 design. The public Application Load Balancer has separate listeners for the advisor and weather data applications. Both services run on EC2 instances managed by Auto Scaling Groups. The weather service converts ZIP codes to coordinates through Zippopotam.us, gets NWS contextual forecasts and Open-Meteo hourly forecasts, calculates the morning and nighttime values, and caches facts in DynamoDB. The advisor service validates the user's inputs, checks its report cache, requests weather facts, and sends only non-personal facts and a clothing category to Gemini for suggestions. Its IAM role can access its required DynamoDB tables, the encrypted Gemini key in SSM and SES to send email. The weather role cannot call Gemini or SES. The EC2 app port is accessible from the ALB group, not the public internet."

"I am executing create_stack.py now. The deployment logic is Python and creates the private S3 application package, DynamoDB tables, tier-specific roles, load balancer, target groups, launch templates and Auto Scaling Groups. After deployment I will verify both target groups are healthy rather than simply assuming that resource creation means the application works. This stack costs money while it runs, so I will delete it before ending the presentation."

**On screen:** Launch `create_stack.py`, show the resource creation output and the AWS ALB/target-group health status. Wait for genuine healthy targets; do not claim healthy before they are.

## The new UV index API and timeout

"The National Weather Service was a required API, but I investigated additional sources for data the report needs. The numeric values, including the UV index, come from Open-Meteo's hourly forecast. I request its exact `uv_index` field, along with temperature, humidity, visibility, wind, rain and snowfall. In the method named `_open_meteo` inside `weather_advisor/services.py`, the timeout is `uv_wait_seconds = int(os.getenv('UV_API_TIMEOUT_SECONDS', '7'))`. The following fetch passes `timeout=uv_wait_seconds`. Therefore I have set the maximum wait for that response, including UV, to **seven seconds**. That is not a guaranteed latency or a pause added to every request. It is the upper wait configured for a network operation. If data are unavailable, the application labels fields as not available or uses a visibly labeled recent cached copy rather than inventing measurements."

**On screen:** Show the exact code and `UV_API_TIMEOUT_SECONDS=7` in `.env.example` only. Do **not** show your real `.env` or Gemini secret.

## Generate a report and demonstrate email

"This is the user-facing form. All four fields are validated on the server, not only the browser. Invalid non-US postal codes are rejected before the application calls external APIs. The periods use the chosen ZIP code's local timezone: morning is 6 a.m. to noon and night is 6 p.m. to midnight. For each period, numerical values come from the weather API and deterministic aggregation rules. The rain and snow labels are produced by code using documented thresholds. Advice comes from Gemini only when it passes schema and safety checks; otherwise the app uses a rule-based fallback."

"The report has all ten required rows in both columns. Now I will demonstrate the email flow. I request a confirmation email through Amazon SES for my verified address. Here is that notification in my test inbox. After entering the code, the service asks SES to send the report only to that confirmed recipient. Here is the actual received report, which includes the Morning and Night weather details. SES accepting a send request does not by itself prove mail arrived, so I am showing the message in my inbox."

**On screen:** Fill a real valid date and ZIP; show the full table. Show the SES confirmation notification and the received report; do not expose email account sign-in information or API credentials.

## Integration, SLI and ten-user load tests

"I am running the integration suite against the deployed application. The tests check the health endpoints and the ability to create a real report, repeat a cached request and reject invalid postal input. Separately, I am measuring the end-to-end response-time Service Level Indicator for a complete report. SLI is the performance I actually observe, while SLO is the target I set for it. The instructor's new response-time SLO is 120 milliseconds. My tests focus on client-observed response time to retrieve a cached, fully rendered report, not merely a health check. I also measure cold weather lookups separately, because contacting external APIs and Gemini adds seconds and is not comparable to a cache hit."

"Here is the individual-user SLI run. The result is [READ THE ACTUAL P95] milliseconds at p95. Now this load test creates **ten distinct visitor sessions** and synchronizes one report request from each during a round. It repeats that process three times for 30 measured report requests after warming the cache. Its results are p50 [ACTUAL], p95 [ACTUAL], maximum [ACTUAL] milliseconds and [ACTUAL] successful responses. Our 120 ms objective [WAS / WAS NOT] met. If it was not met, that is a measured performance gap. It tells me to investigate ALB overhead, cross-tier calls, DynamoDB operations and caching rather than changing the objective after testing."

**On screen:** Show `pytest -m integration`, `measure_latency.py`, `measure_sli.py` and `load_sli_test.py --users 10 --requests-per-user 3 --slo-ms 120`. Show summary JSON, not placeholder values.

## What is the API SLA response time?

"An SLA is a contractual service agreement. The free public services I use have no verified numeric response-time SLA in the official documentation I reviewed. Open-Meteo explicitly notes that its free service has no uptime guarantee. It would be incorrect to treat an observed latency, a seven-second client timeout, or a marketing performance statement as an SLA. Instead, I measured the actual public API response times for ZIP lookup, the NWS points endpoint and Open-Meteo's UV endpoint. Here are the recorded measurements for the demo environment: [READ REAL RESULTS]. Gemini and SES were not measured by this standalone probe, although a new, uncached end-to-end report can include a Gemini call."

**On screen:** Run `probe_api_latency.py`; briefly show the saved evidence and reference URLs from `docs/PRESENTATION_REQUIREMENTS.md`.

## Reliability, cost and cleanup

"Finally, I test failure behavior. The original project requires recovering from an EC2 instance being terminated and continuing to provide rule-based advice when Gemini cannot be used. I will run the controlled chaos test and show the measured recovery result rather than assuming it passed. I also record the project's estimated AWS runtime cost and Gemini usage. A major security requirement is to clean up resources after the work session. I am executing delete_stack.py now; it removes the resources owned by this final project, including the load balancer, two Auto Scaling Groups, roles and DynamoDB tables. I will verify the resources are absent before I end the recording. My source files, tests, generated evidence and this presentation video will be committed to the course Git repository by December 3, 2026."

**On screen:** Run chaos if healthy and prepared, collect the actual cost output, run `delete_stack.py`, confirm resource deletion in the AWS console/CLI, then finish recording. If a deletion step fails, fix and finish deletion before recording concludes.

---

**Important:** This is a speaking aid. It is not evidence that cloud resources were deployed, tests passed or email was delivered. All bracketed values are intentionally blank. A natural pace plus genuine AWS execution can exceed the minimum ten-minute duration; do not stop early.
