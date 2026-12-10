"""Versioned India DSM rules and per-block deviation charges. Public entry of shared/india-dsm-rules.

The rule that applies to a block is picked by date and plant regime, never hard-coded,
so a court stay or amendment is a new row in rules.json, not a code change.

Money convention (per 15-min block, WS seller paid on schedule):
- over-injection: excess energy is paid at over_receivable_pct of contract rate,
  so the loss vs a perfect schedule is (100 - pct)% of contract rate x excess.
- under-injection: shortfall is charged at under_payable_pct, so the loss beyond
  simply not selling that energy is (pct - 100)% of contract rate x shortfall.
`penalty_inr` is that loss; `settlement_inr` is the signed cash flow of the DSM account.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

_RULES_PATH = Path(__file__).with_name("rules.json")


@dataclass(frozen=True)
class Rule:
    id: str
    valid_from: pd.Timestamp
    valid_to: pd.Timestamp
    x_weight_avc: float
    edges: np.ndarray        # upper edge of each band in %, inf for the last
    over_pct: np.ndarray
    under_pct: np.ndarray
    status: str
    source_urls: tuple


def load_rules(path: Path = _RULES_PATH, technology: str = "solar") -> list[Rule]:
    raw = json.loads(Path(path).read_text())["rules"]
    by_id = {r["id"]: r for r in raw}
    out = []
    for r in raw:
        if technology not in r.get("applies_to", [technology]):
            continue
        bands = r.get("bands") or by_id[r["bands_from"]]["bands"]
        out.append(Rule(
            id=r["id"],
            valid_from=pd.Timestamp(r["valid_from"]),
            valid_to=pd.Timestamp(r["valid_to"]),
            x_weight_avc=float(r["x_weight_avc"]),
            edges=np.array([b["upto_pct"] if b["upto_pct"] is not None else np.inf for b in bands], float),
            over_pct=np.array([b["over_receivable_pct"] for b in bands], float),
            under_pct=np.array([b["under_payable_pct"] for b in bands], float),
            status=r["status"],
            source_urls=tuple(r.get("source_urls", [])),
        ))
    return out


def rule_for(day: pd.Timestamp, rules: list[Rule], regime_override: str | None = None) -> Rule:
    if regime_override:
        return next(r for r in rules if r.id == regime_override)
    day = pd.Timestamp(day)
    day = (day.tz_localize(None) if day.tz else day).normalize()
    for r in rules:
        if r.valid_from <= day <= r.valid_to:
            return r
    raise LookupError(f"no DSM rule covers {day.date()}")


def _band_loss(dev_pct_abs: np.ndarray, dev_mwh_abs: np.ndarray, rate_pct: np.ndarray,
               edges: np.ndarray, over: bool) -> np.ndarray:
    """Energy in each band times that band's loss rate, summed. Bands are slices of the deviation."""
    lower = np.concatenate([[0.0], edges[:-1]])
    loss_frac = (100 - rate_pct) / 100 if over else (rate_pct - 100) / 100
    with np.errstate(divide="ignore", invalid="ignore"):
        mwh_per_pct = np.where(dev_pct_abs > 0, dev_mwh_abs / dev_pct_abs, 0.0)
    total = np.zeros_like(dev_mwh_abs)
    for lo, hi, lf in zip(lower, edges, loss_frac):
        in_band = np.clip(dev_pct_abs - lo, 0, (hi - lo) if np.isfinite(hi) else np.inf)
        total += in_band * mwh_per_pct * lf
    return total


def _band_settlement(dev_pct_abs, dev_mwh_abs, rate_pct, edges):
    lower = np.concatenate([[0.0], edges[:-1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        mwh_per_pct = np.where(dev_pct_abs > 0, dev_mwh_abs / dev_pct_abs, 0.0)
    total = np.zeros_like(dev_mwh_abs)
    for lo, hi, r in zip(lower, edges, rate_pct / 100):
        in_band = np.clip(dev_pct_abs - lo, 0, (hi - lo) if np.isfinite(hi) else np.inf)
        total += in_band * mwh_per_pct * r
    return total


def block_charges(blocks: pd.DataFrame, contract_rate_inr_kwh: float, rules: list[Rule] | None = None,
                  regime_override: str | None = None) -> pd.DataFrame:
    """Deviation and money per 15-min block.

    blocks: index = block start (tz-aware), columns actual_mwh, schedule_mwh, avc_mw.
    Returns a frame with deviation_pct, rule_id, penalty_inr, settlement_inr.
    """
    rules = rules or load_rules()
    rate_mwh = contract_rate_inr_kwh * 1000
    out = pd.DataFrame(index=blocks.index)
    a = blocks["actual_mwh"].to_numpy(float)
    s = blocks["schedule_mwh"].to_numpy(float)
    avc_mwh = blocks["avc_mw"].to_numpy(float) * 0.25
    days = blocks.index.tz_convert("Asia/Kolkata").normalize().tz_localize(None) if blocks.index.tz else blocks.index.normalize()
    rule_ids = np.empty(len(blocks), dtype=object)
    dev_pct = np.zeros(len(blocks))
    penalty = np.zeros(len(blocks))
    settle = np.zeros(len(blocks))
    for day in pd.unique(days):
        m = np.asarray(days == day)
        r = rule_for(pd.Timestamp(day), rules, regime_override)
        denom = r.x_weight_avc * avc_mwh[m] + (1 - r.x_weight_avc) * s[m]
        dev = a[m] - s[m]
        with np.errstate(divide="ignore", invalid="ignore"):
            pct = np.where(denom > 0, 100 * dev / denom, 0.0)
        over = dev > 0
        abs_pct, abs_mwh = np.abs(pct), np.abs(dev)
        p_over = _band_loss(abs_pct, abs_mwh, r.over_pct, r.edges, over=True)
        p_under = _band_loss(abs_pct, abs_mwh, r.under_pct, r.edges, over=False)
        penalty[m] = np.where(over, p_over, p_under) * rate_mwh
        st_over = _band_settlement(abs_pct, abs_mwh, r.over_pct, r.edges)
        st_under = _band_settlement(abs_pct, abs_mwh, r.under_pct, r.edges)
        settle[m] = np.where(over, st_over, -st_under) * rate_mwh
        dev_pct[m] = pct
        rule_ids[m] = r.id
    out["deviation_pct"] = dev_pct
    out["rule_id"] = rule_ids
    out["penalty_inr"] = penalty
    out["settlement_inr"] = settle
    return out
