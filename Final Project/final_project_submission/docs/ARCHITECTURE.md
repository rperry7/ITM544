# Weather Advisor — Graduate Architecture and Security Design

**Course:** ITMO 544 Cloud Computing / Cloud Security  
**Project:** Weather Advisor Final Project  
**Origin:** Refactored from the student's Lab 06 Python AWS stack; earlier lab is not edited.  
**Status:** Architecture and source code drafted. Actual deployment, response-time evidence, live email delivery, real API fixtures, and costs remain to be measured in AWS.

## 1. Architecture diagram

```text
                      User's browser
                            |
                 ALB :8080 public entry
                            |
               ADVISOR EC2 in ASG (Python)
               - four-field form + validation
               - report rendering and email OTP
               - Gemini advice or code fallback
                 |         |         |
                 |         |         +--> SES verified sender -> recipient inbox
                 |         +--> SSM encrypted Gemini key -> Gemini HTTPS
                 +--> DynamoDB reports + usage/call cap
                            |
                   ALB :8081 (weather)
                            |
                WEATHER EC2 in ASG (Python)
               - ZIP geocoding
               - NWS and Open-Meteo forecasts
               - Morning/Night hourly aggregation
               - rain/snow categories + cache
                 |         |         |
                 |         |         +--> NWS HTTPS + Open-Meteo HTTPS
                 |         +--> Zippopotam.us HTTPS
                 +--> DynamoDB facts cache

         Private S3 code archive -> both instances (exact-object GetObject IAM)
         App port :3000 permits inbound only from the ALB security group
```

The two EC2 instances are stateless; Auto Scaling Groups replace unhealthy instances and DynamoDB holds short-lived state. The Python boot program downloads one private application archive from S3 with EC2 IAM credentials (not embedded keys), installs an isolated Python environment without Bash, creates a systemd unit and starts the appropriate tier.

## 2. Components and responsibility boundaries

| Component | Must do | Must not do |
|---|---|---|
| ALB | Provide public listeners 8080 (advisor) and 8081 (weather), forward and health-check | Offer direct public access to EC2 application port |
| Advisor | Validate date, ZIP, clothing category and email, request facts, create advice, show and optionally email a report | Invent temperature, wind, UV or precipitation; store email in the report |
| Weather | Validate ZIP/date, call fixed trusted weather API hosts, normalize data and cache facts | Call Gemini or SES; receive email or clothing category |
| DynamoDB facts | Store forecast JSON for place/date with TTL | Treat stale forecasts as fresh |
| DynamoDB reports | Store advice+facts for 5 minutes by place/date/clothing category; random report IDs expire after 15 minutes | Store recipient address in the report |
| DynamoDB usage | Atomic daily Gemini counter, per-visitor limits, hashed email/code consent tokens, all expiring | Store plaintext OTP or email |
| Gemini | Return three advice strings per period | Supply measured numeric data or receive email |
| SES | Email a six-digit confirmation code and, after confirmation, the report to one address | Send another visitor's report to other addresses |
| SSM | Encrypt and provide Gemini key to advisor role | Let weather tier read Gemini key |
| S3 | Hold private application ZIP for Python EC2 bootstrap | Allow public reads or uploads |
| Python stack | Idempotently create/tear down named AWS resources | Use Bash scripts or embed secrets in user-data |

## 3. Report-building request flow

1. A visitor enters date, ZIP, clothing category and email. The advisor validates ZIP as exactly five digits, clothing category against fixed choices and email for syntax/length.
2. The advisor rate-limits report creation and asks the weather tier for `zip` and `date` only. The email and clothing category are not shared.
3. Weather checks the short-lived facts cache. On a miss, it geocodes the ZIP using Zippopotam.us, then requests the NWS forecast and Open-Meteo's seven-day hourly data. The Open-Meteo timezone determines the ZIP-local day and validation window.
4. Weather aggregates the six Morning hours and six Night hours, converts units, computes rain/snow categories and includes the NWS textual summaries when available. Each field has a documented API source and missing values stay missing.
5. The advisor checks the saved-report cache. If absent, it atomically counts a daily Gemini call, sends just the structured numeric facts and clothing category, validates six advice strings and falls back to code-generated suggestions on errors/quota.
6. The advisor displays exactly ten rows for Morning and Night and saves an expiring report token (without email).

## 4. Report-email flow

