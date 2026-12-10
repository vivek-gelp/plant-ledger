import numpy as np
import pandas as pd
import pytest

import cleaning_planner


def test_finds_exactly_the_washes_not_done(plant_data, ledger, truth):
    v = cleaning_planner.verify_washes(ledger, plant_data.cleaning_log)
    bad = {(str(r.date), r.inverter_id) for r in v[v["verified"] == False].itertuples()}  # noqa: E712
    assert bad == {(w["date"], w["inverter_id"]) for w in truth["skipped_washes"]}


def test_plan_respects_daily_cap_and_rain(ledger, plant_data):
    plan = cleaning_planner.wash_plan(ledger, plant_data.plant, plant_data.rain_forecast)
    per_day = plan.dropna(subset=["wash_on"]).groupby("wash_on").size()
    assert (per_day <= plant_data.plant["max_washes_per_day"]).all()
    assert set(plan["action"]) <= {"wash", "wait", "wait for rain"}


def _exp_day(ledger):
    return ledger.inv_daily["expected_mwh"].tail(14).median()


def test_wash_saves_only_the_dust_already_there(ledger, plant_data):
    """Pre-merge review, fix 8: dust that settles after the wash arrives either way."""
    last = ledger.inv_daily.index[-1].tz_localize(None).normalize()
    rain = pd.DataFrame({"date": [(last + pd.Timedelta(days=k)).date() for k in (1, 2, 3, 4)],
                         "rain_mm": [0, 0, 0, 12]})
    plan = cleaning_planner.wash_plan(ledger, plant_data.plant, rain).set_index("inverter_id")
    tariff = plant_data.plant["contract_rate_inr_kwh"] * 1000
    cost = plant_data.plant["cost_per_wash_inr"]
    e = _exp_day(ledger)
    soil = ledger.inv_daily["soiling_frac"].iloc[-1]
    assert (plan["days_to_useful_rain"] == 3).all()
    for inv, r in plan.iterrows():
        assert r["net_benefit_inr"] == pytest.approx(soil[inv] * e[inv] * tariff * 3 - cost, abs=1)
        assert r["action"] == ("wash" if r["net_benefit_inr"] > 0 else "wait for rain")


def test_no_rain_uses_the_economic_wash_level_not_a_7_day_cutoff(ledger, plant_data):
    """With no rain coming, washing is due once dust reaches sqrt(2 * cost * rate / daily value)."""
    plan = cleaning_planner.wash_plan(ledger, plant_data.plant, None).set_index("inverter_id")
    tariff = plant_data.plant["contract_rate_inr_kwh"] * 1000
    cost = plant_data.plant["cost_per_wash_inr"]
    e = _exp_day(ledger)
    soil = ledger.inv_daily["soiling_frac"].iloc[-1]
    rate = cleaning_planner.soiling_rates(ledger)
    for inv, r in plan.iterrows():
        level = np.sqrt(2 * cost * rate[inv] / (e[inv] * tariff))
        assert r["wash_level_pct"] == pytest.approx(100 * level, abs=0.01)
        assert r["action"] == ("wash" if soil[inv] >= level else "wait")
        assert r["days_to_useful_rain"] is None or np.isnan(r["days_to_useful_rain"])
