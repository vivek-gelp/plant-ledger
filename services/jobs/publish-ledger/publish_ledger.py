"""Publishes one plant-daily run into the Supabase tables. Public entry of services/jobs/publish-ledger.

    python publish_ledger.py UPLOAD_DIR OUT_DIR --customer-id UUID [--demo] --sql FILE   # write SQL
    python publish_ledger.py UPLOAD_DIR OUT_DIR --customer-id UUID [--demo] --rest       # upsert over HTTPS

- rows(upload_dir, out_dir, customer_id, demo) -> {table: [row dict]}: the outputs of
  services/jobs/plant-daily mapped onto data/schema columns. Nothing is recomputed here.
- to_sql(rows) -> str: idempotent `insert ... on conflict do update` statements (re-running a day
  overwrites it). Used to load the sample plant through the SQL editor or the Supabase connector.
- Guards (review, before real customer data): demo=True is refused unless plant.json's source
  starts with "synthetic"; an existing customer row is never updated (is_demo cannot flip); a plant
  already owned by another customer stops the whole publish (SQL raises, REST refuses before writing),
  and no upsert ever changes a row's customer_id.
- upsert_rest(rows, url, key): the same through Supabase's REST API. The URL and service-role key
  come from environment settings (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY), never the repo.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import pandas as pd

KEYS = {"customers": ["customer_id"], "plants": ["plant_id"], "ledger_daily": ["plant_id", "date"],
        "repair_list": ["plant_id", "as_of", "scb_id"], "wash_plan": ["plant_id", "as_of", "inverter_id"],
        "curtailment_claims": ["plant_id", "start_ts"], "dsm_reconciliation": ["plant_id", "week_start"],
        "runs": ["run_id"]}
ORDER = list(KEYS)  # parents before children
LEDGER_COLS = ["expected_mwh", "actual_mwh", "revenue_inr", "loss_soiling_inr", "loss_fault_inr", "loss_outage_inr",
               "loss_curtailment_inr", "loss_unexplained_inr", "dsm_penalty_inr", "dsm_forecast_inr",
               "dsm_curtailment_inr", "dsm_plant_inr", "dsm_rule", "data_gap_blocks"]


def _clean(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if hasattr(v, "item"):
        v = v.item()
    return v


def _csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() and path.stat().st_size > 1 else pd.DataFrame()


def rows(upload_dir, out_dir, customer_id: str, demo: bool = False, customer_name: str | None = None) -> dict:
    up, out = Path(upload_dir), Path(out_dir)
    plant = json.loads((up / "plant.json").read_text())
    run = json.loads((out / "run.json").read_text())
    pid, as_of = plant["plant_id"], run["as_of"]
    if demo and not str(plant.get("source", "")).startswith("synthetic"):
        raise ValueError(f"--demo makes {pid} public to anyone; refused because plant.json source is not synthetic")
    run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"plant-ledger:{pid}:{as_of}"))  # same run, same id: re-runs overwrite
    base = {"customer_id": customer_id, "plant_id": pid}
    r = {t: [] for t in ORDER}
    r["customers"].append({"customer_id": customer_id, "name": customer_name or plant.get("name", pid), "is_demo": demo})
    r["plants"].append({**base, "globe_plant_id": plant.get("globe_plant_id"), "name": plant["name"],
                        "geom": f"SRID=4326;POINT({plant['lon']} {plant['lat']})",
                        "capacity_ac_mw": plant.get("capacity_ac_mw"), "capacity_dc_mwp": plant.get("capacity_dc_mwp"),
                        "connection": plant.get("connection"), "state_code": plant.get("state_code"),
                        "country_code": plant.get("country_code", "IND"), "technology": plant.get("technology", "solar"),
                        "contract_rate_inr_kwh": plant.get("contract_rate_inr_kwh"),
                        "dsm_regime_override": plant.get("dsm_regime_override"), "source": plant.get("source"),
                        "as_of": plant.get("as_of")})
    days = _csv(out / "ledger_daily.csv")
    for _, d in days.iterrows():
        r["ledger_daily"].append({**base, "date": str(pd.Timestamp(d["date"]).date()), "run_id": run_id,
                                  **{c: _clean(d.get(c)) for c in LEDGER_COLS}})
    for _, f in _csv(out / "repair_list.csv").iterrows():
        r["repair_list"].append({**base, "as_of": as_of, "scb_id": f["scb_id"], "loss_pct": _clean(f.get("loss_pct")),
                                 "likely_fault": _clean(f.get("likely_fault")), "since": _clean(f.get("since")),
                                 "inr_per_day": _clean(f.get("inr_per_day"))})
    for _, w in _csv(out / "wash_plan.csv").iterrows():
        r["wash_plan"].append({**base, "as_of": as_of, "inverter_id": w["inverter_id"],
                               "soiling_pct": _clean(w.get("soiling_pct")), "net_benefit_inr": _clean(w.get("net_benefit_inr")),
                               "action": _clean(w.get("action")), "wash_on": _clean(w.get("wash_on"))})
    for _, c in _csv(out / "curtailment_claims.csv").iterrows():
        r["curtailment_claims"].append({**base, "start_ts": pd.Timestamp(c["start"]).isoformat(),
                                        "end_ts": pd.Timestamp(c["end"]).isoformat(),
                                        **{k: _clean(c.get(k)) for k in ["instructed_mw", "lost_mwh", "freq_min_hz", "freq_max_hz",
                                                                        "issued_by", "reason", "lost_energy_method",
                                                                        "review_value_inr", "verdict"]}})
    for _, w in _csv(out / "dsm_reconciliation.csv").iterrows():
        r["dsm_reconciliation"].append({**base, "week_start": str(w["week_start"])[:10],
                                        **{k: _clean(w.get(k)) for k in ["ours_inr", "official_inr", "difference_inr"]},
                                        "flag": bool(w["flag"])})
    r["runs"].append({"run_id": run_id, **base, "as_of": as_of, "log": run})
    return r


def _lit(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (dict, list)):
        v = json.dumps(v, default=str)
    return "'" + str(v).replace("'", "''") + "'"


def to_sql(r: dict) -> str:
    out = ["begin;"]
    for p in r["plants"]:
        out.append(f"do $$ begin if exists (select 1 from plants where plant_id = {_lit(p['plant_id'])} "
                   f"and customer_id <> {_lit(p['customer_id'])}::uuid) then raise exception "
                   f"'plant % belongs to another customer; nothing published', {_lit(p['plant_id'])}; end if; end $$;")
    for t in ORDER:
        for row in r[t]:
            cols = list(row)
            vals = ", ".join(_lit(row[c]) for c in cols)
            head = f"insert into {t} ({', '.join(cols)}) values ({vals}) on conflict ({', '.join(KEYS[t])})"
            upd = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in KEYS[t] and c != "customer_id")
            if t == "customers" or not upd:
                out.append(f"{head} do nothing;")  # an existing customer (and its is_demo) is never changed here
            else:
                out.append(f"{head} do update set {upd} where {t}.customer_id = excluded.customer_id;")
    out.append("commit;")
    return "\n".join(out) + "\n"


def upsert_rest(r: dict, url: str | None = None, key: str | None = None, timeout: int = 60) -> dict:
    url = (url or os.environ["SUPABASE_URL"]).rstrip("/")
    key = key or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    auth = {"apikey": key, "Authorization": f"Bearer {key}"}
    for p in r["plants"]:
        q = urllib.parse.quote(p["plant_id"], safe="")
        req = urllib.request.Request(f"{url}/rest/v1/plants?plant_id=eq.{q}&select=customer_id", headers=auth)
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL from settings)
            owners = {o["customer_id"] for o in json.load(resp)}
        if owners - {p["customer_id"]}:
            raise PermissionError(f"plant {p['plant_id']} belongs to another customer; nothing published")
    counts = {}
    for t in ORDER:
        if not r[t]:
            continue
        # customers: insert only, so an existing customer's is_demo is never changed
        prefer = "resolution=ignore-duplicates" if t == "customers" else "resolution=merge-duplicates"
        req = urllib.request.Request(
            f"{url}/rest/v1/{t}?on_conflict={','.join(KEYS[t])}", data=json.dumps(r[t], default=str).encode(), method="POST",
            headers={**auth, "Content-Type": "application/json", "Prefer": f"{prefer},return=minimal"})
        with urllib.request.urlopen(req, timeout=timeout):  # noqa: S310 (URL from settings)
            counts[t] = len(r[t])
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("upload_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--customer-id", required=True)
    ap.add_argument("--customer-name")
    ap.add_argument("--demo", action="store_true")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sql")
    g.add_argument("--rest", action="store_true")
    a = ap.parse_args()
    rr = rows(a.upload_dir, a.out_dir, a.customer_id, a.demo, a.customer_name)
    if a.sql:
        Path(a.sql).write_text(to_sql(rr))
        print(json.dumps({t: len(v) for t, v in rr.items()}))
    else:
        print(json.dumps(upsert_rest(rr)))
