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
