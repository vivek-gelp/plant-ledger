# Plant data contract (upload format, version 1)

Every file is CSV with a header row. Timestamps are ISO 8601 with offset (`2026-05-25T11:15:00+0530`) and mark the **start** of a 15-minute block. Energy in MWh per block, power as the block's average kW.

| File | Columns | Required |
|---|---|---|
| plant.json | plant_id, name, lat, lon, capacity_ac_mw, capacity_dc_mwp, connection (ists/state/distribution), state_code (ISO 3166-2, e.g. IN-RJ), country_code (ISO3, e.g. IND), technology, contract_rate_inr_kwh, dsm_regime_override, cost_per_wash_inr, max_washes_per_day, inverters[{inverter_id, ac_kw, dc_kwp, scbs[{scb_id, dc_kwp, strings}]}], source, as_of | yes |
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

Column names and codes match the globe product's plants table (vivek-gelp/renewables-globe, data/schema/001_base.sql): plant_id, source_id, source_ref, name, country_code (ISO3), state_code (ISO 3166-2), technology, status, capacity_ac_mw, capacity_dc_mwp, connection (ists|state|distribution), commissioned_year, geom, as_of. A customer plant keeps its own plant_id and may store the globe's plant_id as globe_plant_id to link the two.

## Plant records from the globe product (pulled, not shared)

The globe product owns the public plants table in its own database. Plant Ledger keeps customer
plants in its own database and, when it needs the public record, pulls it from the globe's API
(MCP server over the same endpoints for agents):

```
GET {GLOBE_API_URL}/v1/plants/{globe_plant_id}
GET {GLOBE_API_URL}/v1/plants?country_code=IND&state_code=IN-RJ&near=27.53,71.92&radius_km=5
-> {"contract": "plants/v1", "plants": [{plant_id, source_id, source_ref, name, country_code, state_code,
    technology, status, capacity_ac_mw, capacity_dc_mwp, connection, commissioned_year, lat, lon, as_of}]}
```

Agreed with the globe thread on 10 Dec 2026 (its copy: `docs/contracts/plants-v1.md` in
vivek-gelp/renewables-globe, which is the master). Additions on their side, all optional:
`technology`, `limit` (max 1000) and `cursor` query parameters with `next_cursor` in the response;
MCP tools `get_plant(plant_id)` and `find_plants(...)`; unknown numbers are null, never 0; hidden
countries (Russia today) are never returned. `plant_id` is `'pl_' + sha1(source_id:source_ref)[:12]`.
Fields are only added within v1; a breaking change becomes plants/v2, served beside v1 for 90 days.
Live since 12 Dec 2026 at `https://renewables-globe.vercel.app` (globe PR 10): `GET /v1/plants/{id}`,
`GET /v1/plants`, `GET /v1/sources` and `POST /mcp` with tools `get_plant`, `find_plants` and `find_sources`.
List responses also carry `as_of`, `total` and, for `near` searches, `distance_km` per plant. Public,
read-only, no key. `state_code` follows the ISO 3166-2:IN list of 23 Nov 2023, so Telangana is `IN-TS`,
Odisha `IN-OD`, Chhattisgarh `IN-CG` and Uttarakhand `IN-UK` (not TG, OR, CT, UT). Plant Ledger stores
none of the old codes. No Plant Ledger code calls the API yet; the first caller adds its client in
`data/sources/` with a contract test on a recorded response.

`globe_plant_id` in Plant Ledger's plants table holds the globe's `plant_id`. Nothing in this repo
writes to the globe's database.
