# data/schema

## Purpose
Postgres (Supabase) tables for Plant Ledger outputs, so the web app reads results instead of running models.

## Inputs
Outputs of services/jobs/plant-daily (customer tables) and services/jobs/public-dsm-audit (public audit tables).

## Outputs
`001_plant_ledger.sql`: plants, ledger_daily, repair_list, wash_plan, curtailment_claims, dsm_reconciliation, runs; customers and customer_members; all with row-level security, partitions included. `ledger_daily` has yearly partitions 2025 to 2030 plus a default partition.
`002_demo_read.sql`: the demo customer (`is_demo`) is readable without login; brings an older `curtailment_claims` to the reviewed columns.
`003_lock_customer_id.sql`: a trigger on every customer-owned table refuses any update that changes `customer_id`.
`004_public_dsm_audits.sql`: `public_dsm_audits` and `public_dsm_audit_days`, our recomputation of a generator's DSM charges beside a regional power committee's published weekly account. Public statutory data, so anyone may read; no write policy, so only the service role (the public-dsm-audit job) writes. Holds no customer data.

## How to run and test
Apply with the Supabase CLI (`supabase db push`) in a Mumbai-region project. Applied to the preview project (plant-ledger, Mumbai) in file order, each only after its pull request merges. Every file is safe to run twice.

`pytest -q data/schema` starts a throwaway local Postgres, applies the file twice (with `auth.uid()` stubbed and geography as text), and checks that every table has RLS, that a 2027 or later write succeeds, and that a user sees only their own customer's rows. It skips if no Postgres server binaries are installed.

## Depends on
Supabase (Postgres 15+).

## How it fails
A row without customer_id is rejected (NOT NULL); a user sees nothing if their customer_id is not in `customer_members`.
Rows landing in `ledger_daily_default` mean the next year's partition was not created: add it each December and move those rows. A new table added without RLS fails `test_schema.py`.

## Data freshness
Written once per plant per day by the daily job.

## Owner and status
Owner: Vivek. Status: draft, not applied.
