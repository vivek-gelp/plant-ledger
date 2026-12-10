# Forecast contract (from the forecasting product)

Plant Ledger does not build its own forecast. It reads one from the forecasting product (repo owned by that product) through:

```
forecast_plant(plant_id, lat, lon, capacity_ac_kw, capacity_dc_kwp, tilt, azimuth, start, end) -> DataFrame
  index: 15-min block start, Asia/Kolkata
  columns: p10_mw, p50_mw, p90_mw, issued_at
```

Used for the shadow schedule (compare with the QCA's schedule and price the difference with shared/india-dsm-rules). Never submitted to the grid in version 1. Status: proposed to the forecasting thread on 10 Dec 2026, not yet agreed.
