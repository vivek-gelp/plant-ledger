"""A gap in the plant's own data must never be billed as a loss (pre-merge review, fix 7).

Real SCADA exports always have gaps. Removing three midday hours of inverter and SCB rows
used to produce a 127 MWh "outage" and move DSM penalty onto the plant.
"""
import shutil

import pandas as pd
import pytest

GAP_DAY = "2026-04-20"
GAP_FROM, GAP_TO = "2026-04-20T11:00:00+05:30", "2026-04-20T14:00:00+05:30"


def _drop_rows(path, start, end):
    df = pd.read_csv(path)
    ts = pd.to_datetime(df["ts"], utc=True)
    keep = ~((ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end)))
    df[keep].to_csv(path, index=False)
    return int((~keep).sum())


@pytest.fixture(scope="module")
def gap_case(sample_dir, tmp_path_factory):
    import plant_ledger
    import plant_uploads
    d = tmp_path_factory.mktemp("gap")
    shutil.copytree(sample_dir, d, dirs_exist_ok=True)
    dropped = _drop_rows(d / "inverter_power_wide.csv", GAP_FROM, GAP_TO)
    _drop_rows(d / "scb_power_wide.csv", GAP_FROM, GAP_TO)
    data = plant_uploads.load(d)
    return dropped, data, plant_ledger.build(data)


@pytest.fixture(scope="module")
def one_inverter_gap(sample_dir, tmp_path_factory):
    """One inverter's column blank for a whole sunny day; its SCBs blank too."""
    import plant_ledger
    import plant_uploads
    d = tmp_path_factory.mktemp("gap1")
    shutil.copytree(sample_dir, d, dirs_exist_ok=True)
    data = plant_uploads.load(d)
    day = pd.Timestamp(GAP_DAY, tz="Asia/Kolkata")
    sel = (data.inverter_kw.index >= day) & (data.inverter_kw.index < day + pd.Timedelta(days=1))
    data.inverter_kw.loc[sel, "INV03"] = float("nan")
    scb_cols = [s["scb_id"] for i in data.plant["inverters"] if i["inverter_id"] == "INV03" for s in i["scbs"]]
    data.scb_kw.loc[(data.scb_kw.index >= day) & (data.scb_kw.index < day + pd.Timedelta(days=1)), scb_cols[:3]] = float("nan")
    return data, plant_ledger.build(data)


def test_missing_rows_are_not_an_outage(gap_case, ledger):
    dropped, _, gl = gap_case
    assert dropped == 12
    assert gl.days.loc[GAP_DAY, "loss_outage_mwh"] < 0.5
    assert gl.days["loss_outage_mwh"].sum() == pytest.approx(ledger.days["loss_outage_mwh"].sum(), abs=1)


def test_missing_rows_do_not_move_dsm_onto_the_plant(gap_case, ledger):
    _, _, gl = gap_case
    before = ledger.days.loc[GAP_DAY, "dsm_plant_inr"]
    assert abs(gl.days.loc[GAP_DAY, "dsm_plant_inr"] - before) < 0.05 * max(abs(before), 10_000)
    # the official penalty does not depend on our data: it comes from the meter
    assert gl.days.loc[GAP_DAY, "dsm_penalty_inr"] == pytest.approx(ledger.days.loc[GAP_DAY, "dsm_penalty_inr"])


def test_gap_is_reported(gap_case):
    _, data, gl = gap_case
    assert gl.days.loc[GAP_DAY, "data_gap_blocks"] == 12
    assert gl.days["data_gap_blocks"].drop(pd.Timestamp(GAP_DAY, tz="Asia/Kolkata")).sum() == 0
    assert any("inverter_power_wide.csv" in w and "12" in w for w in data.warnings)


def test_gap_energy_is_unattributed_not_a_cause(gap_case, ledger):
    _, _, gl = gap_case
    d, d0 = gl.days.loc[GAP_DAY], ledger.days.loc[GAP_DAY]
    for c in ["loss_fault_mwh", "loss_soiling_mwh", "loss_outage_mwh"]:
        assert d[c] <= d0[c] + 0.5
    parts = d[["loss_fault_mwh", "loss_soiling_mwh", "loss_outage_mwh", "loss_curtailment_mwh", "loss_unexplained_mwh"]].sum()
    assert parts == pytest.approx(d["loss_total_mwh"], abs=1e-6)
    # total loss in the gap comes from the meter, so it is close to the no-gap ledger
    assert d["loss_total_mwh"] == pytest.approx(d0["loss_total_mwh"], rel=0.1, abs=2)


def test_one_blank_inverter_is_not_an_outage_or_fault(one_inverter_gap, ledger):
    data, gl = one_inverter_gap
    assert gl.days.loc[GAP_DAY, "loss_outage_mwh"] < 0.5
    assert gl.days.loc[GAP_DAY, "data_gap_blocks"] > 30
    s = gl.scb_daily
    day = s[(s["date"] == pd.Timestamp(GAP_DAY, tz="Asia/Kolkata")) & (s["inverter_id"] == "INV03")]
    s0 = ledger.scb_daily
    day0 = s0[(s0["date"] == pd.Timestamp(GAP_DAY, tz="Asia/Kolkata")) & (s0["inverter_id"] == "INV03")]
    assert day["faulty"].sum() <= day0["faulty"].sum()
