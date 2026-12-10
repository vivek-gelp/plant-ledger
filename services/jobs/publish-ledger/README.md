# services/jobs/publish-ledger

## Purpose
Puts one plant-daily run into the Supabase tables (`data/schema`), so the web app reads results instead of running models.

## Inputs
The upload folder (plant.json) and the output folder of `services/jobs/plant-daily` (ledger_daily.csv, repair_list.csv, wash_plan.csv, curtailment_claims.csv, dsm_reconciliation.csv, run.json). A customer id. For `--rest`: `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` from environment settings.

## Outputs
Upserted rows in customers, plants, ledger_daily, repair_list, wash_plan, curtailment_claims, dsm_reconciliation and runs; or, with `--sql FILE`, the same as one idempotent SQL script.

## How to run and test
```
python services/jobs/plant-daily/plant_daily.py /tmp/sample /tmp/out --as-of 2026-05-26
python services/jobs/publish-ledger/publish_ledger.py /tmp/sample /tmp/out --customer-id <uuid> --demo --sql /tmp/load.sql
pytest -q services/jobs/publish-ledger
```
Tests check every row uses only schema columns, that the SQL loads twice into a throwaway Postgres without duplicates, and that the REST upsert sends the conflict keys.

## Depends on
services/jobs/plant-daily outputs; data/schema. Python standard library and pandas.

## How it fails
- A column renamed in a CSV or the schema fails `test_rows_use_only_schema_columns` before anything is deployed.
- REST errors (401 wrong key, 404 table missing because a migration was not applied) raise from urllib; nothing after the failing table is written. Re-run after fixing: every write is an upsert.
- `ValueError ... not synthetic`: `--demo` was given for a plant whose plant.json source does not start with "synthetic". Demo makes every row public; only the sample plant may use it.
- `plant ... belongs to another customer; nothing published` (PermissionError over REST, a raised exception in SQL): the plant_id is already in the database under a different customer. Check the customer id; plant rows are never moved between customers by this job.
- An existing customer row is never updated here, so `is_demo` and the name stay as they are; change them by hand in the database if that is really meant.

## Data freshness
Run after each plant-daily run (once a day per plant). A run's id is derived from plant and as-of date, so re-running a day overwrites it.

## Owner and status
Owner: Vivek (decides). Status: used to load the synthetic sample plant into the preview database.
