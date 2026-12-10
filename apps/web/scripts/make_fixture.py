"""Builds fixtures/sample.json: the synthetic sample plant as the web app reads it from Supabase.

Same rows publish-ledger writes to the database, so the fixture and the preview database match.
    python3 apps/web/scripts/make_fixture.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for rel in ["data/sources/sample-plant", "services/jobs/plant-daily", "services/jobs/publish-ledger"]:
    sys.path.insert(0, str(ROOT / rel))
import publish_ledger  # noqa: E402

import plant_daily  # noqa: E402
import sample_plant  # noqa: E402

DEMO_CUSTOMER = "00000000-0000-0000-0000-00000000de30"
AS_OF = "2026-05-26"

with tempfile.TemporaryDirectory() as t:
    up, out = Path(t) / "up", Path(t) / "out"
    sample_plant.generate(up)
    plant_daily.run(up, out, AS_OF)
    rows = publish_ledger.rows(up, out, DEMO_CUSTOMER, demo=True, customer_name="Sample customer (synthetic)")
    (ROOT / "apps/web/fixtures/sample.json").write_text(json.dumps(rows, indent=0, default=str))
    (ROOT / "apps/web/fixtures/sample-load.sql").write_text(publish_ledger.to_sql(rows))
print("wrote apps/web/fixtures/sample.json and sample-load.sql")
