import pandas as pd


def test_losses_add_up(ledger):
    d = ledger.days
    parts = d[["loss_fault_mwh", "loss_soiling_mwh", "loss_outage_mwh", "loss_curtailment_mwh", "loss_unexplained_mwh"]].sum(axis=1)
    assert (parts - d["loss_total_mwh"]).abs().max() < 1e-6
    # what we cannot explain stays small on synthetic data
    assert d["loss_unexplained_mwh"].sum() < 0.1 * d["loss_total_mwh"].sum()


def test_dsm_split_adds_up(ledger):
    d = ledger.days
    assert abs((d["dsm_forecast_inr"] + d["dsm_curtailment_inr"] + d["dsm_plant_inr"] - d["dsm_penalty_inr"]).sum()) < 1


def test_inverter_trip_is_an_outage(ledger, truth):
    start = pd.Timestamp(truth["trip"]["from"]).tz_localize("Asia/Kolkata")
    lost = ledger.days.loc[start:start + pd.Timedelta(days=1), "loss_outage_mwh"]
    assert (lost > 10).all()  # 2.5 MW inverter for a sunny day
    assert ledger.days["loss_outage_mwh"].drop(lost.index).sum() < 1


def test_curtailment_only_inside_instructions(ledger):
    b = ledger.blocks
    assert b.loc[~b["curtailed"], "loss_curtailment_mwh"].abs().sum() == 0
    assert b.loc[b["curtailed"], "loss_curtailment_mwh"].sum() > 50


def test_soiling_rate_matches_truth(ledger, truth):
    import cleaning_planner
    est = cleaning_planner.soiling_rates(ledger)
    tr = pd.Series(truth["soiling_rate_per_day"])
    assert (est - tr).abs().max() < 0.0005


def test_dsm_rule_changes_on_1_april(ledger):
    d = ledger.days
    assert set(d.loc[:"2026-03-31", "dsm_rule"]) == {"cerc-dsm-2024-solar"}
    assert set(d.loc["2026-04-01":, "dsm_rule"]) == {"cerc-dsm-2024-solar-fy2027"}
