import pandas as pd
import pytest

import revenue_audit


def test_wrong_official_week_is_the_only_flag(plant_data, ledger, truth):
    r = revenue_audit.reconcile_dsm(ledger, plant_data.dsm_account)
    flagged = r[r["flag"]]
    assert list(flagged.index.strftime("%Y-%m-%d")) == [truth["official_account_error"]["week_start"]]
    assert abs(flagged["difference_inr"].iloc[0] - truth["official_account_error"]["error_inr"]) < 50


def test_grid_security_curtailment_is_not_put_up_for_review(plant_data, ledger, truth):
    c = revenue_audit.curtailment_claims(plant_data, ledger)
    gs = {pd.Timestamp(t) for t in truth["curtailment_grid_security_events"]}
    for _, row in c.iterrows():
        if row["start"] in gs:
            assert row["review_value_inr"] == 0 and row["grid_security"]
            assert row["verdict"].startswith("likely grid security")
    assert c["review_value_inr"].sum() > 0


def test_in_band_frequency_alone_is_never_called_claimable(plant_data, ledger):
    """Pre-merge review, fix 10: frequency in band does not show a curtailment was commercial."""
    c = revenue_audit.curtailment_claims(plant_data, ledger)
    assert not c["verdict"].str.contains("claimable", case=False).any()
    worth = c[c["review_value_inr"] > 0]
    assert len(worth) and worth["verdict"].str.startswith("worth reviewing").all()
    assert worth["verdict"].str.contains("voltage", case=False).all()  # says what is not checked


def test_stated_grid_security_reason_is_carried_into_the_test(plant_data, ledger, truth):
    c = revenue_audit.curtailment_claims(plant_data, ledger).set_index("start")
    for t in truth["curtailment_stated_reason_events"]:
        row = c.loc[pd.Timestamp(t)]
        assert row["review_value_inr"] == 0
        assert "transmission constraint" in row["verdict"] and "SLDC" in row["verdict"]
    assert set(c["issued_by"]) == {"SLDC", "RLDC"}
    assert (c["reason"] != "").all()


def test_ppa_deemed_generation_formula_is_used_when_given(plant_data, ledger):
    """Average generation per hour x hours curtailed, minus what was generated, when the PPA says so."""
    import copy
    data = copy.copy(plant_data)
    data.plant = {**plant_data.plant, "ppa_deemed_generation": {
        "method": "average_hourly", "period": "month", "hours": "daylight", "subtract_actual": True,
        "clause": "PPA art. 4.10 (test)"}}
    c = revenue_audit.curtailment_claims(data, ledger)
    b = ledger.blocks
    row = c[c["verdict"].str.startswith("worth reviewing")].iloc[0]
    naive = b.index.tz_localize(None)
    month = b[naive.to_period("M") == row["start"].tz_localize(None).to_period("M")]
    free = month[~month["curtailed"] & (month["poa_wm2"] > 0)]
    avg_per_hour = free["actual_mwh"].sum() / (len(free) / 4)
    m = (b.index >= row["start"]) & (b.index < row["end"])
    hours = ((b.loc[m, "poa_wm2"] > 0).sum()) / 4
    expect = avg_per_hour * hours - b.loc[m, "actual_mwh"].sum()
    assert row["lost_mwh"] == pytest.approx(max(expect, 0), abs=0.01)
    assert row["lost_energy_method"] == "PPA art. 4.10 (test)"
    base = revenue_audit.curtailment_claims(plant_data, ledger)
    assert (base["lost_energy_method"] == "model: expected output at the day's soiling and faults").all()


def test_claim_pack_adds_up_and_skips_grid_security(plant_data, ledger, tmp_path):
    claims = revenue_audit.curtailment_claims(plant_data, ledger)
    files = revenue_audit.claim_pack(plant_data, ledger, claims, tmp_path)
    worth = claims[claims["review_value_inr"] > 0]
    assert len(files) == 2 * len(worth)
    for _, c in worth.iterrows():
        tag = c["start"].strftime("%Y%m%d-%H%M")
        ev = pd.read_csv(tmp_path / f"curtailment-{tag}.csv")
        assert len(ev) == 16  # 4-hour instruction = 16 blocks
        assert abs(ev["claim_inr"].sum() - c["review_value_inr"]) < 20
        assert ev["grid_hz"].between(49.90, 50.05).all()
        page = (tmp_path / f"curtailment-{tag}.html").read_text()
        assert "not legal advice" in page
        # fix 11: the judgment is linked with its paragraphs
        assert "aptel.gov.in" in page and "Appeal No. 108 of 2018" in page and "181" in page
        # para 181's five conditions are listed for counsel; only frequency is tested by the pack
        assert all(cond in page for cond in revenue_audit.PARA_181_CONDITIONS)
        assert "186" in page and "Tanot Wind Power Ventures" in page


def test_ppa_formula_without_subtracting_actual(plant_data, ledger):
    import copy
    data = copy.copy(plant_data)
    data.plant = {**plant_data.plant, "ppa_deemed_generation": {
        "method": "average_hourly", "period": "month", "hours": "daylight", "subtract_actual": False}}
    c = revenue_audit.curtailment_claims(data, ledger)
    worth = c[c["verdict"].str.startswith("worth reviewing")]
    assert (worth["lost_mwh"] > 0).all() and (worth["review_value_inr"] > 0).all()
    b = ledger.blocks
    row = worth.iloc[0]
    naive = b.index.tz_localize(None)
    month = b[naive.to_period("M") == row["start"].tz_localize(None).to_period("M")]
    free = month[~month["curtailed"] & (month["poa_wm2"] > 0)]
    m = (b.index >= row["start"]) & (b.index < row["end"])
    assert row["lost_mwh"] == pytest.approx(free["actual_mwh"].mean() * (b.loc[m, "poa_wm2"] > 0).sum(), abs=0.01)
