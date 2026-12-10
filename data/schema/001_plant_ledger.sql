-- Plant Ledger tables (draft, milestone 4). Private rows carry customer_id; RLS enforces access.
-- Safe to run more than once. Every table, every partition included, has row-level security on:
-- Supabase exposes the public schema through its API, so a table without RLS is readable by anyone
-- with the anon key. Tested by data/schema/test_schema.py against a real Postgres.
create table if not exists customers (customer_id uuid primary key default gen_random_uuid(), name text not null);
create table if not exists customer_members (customer_id uuid references customers, user_id uuid not null, primary key (customer_id, user_id));

create table if not exists plants (
  plant_id text primary key, customer_id uuid not null references customers,
  globe_plant_id text,  -- link to renewables-globe plants.plant_id
  name text not null, geom geography(point, 4326),
  capacity_ac_mw numeric, capacity_dc_mwp numeric, connection text check (connection in ('ists','state','distribution')),
  state_code text, country_code text default 'IND', technology text default 'solar', status text, commissioned_year int,
  contract_rate_inr_kwh numeric, dsm_regime_override text, source text, as_of date);

create table if not exists ledger_daily (
  customer_id uuid not null, plant_id text not null references plants, date date not null,
  expected_mwh numeric, actual_mwh numeric, revenue_inr numeric,
  loss_soiling_inr numeric, loss_fault_inr numeric, loss_outage_inr numeric, loss_curtailment_inr numeric, loss_unexplained_inr numeric,
  dsm_penalty_inr numeric, dsm_forecast_inr numeric, dsm_curtailment_inr numeric, dsm_plant_inr numeric, dsm_rule text,
  data_gap_blocks int, run_id uuid, primary key (plant_id, date)) partition by range (date);
-- one partition per year; the default partition catches any year not yet created, so writes never fail.
-- Add the next year's partition each December (and move rows out of default if any landed there).
do $$ declare y int; begin
  for y in 2025..2030 loop
    execute format('create table if not exists %I partition of ledger_daily for values from (%L) to (%L)',
                   'ledger_daily_' || y, make_date(y, 1, 1), make_date(y + 1, 1, 1));
  end loop; end $$;
create table if not exists ledger_daily_default partition of ledger_daily default;

create table if not exists repair_list (customer_id uuid not null, plant_id text not null, as_of date not null, scb_id text not null,
  loss_pct numeric, likely_fault text, since date, inr_per_day numeric, status text default 'open', primary key (plant_id, as_of, scb_id));
create table if not exists wash_plan (customer_id uuid not null, plant_id text not null, as_of date not null, inverter_id text not null,
  soiling_pct numeric, net_benefit_inr numeric, action text, wash_on date, primary key (plant_id, as_of, inverter_id));
create table if not exists curtailment_claims (customer_id uuid not null, plant_id text not null, start_ts timestamptz not null, end_ts timestamptz,
  instructed_mw numeric, lost_mwh numeric, freq_min_hz numeric, freq_max_hz numeric, issued_by text, reason text, lost_energy_method text, review_value_inr numeric, verdict text, primary key (plant_id, start_ts));
create table if not exists dsm_reconciliation (customer_id uuid not null, plant_id text not null, week_start date not null,
  ours_inr numeric, official_inr numeric, difference_inr numeric, flag boolean, primary key (plant_id, week_start));
create table if not exists runs (run_id uuid primary key default gen_random_uuid(), customer_id uuid not null, plant_id text not null,
  as_of date not null, started_at timestamptz default now(), log jsonb);

-- Row-level security on every table in this file, partitions included (a partition queried
-- directly does not inherit its parent's policies). Policies are dropped and re-created so the
-- file can run twice.
do $$ declare t text; begin
  for t in select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public' and c.relkind in ('r', 'p')
             and (c.relname in ('customers','customer_members','plants','ledger_daily','repair_list','wash_plan',
                                'curtailment_claims','dsm_reconciliation','runs') or c.relname like 'ledger\_daily\_%') loop
    execute format('alter table %I enable row level security', t);
  end loop;
  -- customer-owned tables: members of the customer may read; writes come only from the service role
  foreach t in array array['plants','ledger_daily','repair_list','wash_plan','curtailment_claims','dsm_reconciliation','runs'] loop
    execute format('drop policy if exists %I on %I', t || '_read', t);
    execute format('create policy %I on %I for select using (customer_id in (select customer_id from customer_members where user_id = auth.uid()))', t || '_read', t);
  end loop;
  drop policy if exists customer_members_read on customer_members;
  create policy customer_members_read on customer_members for select using (user_id = auth.uid());
  drop policy if exists customers_read on customers;
  create policy customers_read on customers for select
    using (customer_id in (select customer_id from customer_members where user_id = auth.uid()));
end $$;
