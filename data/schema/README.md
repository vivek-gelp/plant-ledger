# data/schema

## Purpose
Postgres (Supabase) tables for Plant Ledger outputs, so the web app reads results instead of running models.

## Inputs
Outputs of services/jobs/plant-daily.

## Outputs
`001_plant_ledger.sql`: plants, ledger_daily, repair_list, wash_plan, curtailment_claims, dsm_reconciliation, runs; all with customer_id and row-level security.

## How to run and test
Apply with the Supabase CLI (`supabase db push`) in a Mumbai-region project. Not applied yet: milestone 4.

## Depends on
Supabase (Postgres 15+).

## How it fails
A row without customer_id is rejected (NOT NULL); a user sees nothing if their customer_id is not in `customer_members`.

## Data freshness
Written once per plant per day by the daily job.

## Owner and status
Owner: Vivek. Status: draft, not applied.
