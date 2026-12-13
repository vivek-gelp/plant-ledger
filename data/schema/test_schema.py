"""Applies 001_plant_ledger.sql twice to a throwaway Postgres and checks it is locked down.

Pre-merge review, fix 9: customers, customer_members and the ledger partition had no row-level
security, the only partition ended on 31 Dec 2026, and the policy block failed on a second run.
Supabase-only pieces are stubbed: auth.uid(), and geography becomes text (no PostGIS here).
Skipped when no Postgres server binaries are installed.
"""
from pathlib import Path

import pytest

SQL_FILES = [Path(__file__).with_name(n) for n in ("001_plant_ledger.sql", "002_demo_read.sql", "003_lock_customer_id.sql", "004_public_dsm_audits.sql")]
@pytest.fixture(scope="module")
def applied(pg_factory):
    pg = pg_factory()
    for _ in range(2):  # every file must be safe to run twice
        for f in SQL_FILES:
            pg(f.read_text().replace("geography(point, 4326)", "text"))
    pg("grant select on all tables in schema public to app_user;")
    return pg


def test_every_table_and_partition_has_row_level_security(applied):
    rows = applied("select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                   "where n.nspname = 'public' and c.relkind in ('r','p') order by 1").stdout.split()
    tables = dict(r.split("|") for r in rows)
    assert {"customers", "customer_members", "ledger_daily", "ledger_daily_2026", "ledger_daily_default"} <= set(tables)
    assert [t for t, on in tables.items() if on != "t"] == []


def test_writes_after_2026_do_not_fail(applied):
    applied("insert into customers values ('00000000-0000-0000-0000-000000000001', 'c1') on conflict do nothing;"
            "insert into plants (plant_id, customer_id, name) values ('p1', '00000000-0000-0000-0000-000000000001', 'P1') "
            "on conflict do nothing;"
            "insert into ledger_daily (customer_id, plant_id, date) values "
            "('00000000-0000-0000-0000-000000000001', 'p1', '2027-01-01'), "
            "('00000000-0000-0000-0000-000000000001', 'p1', '2034-06-01') on conflict do nothing;")
    assert applied("select count(*) from ledger_daily_default").stdout.strip() == "1"


def test_a_user_sees_only_their_customers_rows(applied):
    a, b = "00000000-0000-0000-0000-00000000000a", "00000000-0000-0000-0000-00000000000b"
    applied(f"insert into customers values ('{a}', 'A'), ('{b}', 'B') on conflict do nothing;"
            f"insert into customer_members values ('{a}', '{a}') on conflict do nothing;"
            f"insert into plants (plant_id, customer_id, name) values ('pa', '{a}', 'A1'), ('pb', '{b}', 'B1') "
            "on conflict do nothing;"
            f"insert into ledger_daily (customer_id, plant_id, date) values ('{a}', 'pa', '2026-05-01'), "
            f"('{b}', 'pb', '2026-05-01') on conflict do nothing;")
    as_a = f"set role app_user; set test.uid = '{a}';"
    assert applied(as_a + "select string_agg(name, ',' order by name) from customers").stdout.strip() == "A"
    assert applied(as_a + "select string_agg(plant_id, ',') from ledger_daily").stdout.strip() == "pa"
    # a partition read directly is closed too
    assert applied(as_a + "select count(*) from ledger_daily_2026").stdout.strip() == "0"
    assert applied("set role app_user; select count(*) from customers").stdout.strip() == "0"


def test_demo_customer_is_public_and_others_are_not(applied):
    demo, other = "00000000-0000-0000-0000-0000000000d0", "00000000-0000-0000-0000-0000000000e0"
    applied(f"insert into customers (customer_id, name, is_demo) values ('{demo}', 'Demo', true), ('{other}', 'Real', false) "
            "on conflict do nothing;"
            f"insert into plants (plant_id, customer_id, name) values ('demo1', '{demo}', 'Sample'), ('real1', '{other}', 'Real') "
            "on conflict do nothing;"
            f"insert into ledger_daily (customer_id, plant_id, date) values ('{demo}', 'demo1', '2026-05-01'), "
            f"('{other}', 'real1', '2026-05-01') on conflict do nothing;")
    anon = "set role app_user;"  # no auth.uid(): an anonymous visitor
    assert applied(anon + "select string_agg(plant_id, ',' order by plant_id) from plants").stdout.strip() == "demo1"
    assert applied(anon + "select string_agg(plant_id, ',') from ledger_daily").stdout.strip() == "demo1"
    assert applied(anon + "select string_agg(name, ',') from customers").stdout.strip() == "Demo"
    assert applied(anon + "select count(*) from ledger_daily_2026").stdout.strip() == "0"


def test_old_curtailment_table_is_brought_to_the_reviewed_shape(pg_factory):
    """Supabase already ran an earlier 001; create-if-not-exists alone would keep claimable_inr."""
    pg = pg_factory()
    pg("create table curtailment_claims (customer_id uuid not null, plant_id text not null, "
       "start_ts timestamptz not null, claimable_inr numeric, primary key (plant_id, start_ts));")
    for f in SQL_FILES:
        pg(f.read_text().replace("geography(point, 4326)", "text"))
    cols = set(pg("select column_name from information_schema.columns "
                  "where table_name = 'curtailment_claims'").stdout.split())
    assert "claimable_inr" not in cols
    assert {"issued_by", "reason", "lost_energy_method", "review_value_inr"} <= cols


def test_customer_id_never_changes_on_an_existing_row(applied):
    """Review follow-up: an upsert (REST merge-duplicates included) must not move a row to another customer."""
    applied("insert into customers values ('00000000-0000-0000-0000-0000000000c1', 'c1') on conflict do nothing;"
            "insert into customers values ('00000000-0000-0000-0000-0000000000c2', 'c2') on conflict do nothing;"
            "insert into plants (plant_id, customer_id, name) values ('lock1', '00000000-0000-0000-0000-0000000000c1', 'L') "
            "on conflict do nothing;"
            "insert into ledger_daily (customer_id, plant_id, date) values "
            "('00000000-0000-0000-0000-0000000000c1', 'lock1', '2026-05-01') on conflict do nothing;")
    for t, where in [("plants", "plant_id = 'lock1'"), ("ledger_daily", "plant_id = 'lock1'")]:
        r = applied(f"update {t} set customer_id = '00000000-0000-0000-0000-0000000000c2' where {where};", ok=False)
        assert r.returncode != 0 and "customer_id" in r.stderr, t
    applied("update plants set name = 'renamed' where plant_id = 'lock1';")  # other updates still work


def test_public_dsm_audits_are_readable_by_anyone_and_writable_by_no_one(applied):
    applied("insert into public_dsm_audits (audit_id, rpc, entity, period_start, period_end) "
            "values ('t-audit', 'ERPC', 'X', '2025-11-17', '2025-11-23') on conflict do nothing;"
            "insert into public_dsm_audit_days (audit_id, date) values ('t-audit', '2025-11-17') on conflict do nothing;")
    rls = applied("select bool_and(relrowsecurity) from pg_class where relkind = 'r' and relname like 'public_dsm_audit%'").stdout.strip()
    assert rls == "t"
    assert applied("set role app_user; select count(*) from public_dsm_audits").stdout.strip() == "1"
    assert applied("set role app_user; select count(*) from public_dsm_audit_days").stdout.strip() == "1"
    applied("grant insert on public_dsm_audits to app_user;")  # Supabase grants anon insert; RLS must refuse it
    r = applied("set role app_user; insert into public_dsm_audits (audit_id, rpc, entity, period_start, period_end) "
                "values ('x', 'ERPC', 'Y', '2025-11-17', '2025-11-23');", ok=False)
    assert r.returncode != 0 and "row-level security" in r.stderr
