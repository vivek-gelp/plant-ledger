# Data sources and licences used by Plant Ledger

Project-wide register: `ideas/shared-sources.md` in the project files. Rows here are the ones this repo uses.

| Source | Used by | Licence / access | Checked |
|---|---|---|---|
| Customer uploads: meter, schedule, inverter and SCB power, weather station, logs | data/sources/plant-uploads | Customer contract, read-only | n/a |
| RPC / SLDC weekly DSM accounts | features/revenue-audit | Public for ISTS (reuse terms not stated); from the customer otherwise | 10 Dec 2026, not sampled |
| Grid frequency (Grid-India) | features/revenue-audit | Not yet located; customer upload in v1 | to do |
| CERC DSM regulations and orders | shared/india-dsm-rules | Public law | 10 Dec 2026 (secondary sources, see rules.json) |
| pvlib | shared/pv-model | BSD-3-Clause | 10 Dec 2026 |
| Rain forecast (Open-Meteo paid plan or IMD) | features/cleaning-planner | Open-Meteo free tier is non-commercial | via forecasting product, to confirm |
