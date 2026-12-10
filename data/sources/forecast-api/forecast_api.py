"""Pulls a plant forecast from the forecasting product's API. Public entry of data/sources/forecast-api.

Contract: docs/contracts/forecast.md (plant-forecast/v1). No code from the forecasting product is
installed; this folder only speaks HTTP and checks the answer.

- fetch(plant, start, end, url=None, token=None) -> DataFrame   calls the API (env FORECAST_API_URL,
  FORECAST_API_TOKEN) and returns parse()'s result.
- parse(payload, capacity_ac_kw) -> DataFrame   validates one response and returns one row per
  15-min block (index: block start, Asia/Kolkata; columns p10_mw, p50_mw, p90_mw, block) with
  attrs issue_time, model_version, source. Raises ForecastContractError listing every problem.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

import pandas as pd

CONTRACT = "plant-forecast/v1"
TZ = "Asia/Kolkata"


class ForecastContractError(ValueError):
    pass


def parse(payload: dict, capacity_ac_kw: float) -> pd.DataFrame:
    errors = []
    if payload.get("contract") != CONTRACT:
        errors.append(f"contract is {payload.get('contract')!r}, expected {CONTRACT!r}")
    rows = payload.get("blocks") or []
    if not rows:
        raise ForecastContractError("forecast has no blocks")
    df = pd.DataFrame(rows)
    missing = {"start", "block", "p10_mw", "p50_mw", "p90_mw"} - set(df.columns)
    if missing:
        raise ForecastContractError(f"blocks missing fields {sorted(missing)}")
    offsets = [pd.Timestamp(v).utcoffset() for v in df["start"]]
    if any(o != pd.Timedelta(hours=5, minutes=30) for o in offsets):
        errors.append("block starts must carry the +05:30 offset")
    ts = pd.to_datetime(df["start"], utc=True).dt.tz_convert(TZ)
    if ((ts.dt.minute % 15 != 0) | (ts.dt.second != 0)).any():
        errors.append("block starts must be on 15-minute boundaries")
    if ts.duplicated().any():
        errors.append(f"{int(ts.duplicated().sum())} repeated blocks")
    expect_block = ts.dt.hour * 4 + ts.dt.minute // 15 + 1
    if (df["block"] != expect_block).any():
        errors.append("block numbers do not match block start times (1 = 00:00 to 00:15)")
    for day, n in ts.groupby(ts.dt.date).size().items():
        if n != 96:
            errors.append(f"{day}: {n} blocks, expected 96")
    cap = capacity_ac_kw / 1000 * 1.05
    p10, p50, p90 = (df[c].astype(float) for c in ("p10_mw", "p50_mw", "p90_mw"))
    if not ((p10 >= 0) & (p10 <= p50) & (p50 <= p90) & (p90 <= cap)).all():
        errors.append(f"need 0 <= p10 <= p50 <= p90 <= {cap:.1f} MW in every block")
    issue = pd.Timestamp(payload.get("issue_time")) if payload.get("issue_time") else None
    if issue is None:
        errors.append("issue_time missing")
    elif issue >= ts.min():
        errors.append("issue_time is not before the first block: not a forecast")
    if errors:
        raise ForecastContractError("forecast failed the contract:\n- " + "\n- ".join(errors))
    out = df[["block", "p10_mw", "p50_mw", "p90_mw"]].set_axis(ts).rename_axis("ts")
    out.attrs.update(issue_time=str(issue), model_version=payload.get("model_version"), source=payload.get("source"))
    return out


def fetch(plant: dict, start, end, url: str | None = None, token: str | None = None, timeout: int = 30) -> pd.DataFrame:
    url = url or os.environ["FORECAST_API_URL"]
    token = token or os.environ.get("FORECAST_API_TOKEN", "")
    inv = plant["inverters"]
    q = {"lat": plant["lat"], "lon": plant["lon"], "capacity_ac_kw": sum(i["ac_kw"] for i in inv),
         "capacity_dc_kwp": sum(i["dc_kwp"] for i in inv), "tilt": plant.get("tilt_deg", abs(plant["lat"])),
         "azimuth": plant.get("azimuth_deg", 180), "tracking": plant.get("tracking", "fixed"),
         "start": str(pd.Timestamp(start).date()), "end": str(pd.Timestamp(end).date())}
    req = urllib.request.Request(f"{url.rstrip('/')}/v1/plant-forecast?{urllib.parse.urlencode(q)}",
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL from settings)
        payload = json.load(r)
    return parse(payload, q["capacity_ac_kw"])
