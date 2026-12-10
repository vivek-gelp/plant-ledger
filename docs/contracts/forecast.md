# Forecast contract (from the forecasting product)

Plant Ledger does not build its own forecast. It reads one from the forecasting product (its own repo) through:

```
forecast_plant(plant_id, lat, lon, capacity_ac_kw, capacity_dc_kwp, tilt, azimuth, start, end,
               tracking='fixed' | 'single_axis', dc_ac_ratio=None, telemetry_ref=None) -> DataFrame
  rows: one per 15-min block, Asia/Kolkata
  columns: date, block (1-96), p10_mw, p50_mw, p90_mw, issue_time, horizon, model_version
```

- `telemetry_ref` (paid tier) points the forecaster at this plant's uploads so it can calibrate on measured output.
- The forecasting product turns irradiance into power with this repo's `shared/pv-model` (pure function: weather arrays in, AC kW out), installed by git URL pinned to a commit.
- Used for the shadow schedule: compared with the QCA's schedule and priced with `shared/india-dsm-rules`. Never submitted to the grid in version 1.

Status: proposal. Discussed with the forecasting thread on 10 Dec 2026, but the forecasting product has no repository or first version yet; treat this as a proposal until its spike passes (pre-merge review).
