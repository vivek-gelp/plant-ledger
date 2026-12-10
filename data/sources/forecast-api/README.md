# data/sources/forecast-api

## Purpose
Pulls a plant's day-ahead forecast (p10, p50, p90 per 15-min block) from the forecasting product's API, for the shadow schedule. No code from the forecasting product is installed: products share through APIs (docs/decisions/2026-12-10-separate-databases-apis-not-shared-code.md).

## Inputs
plant.json (location, ratings, tilt, tracking); `FORECAST_API_URL` and `FORECAST_API_TOKEN` from environment settings.

## Outputs
`fetch(...)` and `parse(...)` in `forecast_api.py`: a DataFrame indexed by block start (Asia/Kolkata) with block, p10_mw, p50_mw, p90_mw, and the issue time, model version and source in `attrs`.

## How to run and test
```
pytest -q data/sources/forecast-api
```
Tests check `sample_response.json` against docs/contracts/forecast.md, that each kind of drift is caught, and that `fetch` sends the token to a local test server.

## Depends on
Python standard library and pandas. The forecasting product's API (not yet built).

## How it fails
- `ForecastContractError` lists every broken rule (wrong contract version, missing or repeated blocks, p10/p50/p90 out of order or above capacity, issue time after the first block). The forecast is not used; the shadow schedule is skipped that day.
- HTTP errors (401 bad token, 5xx) raise from `urllib`; the daily job records them in run.json.

## Data freshness
One forecast per day, issued before 10:00 IST for the next day (day-ahead schedule deadline). Licence: per the forecasting product's terms.

## Owner and status
Owner: Vivek (decides). Status: contract proposal and client ready; the forecasting product's API does not exist yet, so nothing calls `fetch` in the daily job.
