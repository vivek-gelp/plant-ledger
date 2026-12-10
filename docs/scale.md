# Scale plan

Designed for 100x the first load (1 plant → 100 plants, about 5 GW), built for the first.

| What grows | Day-one choice | Upgrade when |
|---|---|---|
| Data volume | Every table keyed by plant_id + 15-min block, partitioned by month in Postgres; raw uploads kept untouched in storage with upload date; app reads daily aggregates only | Block tables pass 500M rows or a daily query passes 2 s, then move block data to columnar storage (Parquet/ClickHouse) |
| Plants (customers) | customer_id and plant_id on every private row, row-level security in Supabase; public data (rules, grid frequency) in separate tables | First customer asks for SSO or own hosting |
| Sources | Each data source is an adapter folder writing the same upload contract; a new inverter make or state regime is a new folder or rules row | A source needs a live stream, then add a streaming ingest service |
| Regulations | DSM and PPA rules are dated data rows with source links | A second country, then a rules package per country |
| Features | Each behind its folder's entry point and a switch in the daily job | A feature needs its own scaling or team, then it becomes a service |
| Jobs | Each plant-day run is independent, re-runnable (--as-of), logged in run.json | A run passes 10 minutes or 50 plants, then a queue with workers, one plant per task |
| Models | Expected power and forecasts run as batch jobs; the app only reads results | Users need intraday alerts fresher than 15 minutes |
| Cost | Monthly budget with alerts; target under Rs 2,000 per plant per month to run | Spend passes budget two months running |
| Reliability | Error tracking, daily backups, an alert when a plant's upload is a day late | First paying customer, then a stated uptime target |
| Compliance | Read-only, India-hosted data, access logs, SBOM (CEA cyber rules for 50 MW+ from 1 Apr 2027) | First 50 MW+ customer, then a formal CEA compliance review |
| People | README per folder with fixed headings (checked in CI), decision files, review on every PR | A second developer joins, then named folder owners |
