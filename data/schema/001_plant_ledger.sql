-- Plant Ledger tables (draft, milestone 4). Private rows carry customer_id; RLS enforces access.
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
  run_id uuid, primary key (plant_id, date)) partition by range (date);
create table if not exists ledger_daily_2026 partition of ledger_daily for values from ('2026-01-01') to ('2027-01-01');

create table if not exists repair_list (customer_id uuid not null, plant_id text not null, as_of date not null, scb_id text not null,
  loss_pct numeric, likely_fault text, since date, inr_per_day numeric, status text default 'open', primary key (plant_id, as_of, scb_id));
create table if not exists wash_plan (customer_id uuid not null, plant_id text not null, as_of date not null, inverter_id text not null,
  soiling_pct numeric, net_benefit_inr numeric, action text, wash_on date, primary key (plant_id, as_of, inverter_id));
create table if not exists curtailment_claims (customer_id uuid not null, plant_id text not null, start_ts timestamptz not null, end_ts timestamptz,
  instructed_mw numeric, lost_mwh numeric, freq_min_hz numeric, freq_max_hz numeric, claimable_inr numeric, verdict text, primary key (plant_id, start_ts));
create table if not exists dsm_reconciliation (customer_id uuid not null, plant_id text not null, week_start date not null,
  ours_inr numeric, official_inr numeric, difference_inr numeric, flag boolean, primary key (plant_id, week_start));
create table if not exists runs (run_id uuid primary key default gen_random_uuid(), customer_id uuid not null, plant_id text not null,
  as_of date not null, started_at timestamptz default now(), log jsonb);

do $$ declare t text; begin
  foreach t in array array['plants','ledger_daily','repair_list','wash_plan','curtailment_claims','dsm_reconciliation','runs'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy %I on %I for select using (customer_id in (select customer_id from customer_members where user_id = auth.uid()))', t || '_read', t);
  end loop; end $$;
