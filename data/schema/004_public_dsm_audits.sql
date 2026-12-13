-- Public DSM audits: our recomputation of an RE generator's deviation charges against the
-- regional power committee's published weekly account. Built only from public statutory accounts,
-- so these tables carry no customer_id and anyone may read them; only the service role writes.
-- Kept apart from customer tables (docs/scale.md: public and customer data in separate tables).
-- Safe to run more than once. Tested by data/schema/test_schema.py.
create table if not exists public_dsm_audits (
  audit_id text primary key,                -- e.g. erpc-2025-11-17-talcher-solar
  rpc text not null, entity text not null, period_start date not null, period_end date not null,
  contract_rate_inr_kwh numeric, avc_mw numeric, rule_ids text[],
  account_payable_inr numeric, account_receivable_inr numeric, account_net_inr numeric,
  engine_payable_inr numeric, engine_receivable_inr numeric, engine_net_inr numeric,
  blocks int, blocks_over_rs1 int, max_block_gap_inr numeric,
  over_injection_blocks_above_50_05_hz int,
  source_title text, publisher text, listing_url text, fetched_at timestamptz, revision_note text,
  as_of timestamptz default now());
create table if not exists public_dsm_audit_days (
  audit_id text not null references public_dsm_audits (audit_id) on delete cascade,
  date date not null,
  account_net_inr numeric, engine_net_inr numeric, gap_inr numeric,
  deviation_mwh numeric, blocks_beyond_first_band int,
  primary key (audit_id, date));

alter table public_dsm_audits enable row level security;
alter table public_dsm_audit_days enable row level security;
drop policy if exists public_dsm_audits_read on public_dsm_audits;
create policy public_dsm_audits_read on public_dsm_audits for select using (true);
drop policy if exists public_dsm_audit_days_read on public_dsm_audit_days;
create policy public_dsm_audit_days_read on public_dsm_audit_days for select using (true);
