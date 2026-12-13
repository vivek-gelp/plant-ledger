"""Puts every folder's public entry on the import path for tests and jobs."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for rel in ["shared/pv-model", "shared/india-dsm-rules", "data/sources/plant-uploads", "data/sources/sample-plant", "data/sources/forecast-api", "data/sources/rpc-dsm-accounts",
            "features/plant-ledger", "features/revenue-audit", "features/cleaning-planner",
            "features/confirm-and-fix", "apps/plant-ledger-report", "services/jobs/plant-daily", "services/jobs/publish-ledger", "services/jobs/public-dsm-audit"]:
    sys.path.insert(0, str(ROOT / rel))

import json  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def sample_dir(tmp_path_factory):
    """The synthetic plant with known injected problems; truth in _truth.json."""
    import sample_plant
    d = tmp_path_factory.mktemp("sample")
    sample_plant.generate(d)
    return d


@pytest.fixture(scope="session")
def truth(sample_dir):
    return json.loads((sample_dir / "_truth.json").read_text())


@pytest.fixture(scope="session")
def plant_data(sample_dir):
    import plant_uploads
    return plant_uploads.load(sample_dir)


@pytest.fixture(scope="session")
def ledger(plant_data):
    import plant_ledger
    return plant_ledger.build(plant_data)


# ---- throwaway Postgres for schema and publishing tests (skipped when no server binaries)
import glob  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

PG_STUBS = """
create schema if not exists auth;
create or replace function auth.uid() returns uuid language sql stable
  as $$ select nullif(current_setting('test.uid', true), '')::uuid $$;
do $$ begin if not exists (select from pg_roles where rolname = 'app_user') then create role app_user; end if; end $$;
grant usage on schema public, auth to app_user;
"""


@pytest.fixture(scope="session")
def pg_factory():
    """Returns a function that makes a fresh database (Supabase bits stubbed) and a `run(sql)` for it."""
    found = sorted(glob.glob("/usr/lib/postgresql/*/bin/initdb"), reverse=True)
    initdb = found[0] if found else shutil.which("initdb")
    pg_ctl = str(Path(initdb).with_name("pg_ctl")) if initdb else None
    psql = shutil.which("psql")
    if not (initdb and pg_ctl and psql):
        pytest.skip("no Postgres server binaries")
    as_user = []
    tmp = tempfile.mkdtemp(prefix="pl-pg-")
    if os.geteuid() == 0:  # initdb refuses to run as root
        as_user = ["runuser", "-u", "postgres", "--"]
        shutil.chown(tmp, "postgres")
    data = os.path.join(tmp, "data")
    subprocess.run([*as_user, initdb, "-D", data, "-U", "postgres", "--auth=trust"], check=True, capture_output=True)
    subprocess.run([*as_user, pg_ctl, "-D", data, "-o", f"-k {tmp} -c listen_addresses='' -p 55432", "-w", "start",
                    "-l", os.path.join(tmp, "log")], check=True, capture_output=True)
    n = [0]

    def make():
        n[0] += 1
        db = f"t{n[0]}"
        subprocess.run([psql, "-h", tmp, "-p", "55432", "-U", "postgres", "-d", "postgres", "-qc", f"create database {db}"],
                       check=True, capture_output=True)

        def run(sql, ok=True):
            r = subprocess.run([psql, "-h", tmp, "-p", "55432", "-U", "postgres", "-d", db, "-v", "ON_ERROR_STOP=1",
                                "-qAt", "-c", sql], capture_output=True, text=True)
            if ok and r.returncode:
                raise AssertionError(r.stderr)
            return r
        run(PG_STUBS)
        return run

    yield make
    subprocess.run([*as_user, pg_ctl, "-D", data, "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)
