"""Puts every folder's public entry on the import path for tests and jobs."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for rel in ["shared/pv-model", "shared/india-dsm-rules", "data/sources/plant-uploads", "data/sources/sample-plant", "data/sources/forecast-api", "data/sources/rpc-dsm-accounts",
            "features/plant-ledger", "features/revenue-audit", "features/cleaning-planner",
            "features/confirm-and-fix", "apps/plant-ledger-report", "services/jobs/plant-daily"]:
    sys.path.insert(0, str(ROOT / rel))

import json  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def sample_dir(tmp_path_factory):
    """The synthetic plant with known injected problems; truth in _truth.json."""
    import sample_plant
    d = tmp_path_factory.mktemp("sample")
    sample_plant.generate(d)
    return d


@pytest.fixture(scope="session")
def truth(sample_dir):
    return json.loads((sample_dir / "_truth.json").read_text())


@pytest.fixture(scope="session")
def plant_data(sample_dir):
    import plant_uploads
    return plant_uploads.load(sample_dir)


@pytest.fixture(scope="session")
def ledger(plant_data):
    import plant_ledger
    return plant_ledger.build(plant_data)
