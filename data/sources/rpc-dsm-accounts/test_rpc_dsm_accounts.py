"""Tests on the real ERPC weekly DSM account for 17 to 23 Nov 2025 (public data, in samples/)."""
import copy
from pathlib import Path

import pytest
import rpc_dsm_accounts as rda

SAMPLE = Path(__file__).with_name("samples") / "erpc-2025-11-17"


@pytest.fixture(scope="module")
def acct():
    return rda.parse_weekly_pdf(SAMPLE / "account.pdf")


@pytest.fixture(scope="module")
def talcher_blocks():
    return rda.load_blockwise_xlsx(SAMPLE / "blockwise.xlsx", "TALCHER SOLAR")


def test_raw_files_untouched():
    rda.verify_raw(SAMPLE)
    meta = rda.json.loads((SAMPLE / "source.json").read_text())
    for info in meta["files"].values():
        assert info["url"].startswith("https://www.erpc.gov.in/") and info["fetched_at"]


def test_period_and_shape(acct):
    assert (str(acct.period_start.date()), str(acct.period_end.date())) == ("2025-11-17", "2025-11-23")
    assert acct.daywise["entity"].nunique() == 44
    assert len(acct.daywise) == 44 * 7
    assert acct.printed_totals["pool_payable_inr"] == pytest.approx(18441.01991 * 1e5)


def test_solar_rows_match_the_pdf(acct):
    """Day rows of TALCHER SOLAR typed in by hand from the PDF (page 'Day-wise schedule ...')."""
    s = acct.solar()
    assert list(s["entity"].unique()) == ["TALCHER SOLAR"]
    want = {
        "2025-11-17": (38.73, 37.404, -1.326, 23247, 10849),
        "2025-11-18": (39.108, 35.386, -3.722, 36527, 1728),
        "2025-11-19": (37.91, 37.935, 0.025, 15964, 16199),
        "2025-11-20": (36.77, 37.609, 0.839, 17053, 24893),
        "2025-11-21": (36.828, 31.371, -5.456, 52195, 989),
        "2025-11-22": (33.848, 28.66, -5.187, 52798, 4226),
        "2025-11-23": (35.125, 27.349, -7.776, 75119, 151),
    }
    got = s.set_index(s["date"].dt.strftime("%Y-%m-%d"))
    for day, row in want.items():
        assert tuple(got.loc[day, ["schedule_mwh", "actual_mwh", "deviation_mwh",
                                   "dsm_payable_inr", "dsm_receivable_inr"]]) == pytest.approx(row)
    summ = acct.summary.set_index("entity").loc["TALCHER SOLAR"]
    assert (summ["payable_inr"], summ["receivable_inr"], summ["final_payable_inr"]) == pytest.approx(
        (272902, 59036, 213866))


def test_blank_schedule_row_is_read(acct):
    inf = acct.daywise[acct.daywise["entity"] == "PVUNL_INFIRM"]
    assert len(inf) == 7 and inf["schedule_blank"].all()


@pytest.mark.parametrize("break_it", ["day_row", "summary", "drop_day", "printed_total"])
def test_mismatch_stops(acct, break_it):
    bad = copy.deepcopy(acct)
    if break_it == "day_row":
        i = bad.daywise.index[bad.daywise["entity"] == "TALCHER SOLAR"][0]
        bad.daywise.loc[i, "dsm_payable_inr"] += 50
    elif break_it == "summary":
        i = bad.summary.index[bad.summary["entity"] == "TALCHER SOLAR"][0]
        bad.summary.loc[i, "receivable_inr"] += 10
    elif break_it == "drop_day":
        bad.daywise = bad.daywise.drop(bad.daywise.index[bad.daywise["entity"] == "TALCHER SOLAR"][0])
    else:
        bad.printed_totals["total_B"] += 1000
    with pytest.raises(rda.AccountTotalsError):
        rda.check_totals(bad)


def test_blockwise_adds_up_to_pdf(acct, talcher_blocks):
    assert len(talcher_blocks) == 7 * 96
    assert (talcher_blocks["contract_rate_inr_mwh"] == 9350).all()
    rda.check_blockwise_against_account(talcher_blocks, acct, "TALCHER SOLAR")


def test_talcher_against_rules(acct, talcher_blocks):
    """Known truth from the account. AvC 10 MW is inferred: deviation % = deviation MWh / 2.5 MWh."""
    c = rda.compare_with_rules(acct, "TALCHER SOLAR", 9.35, 10.0, talcher_blocks)
    assert c["account_net_inr"] == pytest.approx(-213866)
    # day totals alone: net deviation x contract rate, off by about Rs 2,500 (1.2%) this week
    assert c["daily_estimate_net_inr"] == pytest.approx(-211338.33, abs=1)
    assert abs(c["daily"]["gap_inr"]).max() == pytest.approx(2262.40, abs=1)
    # 15-min rows through the rules engine reproduce every block to within half a paisa
    assert c["rule_ids"] == ["cerc-dsm-2024-solar"]
    assert c["max_block_gap_inr"] < 0.01
    assert c["max_deviation_pct_gap"] < 1e-6
    assert c["engine_payable_inr"] == pytest.approx(272902.38, abs=1)
    assert c["engine_receivable_inr"] == pytest.approx(59035.43, abs=1)
    assert c["blocks_by_band"]["beyond_first_band"] == 23


def test_rule_status_not_changed_by_this_check():
    import dsm_rules
    assert all(r.status != "account-matched" for r in dsm_rules.load_rules())
