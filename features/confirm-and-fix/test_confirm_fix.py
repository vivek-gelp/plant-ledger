import confirm_fix


def test_flags_every_injected_fault_and_nothing_else(ledger, plant_data, truth):
    f = confirm_fix.flags(ledger, plant_data.plant, lookback_days=7)
    assert set(f["scb_id"]) == {x["scb_id"] for x in truth["faults"]}


def test_single_open_string_named(ledger, plant_data, truth):
    f = confirm_fix.flags(ledger, plant_data.plant).set_index("scb_id")
    one = [x["scb_id"] for x in truth["faults"] if abs(x["loss_fraction"] - 1 / 12) < 0.01]
    assert all(f.loc[s, "likely_fault"].startswith("1 string") for s in one)


def test_outage_listed(ledger, truth):
    o = confirm_fix.outages(ledger)
    assert str(o["date"].iloc[0].date()) == truth["trip"]["from"]
