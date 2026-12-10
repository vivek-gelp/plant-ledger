import pandas as pd
import pytest

import dsm_rules

RATE = 2.6  # Rs/kWh


def frame(day, actual, schedule, avc=50):
    idx = pd.DatetimeIndex([pd.Timestamp(f"{day} 12:00", tz="Asia/Kolkata")])
    return pd.DataFrame({"actual_mwh": [actual], "schedule_mwh": [schedule], "avc_mw": [avc]}, index=idx)


def test_rule_switches_on_1_april_2026():
    rules = dsm_rules.load_rules()
    assert dsm_rules.rule_for(pd.Timestamp("2026-03-31"), rules).id == "cerc-dsm-2024-solar"
    assert dsm_rules.rule_for(pd.Timestamp("2026-04-01"), rules).id == "cerc-dsm-2024-solar-fy2027"
    assert dsm_rules.rule_for(pd.Timestamp("2027-06-01"), rules).x_weight_avc == 0.9


def test_within_tolerance_costs_nothing():
    # AvC 50 MW -> 12.5 MWh per block; 4% of that = 0.5 MWh
    r = dsm_rules.block_charges(frame("2026-05-01", 10.5, 10.0), RATE)
    assert r.deviation_pct.iloc[0] == pytest.approx(4.0)
    assert r.penalty_inr.iloc[0] == 0


def test_under_injection_band_maths_fy2027():
    # 12% under: 0-5 free, 5-10 at +10%, 10-12 at +50%
    mwh_per_pct = 12.5 / 100
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 - 12 * mwh_per_pct, 10.0), RATE)
    expected = (5 * 0.10 + 2 * 0.50) * mwh_per_pct * RATE * 1000
    assert r.penalty_inr.iloc[0] == pytest.approx(expected)
    assert r.settlement_inr.iloc[0] < 0


def test_same_deviation_was_free_before_april():
    r = dsm_rules.block_charges(frame("2026-03-15", 10.0 - 8 * 0.125, 10.0), RATE)
    assert r.penalty_inr.iloc[0] == 0


def test_over_injection_beyond_20pct_is_unpaid():
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 + 30 * 0.125, 10.0), RATE)
    expected = (5 * 0.10 + 10 * 0.50 + 10 * 1.0) * 0.125 * RATE * 1000
    assert r.penalty_inr.iloc[0] == pytest.approx(expected)


def test_regime_override_for_stay_petitioners():
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 - 8 * 0.125, 10.0), RATE,
                                regime_override="cerc-dsm-2024-solar")
    assert r.penalty_inr.iloc[0] == 0
