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
