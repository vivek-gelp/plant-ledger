# Forecast contract (served by the forecasting product, pulled by Plant Ledger)

Plant Ledger does not build its own forecast and does not install the forecasting product's
code. It pulls the forecast over HTTP; agents can use the same thing through the forecasting
product's MCP server (tool `forecast_plant`, same arguments, same JSON).

```
GET {FORECAST_API_URL}/v1/plant-forecast
    ?lat=27.53&lon=71.92&capacity_ac_kw=50000&capacity_dc_kwp=62500
    &tilt=27&azimuth=180&tracking=fixed|single_axis
    &start=2026-05-27&end=2026-05-27            (dates, Asia/Kolkata, inclusive)
    [&plant_ref=IN-RJ-SAMPLE-01]                (optional, paid tier: calibrates on this plant's history)
Authorization: Bearer {FORECAST_API_TOKEN}

200 application/json
{
  "contract": "plant-forecast/v1",
  "model_version": "string",
  "issue_time": "2026-05-26T09:30:00+05:30",
  "source": "string (what the forecast is built from)",
  "blocks": [
    {"start": "2026-05-27T00:00:00+05:30", "block": 1, "p10_mw": 0.0, "p50_mw": 0.0, "p90_mw": 0.0}
    ... one per 15-min block, 96 per day
  ]
}
```

Rules the client checks, and stops on if broken (`data/sources/forecast-api`):
- `contract` is `plant-forecast/v1`; every block start is on a 15-minute boundary in +05:30; `block` runs 1 to 96 per day with no gaps or repeats.
- 0 ≤ p10 ≤ p50 ≤ p90 ≤ capacity_ac_kw / 1000 × 1.05.
- `issue_time` is before the first block (a forecast, not a hindcast).

Used for the shadow schedule: compared with the QCA's schedule and priced with
`shared/india-dsm-rules`. Never submitted to the grid in version 1.

Status: agreed with the forecasting thread on 10 Dec 2026, as written here (Vivek's decision: APIs,
not shared code). Mirror: `docs/contracts/plant-forecast-v1.md` in vivek-gelp/open-re-forecast (moved from shared/contracts on 13 Dec 2026).
The API ships in the forecasting product's milestone M8; until then Plant Ledger uses the stub
below and nothing calls `fetch` in the daily job. The forecasting product writes its own
irradiance-to-power conversion.
A sample response for tests is `data/sources/forecast-api/sample_response.json`.
