"""Flagged strings and SCBs ranked by rupees lost, with a repair list. Public entry of features/confirm-and-fix.

- flags(ledger, plant, lookback_days=7): SCBs below FAULT_THRESHOLD of their peers on at least
  3 of the last `lookback_days` days, ranked by rupees lost per day. The likely fault is guessed
  from the size of the drop: about 1/N of an SCB = one string open; 2/N = two strings; anything
  else = partial (hotspots, diodes, soiling patch). A technician confirms with the phone
  thermal camera; the app (next milestone) tags each capture to the SCB id.
- recovery_check(ledger, scb_id, repaired_on): output vs peers 3 days before and after a repair.
Inverter outages are listed separately because they need the OEM, not a string walk.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def flags(ledger, plant: dict, lookback_days: int = 7) -> pd.DataFrame:
    if ledger.scb_daily is None:
        return pd.DataFrame()
    tariff = plant["contract_rate_inr_kwh"] * 1000
    strings = {s["scb_id"]: s.get("strings", 24) for i in plant["inverters"] for s in i["scbs"]}
    sd = ledger.scb_daily.copy()
    last = sd["date"].max()
    recent = sd[sd["date"] > last - pd.Timedelta(days=lookback_days)]
    g = recent.groupby(["scb_id", "inverter_id"]).agg(days_flagged=("faulty", "sum"), rel_output=("rel_output", "median"),
                                                      lost_mwh=("lost_mwh", "sum")).reset_index()
    g = g[g["days_flagged"] >= 3].copy()
    first = sd[sd["faulty"]].groupby("scb_id")["date"].min()
    g["since"] = g["scb_id"].map(first).dt.date
    g["loss_pct"] = (100 * (1 - g["rel_output"])).round(1)
    g["inr_per_day"] = (g["lost_mwh"] / lookback_days * tariff).round(0)
    n = g["scb_id"].map(strings).fillna(24)
    k = (1 - g["rel_output"]) * n
    g["likely_fault"] = np.select([abs(k - 1) < 0.35, abs(k - 2) < 0.35, abs(k - 3) < 0.35],
                                  ["1 string open (fuse/connector)", "2 strings open", "3 strings open"],
                                  "partial loss: hotspot, diode or local soiling")
    g["check"] = "thermal camera walk of this SCB's strings; measure string currents"
    return g.sort_values("inr_per_day", ascending=False).reset_index(drop=True)


def outages(ledger) -> pd.DataFrame:
    b = ledger.blocks
    d = b["loss_outage_mwh"].groupby(b.index.normalize()).sum()
    d = d[d > 0.5]
    return d.rename("lost_mwh").rename_axis("date").reset_index()


def recovery_check(ledger, scb_id: str, repaired_on, window_days: int = 3) -> dict:
    sd = ledger.scb_daily[ledger.scb_daily["scb_id"] == scb_id].set_index("date")["rel_output"]
    t = pd.Timestamp(repaired_on).tz_localize(sd.index.tz) if sd.index.tz else pd.Timestamp(repaired_on)
    before = sd[(sd.index < t) & (sd.index >= t - pd.Timedelta(days=window_days))].mean()
    after = sd[(sd.index > t) & (sd.index <= t + pd.Timedelta(days=window_days))].mean()
    return {"scb_id": scb_id, "before": round(float(before), 3), "after": round(float(after), 3),
            "recovered": bool(after >= 0.98 and after - before > 0.02)}
