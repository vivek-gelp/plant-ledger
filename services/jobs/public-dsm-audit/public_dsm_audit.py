"""Audits an RE generator's DSM charges in a published weekly account. Public entry of services/jobs/public-dsm-audit.

    python public_dsm_audit.py SAMPLE_DIR --sql FILE     # write SQL for data/schema/004 tables
    python public_dsm_audit.py SAMPLE_DIR --rest         # upsert over HTTPS (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

- rows(sample_dir) -> {"public_dsm_audits": [...], "public_dsm_audit_days": [...]}: for every RE
  generator in the account that has a block-wise sheet, the account's numbers beside our
  recomputation from shared/india-dsm-rules, per week and per day. The raw files are checked
  against source.json and the PDF's own totals first (data/sources/rpc-dsm-accounts); any mismatch
  stops the run.
- Contract rate is the sheet's own RE contract rate (median); AVC is inferred from deviation
  MWh / deviation % in blocks above 0.5% (rounded to 1 kW).
- Public statutory data only. Nothing here changes a rule's status: a match is evidence for a
  person to mark a rule account-matched.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
for rel in ["data/sources/rpc-dsm-accounts", "shared/india-dsm-rules"]:
    if str(ROOT / rel) not in sys.path:
        sys.path.insert(0, str(ROOT / rel))
import rpc_dsm_accounts as rpc  # noqa: E402

import dsm_rules  # noqa: E402

KEYS = {"public_dsm_audits": ["audit_id"], "public_dsm_audit_days": ["audit_id", "date"]}


def _slug(s: str) -> str:
    return "-".join("".join(c.lower() if c.isalnum() else " " for c in s).split())


def _num(v):
    v = float(v)
    return None if math.isnan(v) else round(v, 3)


def infer_avc_mw(blocks: pd.DataFrame, entity: str) -> float:
    """AVC in MW from deviation MWh / deviation % over blocks above 0.5%; stops if there are none."""
    sel = blocks["deviation_pct"] > 0.5
    if not sel.any():
        raise ValueError(f"{entity}: cannot infer AVC, no block has deviation above 0.5% this week")
    return round(float(np.median((blocks["deviation_mwh"].abs() / (blocks["deviation_pct"] / 100))[sel])) / 0.25, 3)


def rows(sample_dir) -> dict:
    folder = Path(sample_dir)
    rpc.verify_raw(folder)
    acct = rpc.parse_weekly_pdf(folder / "account.pdf")  # raises AccountTotalsError on any totals mismatch
    src = json.loads((folder / "source.json").read_text())
    out = {t: [] for t in KEYS}
    for entity in acct.solar()["entity"].unique():
        if not (folder / "blockwise.xlsx").exists():
            continue
        blocks = rpc.load_blockwise_xlsx(folder / "blockwise.xlsx", entity)
        rpc.check_blockwise_against_account(blocks, acct, entity)
        rate = float(np.median(blocks["contract_rate_inr_mwh"])) / 1000
        avc = infer_avc_mw(blocks, entity)
        cmp = rpc.compare_with_rules(acct, entity, rate, avc, blocks)
        res = dsm_rules.block_charges(pd.DataFrame({"actual_mwh": blocks["actual_mwh"], "schedule_mwh": blocks["schedule_mwh"],
                                                    "avc_mw": avc}, index=blocks.index), rate)
        day = blocks.index.tz_localize(None).normalize()
        audit_id = f"{acct.rpc.lower()}-{acct.period_start.date()}-{_slug(entity)}"
        pdf = src.get("files", {}).get("account.pdf", {})
        out["public_dsm_audits"].append({
            "audit_id": audit_id, "rpc": acct.rpc, "entity": entity,
            "period_start": str(acct.period_start.date()), "period_end": str(acct.period_end.date()),
            "contract_rate_inr_kwh": round(rate, 4), "avc_mw": avc, "rule_ids": cmp["rule_ids"],
            **{k: _num(cmp[k]) for k in ["account_payable_inr", "account_receivable_inr", "account_net_inr",
                                          "engine_payable_inr", "engine_receivable_inr", "engine_net_inr",
                                          "max_block_gap_inr"]},
            "blocks": cmp["blocks"], "blocks_over_rs1": cmp["blocks_over_rs1"],
            "over_injection_blocks_above_50_05_hz": cmp["over_injection_blocks_above_50_05_hz"],
            "source_title": src.get("title"), "publisher": src.get("publisher"), "listing_url": src.get("listing_url"),
            "fetched_at": pdf.get("fetched_at"), "revision_note": src.get("revision")})
        acct_net = (blocks["dsm_receivable_inr"] - blocks["dsm_payable_inr"]).groupby(day).sum()
        eng_net = res["settlement_inr"].groupby(day).sum()
        dev = blocks["deviation_mwh"].groupby(day).sum()
        beyond = (blocks["deviation_pct"] > _first_edge(res)).groupby(day).sum()
        for d in acct_net.index:
            out["public_dsm_audit_days"].append({
                "audit_id": audit_id, "date": str(d.date()), "account_net_inr": _num(acct_net[d]),
                "engine_net_inr": _num(eng_net[d]), "gap_inr": _num(eng_net[d] - acct_net[d]),
                "deviation_mwh": _num(dev[d]), "blocks_beyond_first_band": int(beyond[d])})
    if not out["public_dsm_audits"]:
        raise LookupError(f"{folder}: no RE generator with a block-wise sheet")
    return out


def _first_edge(res: pd.DataFrame) -> float:
    """Upper edge (in %) of the first band of the rule used, read from shared/india-dsm-rules."""
    rid = res["rule_id"].iloc[0]
    return float(next(r for r in dsm_rules.load_rules() if r.id == rid).edges[0])


def _lit(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, list):
        return "array[" + ", ".join(_lit(x) for x in v) + "]::text[]"
    return "'" + str(v).replace("'", "''") + "'"


def to_sql(r: dict) -> str:
    out = ["begin;"]
    for t, keys in KEYS.items():
        for row in r[t]:
            cols = list(row)
            upd = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in keys)
            out.append(f"insert into {t} ({', '.join(cols)}) values ({', '.join(_lit(row[c]) for c in cols)}) "
                       f"on conflict ({', '.join(keys)}) do update set {upd};")
    out.append("commit;")
    return "\n".join(out) + "\n"


def upsert_rest(r: dict, url: str | None = None, key: str | None = None, timeout: int = 60) -> dict:
    url = (url or os.environ["SUPABASE_URL"]).rstrip("/")
    key = key or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    counts = {}
    for t, keys in KEYS.items():
        req = urllib.request.Request(
            f"{url}/rest/v1/{t}?on_conflict={','.join(keys)}", data=json.dumps(r[t]).encode(), method="POST",
            headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                     "Prefer": "resolution=merge-duplicates,return=minimal"})
        with urllib.request.urlopen(req, timeout=timeout):  # noqa: S310 (URL from settings)
            counts[t] = len(r[t])
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sample_dir")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sql")
    g.add_argument("--rest", action="store_true")
    a = ap.parse_args()
    rr = rows(a.sample_dir)
    if a.sql:
        Path(a.sql).write_text(to_sql(rr))
        print(json.dumps({t: len(v) for t, v in rr.items()}))
    else:
        print(json.dumps(upsert_rest(rr)))
