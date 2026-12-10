# Plant data contract (upload format, version 1)

Every file is CSV with a header row. Timestamps are ISO 8601 with offset (`2026-05-25T11:15:00+0530`) and mark the **start** of a 15-minute block. Energy in MWh per block, power as the block's average kW.

| File | Columns | Required |
|---|---|---|
| plant.json | plant_id, name, lat, lon, capacity_ac_mw, capacity_dc_mwp, connection (ists/state), state_code, country_code, technology, contract_rate_inr_kwh, dsm_regime_override, cost_per_wash_inr, max_washes_per_day, inverters[{inverter_id, ac_kw, dc_kwp, scbs[{scb_id, dc_kwp, strings}]}], source, as_of | yes |
| weather.csv | ts, poa_wm2, temp_air_c | yes |
| meter.csv | ts, actual_mwh (ABT/SEM main meter) | yes |
| schedule.csv | ts, schedule_mwh, avc_mw, revision | yes |
| inverter_power_wide.csv | ts, one column per inverter_id (kW AC) | yes |
| scb_power_wide.csv | ts, one column per scb_id (kW DC) | no: faults found at inverter level only |
| frequency.csv | ts, hz | no: curtailment claims cannot be tested |
| cleaning_log.csv | date, inverter_id, done_by | no: wash verification skipped |
| curtailment_log.csv | start, end, instructed_mw, issued_by, reason | no |
| dsm_account_weekly.csv | week_start (Monday), dsm_charge_inr (signed, + = receivable) | no: reconciliation skipped |
| rain_daily.csv, rain_forecast.csv | date, rain_mm | no |

The plants table column names match the globe product's plants table (plant_id, name, lat, lon, capacity_ac_mw, capacity_dc_mwp, connection, state_code, country_code, technology).
