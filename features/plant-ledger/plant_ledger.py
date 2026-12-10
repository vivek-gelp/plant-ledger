"""Daily plant ledger: rupees lost per day, split by cause. Public entry of features/plant-ledger.

`build(data)` returns a Ledger with
- blocks:  per 15-min block, plant level (expected, actual, losses by cause, DSM penalty by cause)
- days:    the same summed per day, in MWh and rupees
- scb_daily: per SCB per day relative output vs its inverter's peers (used by confirm-and-fix)
- inv_daily: per inverter per day performance index and soiling estimate (used by cleaning-planner)

Method, in one paragraph: expected power comes from on-site POA irradiance and temperature
(shared/pv-model). Each SCB is compared with the median of its inverter's SCBs, so weather and
soiling cancel and what is left is a fault. Each inverter's performance index (after adding
back fault losses) is compared with its own best level in the last 30 days, so the drop is
soiling. Curtailment loss is only counted inside logged instruction windows. A reading missing
while the sun is up is a data gap, not an outage: it is counted in data_gap_blocks and left out
of every cause, and the plant's total loss for that block comes from the meter. What is not
explained by these stays visible as 'unexplained'. DSM penalty is split by re-running the
charge with the losses added back, in a fixed order: forecast error, then curtailment, then
plant losses.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

_ROOT = Path(__file__).resolve().parents[2]
for p in ("shared/pv-model", "shared/india-dsm-rules"):
    sys.path.insert(0, str(_ROOT / p))
import dsm_rules  # noqa: E402
import pv_model  # noqa: E402

GOOD_POA = 300.0        # W/m2: blocks used to judge health
FAULT_THRESHOLD = 0.97  # SCB daily output below 97% of its peers counts as a fault
OUTAGE_FRACTION = 0.05  # inverter below 5% of expected while sun is up = outage
PI_REF_DAYS = 30
GAP_MIN_FRACTION = 0.02  # a missing reading counts as a data gap once expected output is above 2% of rating


@dataclass
class Ledger:
    blocks: pd.DataFrame
    days: pd.DataFrame
    scb_daily: pd.DataFrame | None
    inv_daily: pd.DataFrame
    meter_factor: float
    rule_status: dict


def _curtailed_mask(index: pd.DatetimeIndex, log: pd.DataFrame) -> np.ndarray:
    m = np.zeros(len(index), bool)
    for _, r in log.iterrows():
        m |= (index >= r["start"]) & (index < r["end"])
    return m


def build(data) -> Ledger:
    plant = data.plant
    tariff_mwh = plant["contract_rate_inr_kwh"] * 1000
    idx = data.meter.index
    w = data.weather.reindex(idx)
    poa = w["poa_wm2"].fillna(0).to_numpy()
    temp = w["temp_air_c"].ffill().fillna(25).to_numpy()
    day = idx.normalize()

    inv_meta = {i["inverter_id"]: i for i in plant["inverters"]}
    inv_ids = list(inv_meta)
    inv_raw = data.inverter_kw.reindex(idx)[inv_ids]
    dc = np.array([inv_meta[i]["dc_kwp"] for i in inv_ids])
    ac = np.array([inv_meta[i]["ac_kw"] for i in inv_ids])
    exp_inv = pv_model.expected_ac_kw(poa[:, None], temp[:, None], dc[None, :], ac[None, :])
    # A missing reading while the sun is up is a data gap, never zero output: it is
    # reported and left out of every cause. Night and twilight rows are often absent and mean ~zero.
    missing = inv_raw.isna().to_numpy() & (exp_inv > GAP_MIN_FRACTION * ac)
    gap_blk = missing.any(axis=1)
    inv_kw = inv_raw.fillna(0).to_numpy()
    curtailed = _curtailed_mask(idx, data.curtailment_log)
    good = (poa > GOOD_POA) & ~curtailed

    actual_inv_mwh = inv_kw.sum(axis=1) * 0.25 / 1000
    meter = data.meter["actual_mwh"].to_numpy()
    full = (actual_inv_mwh > 0) & ~gap_blk
    meter_factor = float(meter[full].sum() / actual_inv_mwh[full].sum())

    outage = (exp_inv > 0.2 * ac) & (inv_kw < OUTAGE_FRACTION * exp_inv) & ~missing

    # ---- SCB faults (relative to peers on the same inverter)
    fault_kw = np.zeros_like(inv_kw)
    scb_daily = None
    if data.scb_kw is not None:
        scb_raw = data.scb_kw.reindex(idx)
        scb = scb_raw.fillna(0)
        rows = []
        for k, inv in enumerate(inv_ids):
            ids = [s["scb_id"] for s in inv_meta[inv]["scbs"]]
            sdc = np.array([s["dc_kwp"] for s in inv_meta[inv]["scbs"]])
            p = scb[ids].to_numpy() / sdc[None, :]          # kW per kWp
            s_miss = scb_raw[ids].isna().to_numpy() & (exp_inv[:, [k]] > GAP_MIN_FRACTION * ac[k])
            p_known = np.where(s_miss, np.nan, p)
            with np.errstate(all="ignore"):
                peer = np.nan_to_num(np.nanmedian(np.where(s_miss.all(axis=1, keepdims=True), 0, p_known), axis=1, keepdims=True))
            ok = (good & ~outage[:, k] & ~missing[:, k])[:, None] & ~s_miss
            num = pd.DataFrame(p * ok, index=idx).groupby(day).sum()
            den = pd.DataFrame(peer * ok, index=idx).groupby(day).sum()
            rel = (num / den.replace(0, np.nan)).to_numpy()
            rel_df = pd.DataFrame(rel, index=num.index, columns=ids)
            faulty_day = rel_df < FAULT_THRESHOLD
            faulty_blk = (faulty_day.reindex(day).to_numpy() & ~curtailed[:, None] & ~outage[:, [k]]
                          & ~missing[:, [k]] & ~s_miss)
            gap_kw_dc = np.clip(peer - p, 0, None) * sdc[None, :] * faulty_blk
            fault_kw[:, k] = gap_kw_dc.sum(axis=1) * (1 - pv_model.SYSTEM_LOSSES)
            lost = pd.DataFrame(gap_kw_dc * (1 - pv_model.SYSTEM_LOSSES) * 0.25 / 1000, index=idx, columns=ids).groupby(day).sum()
            for sid in ids:
                rows.append(pd.DataFrame({"scb_id": sid, "inverter_id": inv, "rel_output": rel_df[sid],
                                          "faulty": faulty_day[sid], "lost_mwh": lost[sid]}))
        scb_daily = pd.concat(rows).rename_axis("date").reset_index()

    # ---- inverter performance index and soiling
    healthy_kw = inv_kw + fault_kw
    ok = good[:, None] & ~outage & ~missing
    num = pd.DataFrame(healthy_kw * ok, index=idx, columns=inv_ids).groupby(day).sum()
    den = pd.DataFrame(exp_inv * ok, index=idx, columns=inv_ids).groupby(day).sum()
    pi = num / den.replace(0, np.nan)
    good_blocks = pd.Series(good, index=idx).groupby(day).sum()
    pi = pi.where(good_blocks >= 8)  # too few sunny blocks: no reading
    pi_ref = pi.rolling(PI_REF_DAYS, min_periods=1).quantile(0.95).ffill()
    soil = (1 - pi / pi_ref).clip(0, 0.5).ffill().fillna(0)
    pi_ref_b = pi_ref.reindex(day).to_numpy()
    soil_b = soil.reindex(day).to_numpy()

    potential_kw = exp_inv * np.nan_to_num(pi_ref_b, nan=np.nanmedian(pi_ref.to_numpy()))
    outage_kw = np.where(outage, potential_kw * (1 - soil_b), 0)
    soiling_kw = np.where(~outage & ~missing & ~curtailed[:, None], potential_kw * soil_b, 0)
    curtail_kw = np.where(curtailed[:, None] & ~outage & ~missing,
                          np.clip(potential_kw * (1 - soil_b) - fault_kw - inv_kw, 0, None), 0)
    total_kw = np.clip(potential_kw - inv_kw, 0, None)

    to_mwh = 0.25 / 1000 * meter_factor
    b = pd.DataFrame(index=idx)
    b["poa_wm2"] = poa
    b["expected_mwh"] = potential_kw.sum(axis=1) * to_mwh
    b["actual_mwh"] = meter
    b["schedule_mwh"] = data.schedule["schedule_mwh"].reindex(idx).fillna(0).to_numpy()
    b["avc_mw"] = data.schedule["avc_mw"].reindex(idx).ffill().fillna(plant["capacity_ac_mw"]).to_numpy()
    b["curtailed"] = curtailed
    b["loss_fault_mwh"] = fault_kw.sum(axis=1) * to_mwh
    b["loss_soiling_mwh"] = soiling_kw.sum(axis=1) * to_mwh
    b["loss_outage_mwh"] = outage_kw.sum(axis=1) * to_mwh
    b["loss_curtailment_mwh"] = curtail_kw.sum(axis=1) * to_mwh
    b["loss_total_mwh"] = total_kw.sum(axis=1) * to_mwh
    # in a gap block the inverter split is unknown: take the plant total from the meter,
    # and whatever the known inverters do not explain stays 'unexplained'
    b.loc[gap_blk, "loss_total_mwh"] = np.clip(b["expected_mwh"] - b["actual_mwh"], 0, None)[gap_blk]
    b["data_gap_blocks"] = gap_blk.astype(int)
    b["data_gap_inverter_blocks"] = missing.sum(axis=1)
    b["loss_unexplained_mwh"] = b["loss_total_mwh"] - b[["loss_fault_mwh", "loss_soiling_mwh", "loss_outage_mwh", "loss_curtailment_mwh"]].sum(axis=1)

    # ---- DSM penalty split by cause (sequential counterfactuals)
    rules = dsm_rules.load_rules()
    override = plant.get("dsm_regime_override")
    rate = plant["contract_rate_inr_kwh"]
    plant_losses = b[["loss_fault_mwh", "loss_soiling_mwh", "loss_outage_mwh"]].sum(axis=1)

    def pen(actual):
        f = b[["schedule_mwh", "avc_mw"]].assign(actual_mwh=actual)
        return dsm_rules.block_charges(f, rate, rules, override)

    actual_ch = pen(b["actual_mwh"])
    p_actual = actual_ch["penalty_inr"]
    p_no_plant = pen(b["actual_mwh"] + plant_losses)["penalty_inr"]
    p_forecast_only = pen(b["actual_mwh"] + plant_losses + b["loss_curtailment_mwh"])["penalty_inr"]
    b["deviation_pct"] = actual_ch["deviation_pct"]
    b["dsm_rule"] = actual_ch["rule_id"]
    b["dsm_settlement_inr"] = actual_ch["settlement_inr"]
    b["dsm_penalty_inr"] = p_actual
    b["dsm_forecast_inr"] = p_forecast_only
    b["dsm_curtailment_inr"] = p_no_plant - p_forecast_only
    b["dsm_plant_inr"] = p_actual - p_no_plant

    d = b.drop(columns=["dsm_rule", "curtailed", "poa_wm2", "avc_mw", "deviation_pct"]).groupby(day).sum()
    for c in [c for c in d.columns if c.startswith("loss_")]:
        d[c.replace("_mwh", "_inr")] = d[c] * tariff_mwh
    d["dsm_rule"] = b["dsm_rule"].groupby(day).first()
    d["revenue_inr"] = d["actual_mwh"] * tariff_mwh
    d["total_lost_inr"] = d["loss_total_inr"] + d["dsm_penalty_inr"]
    d.index.name = "date"

    inv_daily = pd.concat({"pi": pi, "pi_ref": pi_ref, "soiling_frac": soil,
                           "expected_mwh": pd.DataFrame(potential_kw * to_mwh, index=idx, columns=inv_ids).groupby(day).sum()},
                          axis=1)
    statuses = {r.id: r.status for r in rules}
    return Ledger(b, d, scb_daily, inv_daily, meter_factor, statuses)
