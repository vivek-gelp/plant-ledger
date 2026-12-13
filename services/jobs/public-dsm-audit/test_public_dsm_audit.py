"""On the real ERPC sample (17 to 23 Nov 2025): the audit rows match the account to the rupee."""
from pathlib import Path

import public_dsm_audit
import pytest

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "data/sources/rpc-dsm-accounts/samples/erpc-2025-11-17"


@pytest.fixture(scope="module")
def audit():
    return public_dsm_audit.rows(SAMPLE)


def test_talcher_solar_week_matches_the_printed_account(audit):
    a = audit["public_dsm_audits"]
    assert [r["entity"] for r in a] == ["TALCHER SOLAR"]
    r = a[0]
    assert r["audit_id"] == "erpc-2025-11-17-talcher-solar"
    # printed in the PDF summary: payable 2.72902 lakh, receivable 0.59036 lakh
    assert r["account_payable_inr"] == pytest.approx(272_902, abs=1)
    assert r["account_receivable_inr"] == pytest.approx(59_036, abs=1)
    assert r["engine_net_inr"] == pytest.approx(r["account_net_inr"], abs=2)
    assert r["blocks"] == 672 and r["blocks_over_rs1"] == 0 and r["max_block_gap_inr"] < 0.01
    assert r["rule_ids"] and r["listing_url"].startswith("https://www.erpc.gov.in/")
    assert r["fetched_at"] and "ERPC" in r["publisher"]


def test_days_add_up_to_the_week(audit):
    days = audit["public_dsm_audit_days"]
    assert [d["date"] for d in days] == [f"2025-11-{d}" for d in range(17, 24)]
    week = audit["public_dsm_audits"][0]
    assert sum(d["account_net_inr"] for d in days) == pytest.approx(week["account_net_inr"], abs=1)
    assert all(abs(d["gap_inr"]) < 1 for d in days)


def test_a_changed_raw_file_stops_the_audit(tmp_path):
    import shutil
    bad = tmp_path / "erpc"
    shutil.copytree(SAMPLE, bad)
    with open(bad / "account.pdf", "ab") as f:
        f.write(b"x")
    with pytest.raises(Exception, match="sha256"):
        public_dsm_audit.rows(bad)


def test_sql_loads_and_is_public(audit, pg_factory):
    run = pg_factory()
    for f in ["001_plant_ledger.sql", "002_demo_read.sql", "003_lock_customer_id.sql", "004_public_dsm_audits.sql"]:
        run((ROOT / "data/schema" / f).read_text().replace("geography(point, 4326)", "text"))
    run("grant select on all tables in schema public to app_user;")
    sql = public_dsm_audit.to_sql(audit)
    run(sql)
    run(sql)  # re-running overwrites
    assert run("set role app_user; select count(*) from public_dsm_audit_days").stdout.strip() == "7"
    assert run("set role app_user; select entity from public_dsm_audits").stdout.strip() == "TALCHER SOLAR"


def test_avc_cannot_be_inferred_from_a_week_without_deviation():
    import pandas as pd
    blocks = pd.DataFrame({"deviation_mwh": [0.0, 0.01], "deviation_pct": [0.0, 0.2]})
    with pytest.raises(ValueError, match="AVC"):
        public_dsm_audit.infer_avc_mw(blocks, "QUIET SOLAR")
    blocks = pd.DataFrame({"deviation_mwh": [0.25, 0.5], "deviation_pct": [10.0, 20.0]})
    assert public_dsm_audit.infer_avc_mw(blocks, "X") == 10.0
