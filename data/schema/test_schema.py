"""Applies 001_plant_ledger.sql twice to a throwaway Postgres and checks it is locked down.

Pre-merge review, fix 9: customers, customer_members and the ledger partition had no row-level
security, the only partition ended on 31 Dec 2026, and the policy block failed on a second run.
Supabase-only pieces are stubbed: auth.uid(), and geography becomes text (no PostGIS here).
Skipped when no Postgres server binaries are installed.
"""
import glob
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SQL = Path(__file__).with_name("001_plant_ledger.sql")
STUBS = """
create schema if not exists auth;
create or replace function auth.uid() returns uuid language sql stable
  as $$ select nullif(current_setting('test.uid', true), '')::uuid $$;
create role app_user;
grant usage on schema public, auth to app_user;
"""


def _bin(name):
    found = shutil.which(name) if name != "initdb" else None
    for path in sorted(glob.glob(f"/usr/lib/postgresql/*/bin/{name}"), reverse=True):
        return path
    return found or shutil.which(name)


@pytest.fixture(scope="module")
def pg():
    initdb, pg_ctl, psql = _bin("initdb"), _bin("pg_ctl"), shutil.which("psql")
    if not (initdb and pg_ctl and psql):
        pytest.skip("no Postgres server binaries")
    as_user = []
    tmp = tempfile.mkdtemp(prefix="pl-pg-")
    if os.geteuid() == 0:  # initdb refuses to run as root
        as_user = ["runuser", "-u", "postgres", "--"]
        shutil.chown(tmp, "postgres")
    data, sock = os.path.join(tmp, "data"), tmp
    subprocess.run([*as_user, initdb, "-D", data, "-U", "postgres", "--auth=trust"], check=True, capture_output=True)
    subprocess.run([*as_user, pg_ctl, "-D", data, "-o", f"-k {sock} -c listen_addresses='' -p 55432", "-w", "start",
                    "-l", os.path.join(tmp, "log")], check=True, capture_output=True)

    def run(sql, user="postgres", ok=True):
        r = subprocess.run([psql, "-h", sock, "-p", "55432", "-U", user, "-d", "postgres", "-v", "ON_ERROR_STOP=1",
                            "-qAt", "-c", sql], capture_output=True, text=True)
        if ok and r.returncode:
            raise AssertionError(r.stderr)
        return r

    yield run
    subprocess.run([*as_user, pg_ctl, "-D", data, "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def applied(pg):
    sql = SQL.read_text().replace("geography(point, 4326)", "text")
    pg(STUBS)
    pg(sql)
    pg(sql)  # the file must be safe to run twice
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
