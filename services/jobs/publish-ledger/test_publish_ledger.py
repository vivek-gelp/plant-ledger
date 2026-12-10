import http.server
import json
import re
import threading
from pathlib import Path

import publish_ledger
import pytest

import plant_daily

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = [ROOT / "data/schema/001_plant_ledger.sql", ROOT / "data/schema/002_demo_read.sql", ROOT / "data/schema/003_lock_customer_id.sql"]
DEMO = "00000000-0000-0000-0000-00000000de30"


@pytest.fixture(scope="module")
def published(sample_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    plant_daily.run(sample_dir, out, "2026-05-26")
    return publish_ledger.rows(sample_dir, out, DEMO, demo=True)


def _schema_columns():
    sql = re.sub(r"--[^\n]*", "", "\n".join(p.read_text() for p in SCHEMA))
    cols = {}
    for m in re.finditer(r"create table if not exists (\w+) \((.*?)\)(?: partition by[^;]*)?;", sql, re.S):
        body = re.sub(r"\([^()]*\)", "", m.group(2))
        cols[m.group(1)] = {c.strip().split()[0] for c in body.split(",") if c.strip() and
                            not c.strip().startswith(("primary", "--"))}
    cols["customers"].add("is_demo")  # added by 002
    return cols


def test_rows_use_only_schema_columns(published):
    cols = _schema_columns()
    for t, rs in published.items():
        assert rs, f"{t} has no rows"
        extra = set(rs[0]) - cols[t]
        assert not extra, f"{t}: columns not in schema {extra}"


def test_numbers_are_the_runs_numbers(published, sample_dir, tmp_path):
    days = published["ledger_daily"]
    assert len(days) == len({d["date"] for d in days})
    run = published["runs"][0]["log"]
    assert sum(d["dsm_penalty_inr"] for d in days) == pytest.approx(run["totals_inr"]["dsm_penalty_inr"], abs=2)


def test_sql_loads_into_the_schema_twice(published, pg_factory):
    run = pg_factory()
    for f in SCHEMA:
        run(f.read_text().replace("geography(point, 4326)", "text"))
    run("grant select on all tables in schema public to app_user;")  # Supabase grants this to anon
    sql = publish_ledger.to_sql(published)
    run(sql)
    run(sql)  # re-running a day overwrites, never duplicates
    n = run("select count(*) from ledger_daily").stdout.strip()
    assert int(n) == len(published["ledger_daily"])
    assert run("set role app_user; select count(*) from plants").stdout.strip() == "1"  # demo is public


def test_rest_upsert_sends_service_key_and_conflict_keys(published):
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers["apikey"], self.headers["Prefer"], len(body)))
            self.send_response(201)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        counts = publish_ledger.upsert_rest(published, f"http://127.0.0.1:{srv.server_port}", "k")
    finally:
        srv.shutdown()
    assert [p.split("?")[0] for p, *_ in seen][:2] == ["/rest/v1/customers", "/rest/v1/plants"]
    assert ("/rest/v1/ledger_daily?on_conflict=plant_id,date", "k", "resolution=merge-duplicates,return=minimal",
            len(published["ledger_daily"])) in seen
    assert counts["ledger_daily"] == len(published["ledger_daily"])


def test_web_fixture_load_script_loads(pg_factory):
    """apps/web/fixtures/sample-load.sql is what the preview database was loaded with."""
    run = pg_factory()
    for f in SCHEMA:
        run(f.read_text().replace("geography(point, 4326)", "text"))
    run((ROOT / "apps/web/fixtures/sample-load.sql").read_text())
    fx = json.loads((ROOT / "apps/web/fixtures/sample.json").read_text())
    assert int(run("select count(*) from ledger_daily").stdout) == len(fx["ledger_daily"])
    assert run("select is_demo from customers").stdout.strip() == "t"