1. On the report page, the visitor explicitly clicks **Send confirmation code** for the chosen address.
2. Advisor enforces per-visitor limits and uses SES to email a one-time six-digit code. An expiring salt and SHA-256 digest of the code, keyed by a hash of the address and report token, are stored for ten minutes. Neither the plaintext email nor code goes into DynamoDB.
3. The visitor returns the code. Advisor validates it, atomically changes state from `issued` to `sending`, and SES sends one plain-text report to that single address.
4. The code is invalidated after success; on SES rejection the app gives a failure message and requires new verification. It never displays **sent** before SES accepts the send request.
5. **SES sandbox caveat:** sender and recipient must first be verified in the AWS Region. For the demonstration, verify your own email address in SES; real-world operation would also require production access and additional hardening.

## 5. Data classification

| Category | Examples | Source | Enforcement |
|---|---|---|---|
| Forecast numeric values | °F, mph, visibility, UV, % humidity, rain/snow hourly rates | Open-Meteo API | Only parsed finite numeric JSON fields can be shown |
| Additional public forecast context | Period `shortForecast` | NWS API | Display separately, never feed back as a measured number |
| Derived categories | Heavy/Mild/No for precipitation | Project's threshold functions | Boundary-tested pure Python functions |
| Advice | Road safety, clothing, accessories | Gemini or deterministic rule-based fallback | Validate exact JSON shape, length and safe characters; HTML-escape on rendering |
| Personal transient data | Email address, browser visitor cookie | User's request | Not sent to Gemini or weather; not logged or saved in plaintext |

## 6. Architecture decision record

| Decision | Considered | Selected and rationale |
|---|---|---|
| 1. Tier count | Merge, two tiers, three tiers | **Two**: preserves Lab 06 independent scaling and smaller IAM blast radius |
| 1a. App language | Keep Node.js, rewrite in Python | **Python**: pure-function aggregation/testing, same language as infrastructure; Lab 06 code informs architecture |
| 2. Weather APIs | NWS-only, Open-Meteo-only, mixed | **NWS + Open-Meteo**: mandatory NWS context and gap-filling hourly metrics from Open-Meteo; see source map |
| 3. Coordinates | Hardcoded ZIP, external lookup | **Zippopotam.us US endpoint**; 404 is ZIP not found; malformed input rejected before any call |
| 4. Periods and DST | Server UTC vs place-local | **06:00–11:59, 18:00–23:59** in Open-Meteo's ZIP-local IANA timezone; no midnight crossing |
| 5. Aggregation | Midpoint vs period summary | Average temp/humidity; peak wind/UV; minimum visibility; peak hourly rain/snow rate |
| 6. Precipitation | Free-form AI vs numerical thresholds | **Pure code**, 7.6 mm/h heavy rain and 2.5 cm/h heavy snow; no value is generated by Gemini |
| 7. Cache | No cache, persistent data, TTL | Facts fresh 10 min, usable stale up to 2 h with age disclosure; reports fresh 5 min and random IDs 15 min |
| 8. Gemini | Unstructured prose, structured JSON | Strict six-string JSON; model and daily cap configured through `.env`; secrets only SSM |
| 9. Fallback | Error page, invented result, rules | Tested deterministic guidance relying only on present fields |
| 10. Email | SNS, SES | **SES**: exact one recipient, plaintext report, one-time email confirmation code; sandbox restrictions disclosed |
| 11. IAM | Shared broad instance role, per-tier least privilege | Distinct roles with exact DynamoDB tables, S3 object, SSM parameter and SES sender identity |
| 12. Abuse protection | None, visitor limits | Atomic DynamoDB counters for visitor/report/code requests; TTL on all entries |
| 13. Cost and Gemini cap | Unbounded, daily counters | 25 Gemini calls UTC/day (configurable); free tier assumption, estimated stack ledger and mandatory cleanup |
| 14. Gender | Free-text identity, fixed clothing category | Fixed menswear/womenswear/neutral; only category goes to Gemini, never paired with email in storage |
| 15. Deployment | Bash user-data, Python startup | Python user-data; S3 holds app archive to avoid 16 KiB user-data limit; Python boto3 infrastructure |

## 7. Threat model and protections

