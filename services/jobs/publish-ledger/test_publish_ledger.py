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
        def do_GET(self):  # ownership check: plant not yet in the database
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"[]")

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


# Review, before real customer data: one wrong flag or a reused plant_id must not publish or move a
# customer's ledger.
OTHER = "00000000-0000-0000-0000-0000000000b2"


def _db(pg_factory):
    run = pg_factory()
    for f in SCHEMA:
        run(f.read_text().replace("geography(point, 4326)", "text"))
    return run


def test_demo_refused_for_a_plant_not_marked_synthetic(sample_dir, tmp_path):
    import shutil
    up = tmp_path / "up"
    shutil.copytree(sample_dir, up)
    plant = json.loads((up / "plant.json").read_text())
    (up / "plant.json").write_text(json.dumps({**plant, "source": "customer upload 2026-05-27"}))
    out = tmp_path / "out"
    plant_daily.run(sample_dir, out, "2026-05-26")
    with pytest.raises(ValueError, match="synthetic"):
        publish_ledger.rows(up, out, DEMO, demo=True)
    assert publish_ledger.rows(up, out, DEMO, demo=False)["customers"][0]["is_demo"] is False


def test_publishing_never_flips_is_demo_on_an_existing_customer(published, pg_factory):
    run = _db(pg_factory)
    run(f"insert into customers (customer_id, name, is_demo) values ('{DEMO}', 'Real customer', false);")
    run(publish_ledger.to_sql(published))  # published was built with demo=True
    assert run("select is_demo from customers").stdout.strip() == "f"


def test_sql_refuses_a_plant_owned_by_another_customer(published, pg_factory):
    run = _db(pg_factory)
    run(f"insert into customers (customer_id, name) values ('{OTHER}', 'A');"
        f"insert into plants (plant_id, customer_id, name) values ('{published['plants'][0]['plant_id']}', '{OTHER}', 'A plant');")
    r = run(publish_ledger.to_sql(published), ok=False)
    assert r.returncode != 0 and "another customer" in r.stderr
    assert run("select customer_id from plants").stdout.strip() == OTHER
    assert run("select count(*) from ledger_daily").stdout.strip() == "0"


def test_rest_refuses_a_plant_owned_by_another_customer(published):
    posted = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps([{"customer_id": OTHER}]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            posted.append(self.path)
            self.send_response(201)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(PermissionError, match="another customer"):
            publish_ledger.upsert_rest(published, f"http://127.0.0.1:{srv.server_port}", "k")
    finally:
        srv.shutdown()
    assert posted == []
