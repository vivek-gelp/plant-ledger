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
    # X trajectory for solar, CERC order 9/SM/2025 para 84(a)
    for day, x in [("2027-06-01", 0.9), ("2028-06-01", 0.75), ("2029-06-01", 0.55), ("2030-06-01", 0.30), ("2031-06-01", 0.0)]:
        assert dsm_rules.rule_for(pd.Timestamp(day), rules).x_weight_avc == x


def test_within_tolerance_costs_nothing():
    # AvC 50 MW -> 12.5 MWh per block; 4% of that = 0.5 MWh
    r = dsm_rules.block_charges(frame("2026-05-01", 10.5, 10.0), RATE)
    assert r.deviation_pct.iloc[0] == pytest.approx(4.0)
    assert r.penalty_inr.iloc[0] == 0


def test_under_injection_band_maths_fy2027():
    # 12% under, notified Reg 8(4): 0-5 at contract rate, 5-10 at 110%, beyond 10 at 200%
    mwh_per_pct = 12.5 / 100
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 - 12 * mwh_per_pct, 10.0), RATE)
    expected = (5 * 0.10 + 2 * 1.00) * mwh_per_pct * RATE * 1000
    assert r.penalty_inr.iloc[0] == pytest.approx(expected)
    assert r.settlement_inr.iloc[0] < 0


def test_x_blends_schedule_into_denominator_from_fy2028():
    # X = 0.9: denominator = 0.9 * 12.5 + 0.1 * 10 = 12.25 MWh
    r = dsm_rules.block_charges(frame("2027-06-01", 10.49, 10.0), RATE)
    assert r.deviation_pct.iloc[0] == pytest.approx(100 * 0.49 / 12.25)


def test_all_rules_have_sources_and_status():
    for r in dsm_rules.load_rules():
        assert r.source_urls and r.status in {"text-checked", "account-matched", "unverified"}


def test_same_deviation_was_free_before_april():
    r = dsm_rules.block_charges(frame("2026-03-15", 10.0 - 8 * 0.125, 10.0), RATE)
    assert r.penalty_inr.iloc[0] == 0


def test_over_injection_beyond_10pct_is_unpaid():
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 + 30 * 0.125, 10.0), RATE)
    expected = (5 * 0.10 + 20 * 1.0) * 0.125 * RATE * 1000
    assert r.penalty_inr.iloc[0] == pytest.approx(expected)


def test_regime_override_for_stay_petitioners():
    r = dsm_rules.block_charges(frame("2026-05-01", 10.0 - 8 * 0.125, 10.0), RATE,
                                regime_override="cerc-dsm-2024-solar")
    assert r.penalty_inr.iloc[0] == 0
