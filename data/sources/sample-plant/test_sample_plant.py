def test_sample_has_every_file_and_truth(sample_dir, truth):
    names = {p.name for p in sample_dir.iterdir()}
    for f in ["plant.json", "weather.csv", "meter.csv", "schedule.csv", "scb_power_wide.csv", "inverter_power_wide.csv",
              "frequency.csv", "cleaning_log.csv", "curtailment_log.csv", "dsm_account_weekly.csv", "_truth.json"]:
        assert f in names
    assert len(truth["faults"]) == 6 and len(truth["skipped_washes"]) == 2
