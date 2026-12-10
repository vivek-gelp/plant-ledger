"""Daily job: upload folder in, ledger outputs and the morning report out. Public entry of services/jobs/plant-daily.

    python plant_daily.py UPLOAD_DIR OUT_DIR [--as-of 2026-05-26]

--as-of runs the job as it would have run on that morning (data up to the day before), which
is also how a back-fill or back-test is done. Safe to re-run: outputs are overwritten, and
run.json records inputs, row counts, rule versions and timings.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
for rel in ["data/sources/plant-uploads", "features/plant-ledger", "features/revenue-audit",
            "features/cleaning-planner", "features/confirm-and-fix", "apps/plant-ledger-report"]:
    sys.path.insert(0, str(ROOT / rel))
import cleaning_planner  # noqa: E402
import confirm_fix  # noqa: E402
import plant_ledger  # noqa: E402
import plant_ledger_report  # noqa: E402
import plant_uploads  # noqa: E402
import revenue_audit  # noqa: E402

FEATURES = {"revenue_audit": True, "cleaning_planner": True, "confirm_and_fix": True}  # on/off switches


def _cut(data, as_of: pd.Timestamp):
    """Keep only what was known on the morning of as_of."""
    end = as_of.tz_localize(plant_uploads.TZ)
    ts = lambda df: None if df is None else df[df.index < end]  # noqa: E731
    rain_fc = data.rain_forecast
    if data.rain_daily is not None:  # back-test: next 7 days of actual rain stand in for the forecast
        r = data.rain_daily.assign(date=pd.to_datetime(data.rain_daily["date"]))
        rain_fc = r[(r["date"] >= as_of) & (r["date"] < as_of + pd.Timedelta(days=7))]
    dsm = data.dsm_account
    if dsm is not None:
        dsm = dsm[dsm["week_start"] + pd.Timedelta(days=7) <= as_of]
    return replace(data, weather=ts(data.weather), meter=ts(data.meter), schedule=ts(data.schedule),
                   scb_kw=ts(data.scb_kw), inverter_kw=ts(data.inverter_kw), frequency=ts(data.frequency),
                   cleaning_log=data.cleaning_log[data.cleaning_log["date"] < as_of],
                   curtailment_log=data.curtailment_log[data.curtailment_log["start"] < end],
                   rain_forecast=rain_fc, dsm_account=dsm)


def run(upload_dir: str | Path, out_dir: str | Path, as_of: str | None = None, days_shown: int = 60) -> dict:
    t0 = time.time()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = plant_uploads.load(upload_dir)
    as_of_ts = pd.Timestamp(as_of) if as_of else (data.meter.index.max().tz_localize(None).normalize() + pd.Timedelta(days=1))
    data = _cut(data, as_of_ts)
    ledger = plant_ledger.build(data)

    recon = revenue_audit.reconcile_dsm(ledger, data.dsm_account) if FEATURES["revenue_audit"] else None
    claims = revenue_audit.curtailment_claims(data, ledger) if FEATURES["revenue_audit"] else pd.DataFrame()
    washes = cleaning_planner.verify_washes(ledger, data.cleaning_log) if FEATURES["cleaning_planner"] else pd.DataFrame()
    plan = cleaning_planner.wash_plan(ledger, data.plant, data.rain_forecast) if FEATURES["cleaning_planner"] else pd.DataFrame()
    flags = confirm_fix.flags(ledger, data.plant) if FEATURES["confirm_and_fix"] else pd.DataFrame()

    ledger.days.to_csv(out / "ledger_daily.csv")
    if recon is not None:
        recon.to_csv(out / "dsm_reconciliation.csv")
    claims.to_csv(out / "curtailment_claims.csv", index=False)
    if FEATURES["revenue_audit"] and len(claims):
        revenue_audit.claim_pack(data, ledger, claims, out / "claim-pack")
    washes.to_csv(out / "wash_verification.csv", index=False)
    plan.to_csv(out / "wash_plan.csv", index=False)
    flags.to_csv(out / "repair_list.csv", index=False)

    summary = revenue_audit.summary(recon, claims)
    rain_src = "next 7 days of recorded rain (back-test)" if data.rain_daily is not None else "rain forecast upload"
    ctx = {"plant": data.plant, "days": ledger.days.tail(days_shown), "as_of": as_of_ts.date(),
           "audit_summary": summary, "flags": flags, "plan": plan, "washes": washes, "claims": claims, "recon": recon,
           "warnings": data.warnings, "rule_status": ledger.rule_status, "source_note": data.source_note,
           "plan_note": f"Cost per wash {plant_ledger_report.inr(data.plant.get('cost_per_wash_inr', 0))}, "
                        f"at most {data.plant.get('max_washes_per_day', 3)} blocks a day. Rain from {rain_src}; "
                        f"rain over 5 mm counts as a free wash."}
    (out / "morning_ledger.html").write_text(plant_ledger_report.render(ctx))
    totals = ledger.days[[c for c in ledger.days.columns if c.endswith("_inr")]].sum().round(0).to_dict()
    run_log = {"as_of": str(as_of_ts.date()), "upload_dir": str(upload_dir), "rows": {"blocks": len(ledger.blocks), "days": len(ledger.days)},
               "rule_status": ledger.rule_status, "features": FEATURES, "audit": summary, "totals_inr": totals,
               "flags": len(flags), "washes_not_verified": int((washes.get("verified") == False).sum()) if len(washes) else 0,  # noqa: E712
               "seconds": round(time.time() - t0, 2)}
    (out / "run.json").write_text(json.dumps(run_log, indent=1, default=str))
    return run_log


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("upload_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--as-of")
    a = ap.parse_args()
    print(json.dumps(run(a.upload_dir, a.out_dir, a.as_of), indent=1, default=str))
