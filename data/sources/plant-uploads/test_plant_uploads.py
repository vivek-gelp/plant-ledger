import shutil

import pandas as pd
import pytest

import plant_uploads


def test_sample_loads_clean(plant_data):
    assert plant_data.warnings == []
    assert plant_data.meter.index.tz is not None
    assert len(plant_data.meter) == len(plant_data.schedule)


def test_bad_upload_stops_with_every_problem(sample_dir, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(sample_dir, bad)
    m = pd.read_csv(bad / "meter.csv")
    m.loc[5, "actual_mwh"] = 999          # out of range
    m.loc[6, "ts"] = m.loc[7, "ts"]        # duplicate
    m.to_csv(bad / "meter.csv", index=False)
    (bad / "weather.csv").unlink()
    with pytest.raises(plant_uploads.IngestError) as e:
        plant_uploads.load(bad)
    msg = str(e.value)
    assert "weather.csv: missing" in msg and "duplicate" in msg and "outside" in msg


def test_missing_optional_files_become_warnings(sample_dir, tmp_path):
    d = tmp_path / "lean"
    shutil.copytree(sample_dir, d)
    for f in ("scb_power_wide.csv", "frequency.csv", "cleaning_log.csv"):
        (d / f).unlink()
    data = plant_uploads.load(d)
    assert len(data.warnings) == 3 and data.scb_kw is None
