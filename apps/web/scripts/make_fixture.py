"""Builds fixtures/sample.json: the synthetic sample plant as the web app reads it from Supabase.

Same rows publish-ledger writes to the database, so the fixture and the preview database match.
    python3 apps/web/scripts/make_fixture.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for rel in ["data/sources/sample-plant", "services/jobs/plant-daily", "services/jobs/publish-ledger", "services/jobs/public-dsm-audit"]:
    sys.path.insert(0, str(ROOT / rel))
import public_dsm_audit  # noqa: E402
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
    # compact load script for the SQL editor (fresh database): one json_populate_recordset per table
    keep = ("as_of", "rows", "audit", "totals_inr")
    rows["runs"] = [{**r, "log": {k: v for k, v in r["log"].items() if k in keep}} for r in rows["runs"]]
    sql = []
    for t, rs in rows.items():
        cols = ",".join(rs[0])
        data = json.dumps([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in rs],
                          separators=(",", ":"), default=str)
        sql.append(f"insert into {t} ({cols}) select {cols} from json_populate_recordset(null::{t}, $j${data}$j$::json) "
                   "on conflict do nothing;")
    (ROOT / "apps/web/fixtures/sample-load.sql").write_text("\n".join(sql) + "\n")
# public DSM audits from the real ERPC sample week (public statutory data)
audits = public_dsm_audit.rows(ROOT / "data/sources/rpc-dsm-accounts/samples/erpc-2025-11-17")
(ROOT / "apps/web/fixtures/public-audits.json").write_text(json.dumps(audits, indent=0))
(ROOT / "apps/web/fixtures/public-audits-load.sql").write_text(public_dsm_audit.to_sql(audits))
# DSM rule titles for display (the web app shows titles, not ids); rules.json stays the single source
rules = json.loads((ROOT / "shared/india-dsm-rules/rules.json").read_text())
rules = rules["rules"] if isinstance(rules, dict) else rules
(ROOT / "apps/web/lib/rule-titles.json").write_text(json.dumps({r["id"]: r["title"] for r in rules}, indent=0, ensure_ascii=False) + "\n")
print("wrote apps/web/fixtures/sample.json, sample-load.sql, public-audits.json, public-audits-load.sql and lib/rule-titles.json")
