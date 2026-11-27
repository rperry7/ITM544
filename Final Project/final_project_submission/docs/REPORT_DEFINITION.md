# Weather Advisor — Report Definitions

**Inputs.** Date is one local calendar day from today through six additional days. ZIP is exactly five ASCII digits with US-only coverage; an unknown five-digit ZIP is a separate error. Clothing category: menswear, womenswear, or neutral. Email: normalized and syntactically checked, used only for optional email consent and delivery.

**Morning** is 06:00–11:59 on the ZIP's local time. **Night** is 18:00–23:59 local time on the same date. Open-Meteo `timezone=auto` supplies the IANA location timezone, including daylight-saving adjustments. The report permits selecting today even after the Morning window passed; earlier hours remain the provider's forecast snapshot, **not verified observations**.

## Aggregation and source

| Report row | Calculation for each period | Source/units | Missing rule |
|---|---|---|---|
| 1. Temperature | Arithmetic mean of available hourly readings | Open-Meteo `hourly.temperature_2m`, °F | Not available |
| 2. Wind speed | Largest hourly sustained 10-m wind | `hourly.wind_speed_10m`, mph | Not available |
| 3. Visibility | Lowest hourly visibility, meters converted to miles | `hourly.visibility`, miles | Not available |
| 4. UV | Maximum hourly UV index; normally near zero at night | `hourly.uv_index`, index | Not available |
| 5. Humidity | Mean hourly relative humidity | `hourly.relative_humidity_2m`, % | Not available |
| 6. Rain | Heavy if peak hourly rate >= 7.6 mm/h, Mild if >0, otherwise No | `hourly.rain`, mm/h plus available PoP | Unknown rate: PoP >=40% Mild, <=10% No, otherwise Not available |
| 7. Snow | Heavy if peak hourly amount >= 2.5 cm/h, Mild if >0, otherwise No | `hourly.snowfall`, cm/h | Not available |
| 8. Suggested road conditions | Practical road caution using weather numbers only | Gemini validated advice or code fallback | Fallback no invented hazards |
| 9. Suggested dressing | Clothing suited to temperature, wind, rain/snow and chosen category | Gemini validated advice or code fallback | Fallback layering advice |
| 10. Accessories | Umbrella, gloves, sunscreen, sunglasses, water etc. | Gemini validated advice or code fallback | Fallback general layers |

All seven numerical or derived rows are generated without Gemini, and Gemini cannot overwrite them. Source attribution is shown on the report.

**Threshold justification.** The published NWS rain intensity convention places heavy rain above roughly 0.30 inch/h (approximately 7.6 mm/h). This project chooses an inclusive `>=7.6 mm/h` operational boundary to keep integer measurement behavior explicit and testable. Snow rates near 1 inch/h (2.54 cm/h) are used by NWS weather observers as noteworthy; this project uses an inclusive 2.5 cm/h practical cutoff. **These are project warning categories, not official NWS alert definitions.** Source links appear in ARCHITECTURE.md.

**Category input limitations.** Open-Meteo hourly rain and snowfall are model values, not measured precipitation observations. The maximum over six hours signals an intense hour but not six hours of sustained intensity. Precipitation probability alone cannot reliably distinguish rain from snow; when snow amount is missing, Snow is marked Not available.

**No invented values.** Empty hourly sets, missing fields and API failures yield `Not available`; 0 is only shown when the source explicitly returns zero. All unit conversions and values are deterministic.
