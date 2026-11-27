# Weather Advisor — ITMO 544 Graduate Final Project

Python two-tier AWS Weather Advisor based on Lab 06. The Advisor service renders a ZIP- and date-based weather report with morning/night measurements and recommendations, and sends a report to a verified email address. The Weather service obtains ZIP coordinates and public forecasts. Gemini-generated advice is optional at runtime, with an explicit deterministic fallback if the model is unavailable.

## Verified in the Nov 26–27, 2026 deployment session

| Evidence | Result |
|---|---|
| AWS deployment and target groups | Created; Advisor and Weather target groups reported healthy |
| Live integration | `1 passed` |
| Local pytest | `47 passed, 6 skipped, 4 deselected` in the final local run (screenshot in project walkthrough; earlier console log retained in `evidence/LOCAL_TEST_RESULTS.txt`) |
| Weather report | 10 displayed items in both Morning and Night |
| SES email | Confirmation code and actual report received |
| Ten-user load | 30/30 report responses succeeded; p95 **1,131.76 ms** |
| 120 ms p95 SLO | **NOT MET** in the client-observed load test |
| Single-user SLI | p95 **204.10 ms**; SLO not met |
| Chaos tests | `3 passed`, including weather-tier ASG recovery in **85.4 seconds** |
| Estimated stack cost | **$0.05** for estimated **0.715 hours**; not an AWS invoice |
| Cleanup | Final deletion succeeded; original Lab 06 security group and SSM key preserved |

**Limitations:** During live testing, Gemini returned 404 for `gemini-2.5-flash` and 503/timeout for the configured replacement. The visible weather report used the explicitly labeled rule-based fallback; a successful Gemini-generated live report is **not** verified. The source map needs archived real API response fixtures (`capture_api_evidence.py`) to meet the full source-evidence requirement. The instructor's minimum 10-minute demonstration video has not yet been recorded or uploaded. These pending items are not represented as completed work.

#ersonal email addresses, or API keys. The included `.env.example` contains placeholders only.

See `docs/ARCHITECTURE.md`, `docs/API_SOURCE_MAP.md`, `docs/REPORT_DEFINITION.md`, `docs/PRESENTATION_REQUIREMENTS.md`, and `docs/LIVE_RESULTS_AND_LIMITATIONS.md`.
