import pandas as pd

import revenue_audit


def test_wrong_official_week_is_the_only_flag(plant_data, ledger, truth):
    r = revenue_audit.reconcile_dsm(ledger, plant_data.dsm_account)
    flagged = r[r["flag"]]
    assert list(flagged.index.strftime("%Y-%m-%d")) == [truth["official_account_error"]["week_start"]]
    assert abs(flagged["difference_inr"].iloc[0] - truth["official_account_error"]["error_inr"]) < 50


def test_grid_security_curtailment_is_not_claimed(plant_data, ledger, truth):
    c = revenue_audit.curtailment_claims(plant_data, ledger)
    gs = {pd.Timestamp(t) for t in truth["curtailment_grid_security_events"]}
    for _, row in c.iterrows():
        if row["start"] in gs:
            assert row["claimable_inr"] == 0 and row["grid_security"]
        else:
            assert not row["grid_security"]
    assert c["claimable_inr"].sum() > 0


def test_claim_pack_adds_up_and_skips_grid_security(plant_data, ledger, tmp_path):
    claims = revenue_audit.curtailment_claims(plant_data, ledger)
    files = revenue_audit.claim_pack(plant_data, ledger, claims, tmp_path)
    claimable = claims[claims["claimable_inr"] > 0]
    assert len(files) == 2 * len(claimable)
    for _, c in claimable.iterrows():
        tag = c["start"].strftime("%Y%m%d-%H%M")
        ev = pd.read_csv(tmp_path / f"curtailment-{tag}.csv")
        assert len(ev) == 16  # 4-hour instruction = 16 blocks
        assert abs(ev["claim_inr"].sum() - c["claimable_inr"]) < 20
        assert ev["grid_hz"].between(49.90, 50.05).all()
        assert "not legal advice" in (tmp_path / f"curtailment-{tag}.html").read_text()