| Threat | Mitigation | Residual risk / production change |
|---|---|---|
| Malformed ZIP/postal input | Strict `^[0-9]{5}$` server check before outside calls; unknown valid-form ZIP is distinct 404 | ZIP can represent multiple localities; document approximation |
| XSS / model injection | Encode values on HTML output; fixed model data schema, input whitelist, model answer validator | Add dependency review and penetration tests |
| Gemini budget abuse | Conditional daily update in DynamoDB; duplicate reports cached | Visitor cookie can be reset; add WAF/IP protections |
| Email harassment | User consent via OTP; per-visitor limits; exact one recipient per SES request | SES production credentials need stricter anti-abuse and complaint handling |
| Recipient mix-up | Email not part of saved report; verification key binds report ID and hashed recipient | Test two-address isolation with mock SES |
| Secret disclosure | Encrypted SSM parameter, advisor-role-only read, no key in repository/user-data | Rotate keys, audit CloudTrail |
| App compromise | Separate EC2 IAM roles and private ALB-to-app security-group rule | Demo uses **HTTP**, not HTTPS; TLS termination with ACM certificate is essential before real public use |
| Dependency outage | Short timeouts, NWS contextual degradation, 2h marked stale cache, rules on Gemini failure | Real API SLAs are outside the project |
| Data over-retention | TTL on three DynamoDB tables, no backups, no address logging | TTL cleanup is asynchronous; at-rest cleanup must also account for system backups/logs |

## 8. Failure responses and performance objectives

| Failure | User experience / implementation |
|---|---|
| Non-US postal input | Clear US-only five-digit guidance, no outside call |
| Valid-format unknown ZIP | `ZIP code not found` message; Gemini is not called |
| Open-Meteo unavailable | Recent cached forecast clearly labeled stale with age, else weather unavailable |
| Missing hourly field | `Not available`, not numeric zero; fallback skips that unavailable field |
| NWS unavailable | Report from Open-Meteo still displays; NWS status reports unavailable |
| Gemini outage/quota/malformed JSON | Report still displays all numeric values; advice labeled rule-based fallback |
| SES rejects/delays | State shown honestly; verification code or report only considered accepted on SES 2xx response |
| EC2 terminated | ASG replaces instance; externalized DynamoDB state prevents local-data loss |
| Request timeout | Per-source call capped, weather tier within advisor timeout, with readable retry message |

**Targets from project:** New report under 20 seconds, cached report under 3 seconds, EC2 recovery within the separately defined Lab 06 recovery SLO. These are **targets**, not measured outcomes. Record real evidence after deployment.

## 9. Sources and limitations

- NWS Web API: https://www.weather.gov/documentation/services-web-api
- NWS grid forecast: https://weather-gov.github.io/api/gridpoints
- Open-Meteo API/variables: https://open-meteo.com/en/docs
- Open-Meteo free API use and attribution: https://open-meteo.com/en/terms
- Zippopotam.us endpoint: https://api.zippopotam.us/us/60616
- NWS rain guidance (in/h rate): https://www.weather.gov/media/surface/WSOH8.pdf
- NWS Snowfall SKYWARN reporting convention (1 in/h): https://www.weather.gov/ctp/reportSevere
- AWS SES sandbox: https://docs.aws.amazon.com/ses/latest/dg/verify-addresses-and-domains.html
- AWS DynamoDB TTL: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html

**Verification note:** The source map needs actual API response evidence. `capture_api_evidence.py` records genuine responses from a networked machine for submission. No API values, live response times, AWS costs or final test outcomes are invented in this draft.

## Presentation addendum: 120 ms report SLO and external API SLA limitations

The professor's added presentation target is **120 milliseconds**. The measured application response-time SLI is client-observed milliseconds for a completed cached `POST /report` HTML response (full report, not a health check). `load_sli_test.py` synchronizes **10 separate simulated visitors**, makes three requests per visitor, and reports p50, p95, failures and **p95 ≤120 ms** pass/fail. This performance target is considerably stricter than the original report targets (cold below 20 sec; cached below 3 sec). A failure of the 120 ms SLO should be recorded and analyzed, never concealed. Results are pending actual AWS testing.

Open-Meteo provides hourly `uv_index` in the same forecast response used for other numerical facts. The Open-Meteo request timeout is seven seconds (`UV_API_TIMEOUT_SECONDS=7`), configured in `.env` and read in `WeatherService._open_meteo` in `weather_advisor/services.py`. This *maximum client wait* is not a provider response-time guarantee.

An SLA is a vendor contractual commitment. The reviewed official public documentation does not establish a numeric response-time SLA for the free Zippopotam.us, NWS, Open-Meteo and Gemini Developer API interfaces in this project. Open-Meteo explicitly says the free API has **no uptime guarantee**. `probe_api_latency.py` captures observed individual HTTP response times for ZIP, NWS and Open-Meteo UV requests for presentation, without re-labeling those observations as contractual SLAs. See `docs/PRESENTATION_REQUIREMENTS.md` for references and demonstration sequence.
