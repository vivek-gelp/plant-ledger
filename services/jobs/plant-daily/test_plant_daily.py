import json

import plant_daily


def test_job_runs_as_of_a_past_morning(sample_dir, tmp_path):
    log = plant_daily.run(sample_dir, tmp_path, as_of="2026-05-26")
    assert log["rows"]["days"] == 72
    for f in ["ledger_daily.csv", "repair_list.csv", "wash_plan.csv", "morning_ledger.html", "run.json"]:
        assert (tmp_path / f).exists()
    assert json.loads((tmp_path / "run.json").read_text())["as_of"] == "2026-05-26"
    assert list((tmp_path / "claim-pack").glob("curtailment-*.csv"))


def test_rerun_is_safe(sample_dir, tmp_path):
    a = plant_daily.run(sample_dir, tmp_path, as_of="2026-05-26")
    b = plant_daily.run(sample_dir, tmp_path, as_of="2026-05-26")
    assert a["totals_inr"] == b["totals_inr"]
