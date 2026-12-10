"""Synthetic 50 MW solar plant in western Rajasthan. Public entry of data/sources/sample-plant.

Writes files in the plant-upload format (docs/contracts/plant-data.md) with known,
injected problems, so every feature can be tested against the truth:
soiling per inverter, washes (two logged but not done), six faulty SCBs, one inverter
trip, six curtailment instructions (four with normal grid frequency, one of them stating a
transmission constraint), QCA schedule
error, and one week where the official DSM account is wrong.

Run: python sample_plant.py OUT_DIR [--start 2026-03-15 --end 2026-06-30 --seed 7]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared" / "pv-model"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared" / "india-dsm-rules"))
import dsm_rules  # noqa: E402
import pv_model  # noqa: E402

TZ = "Asia/Kolkata"
N_INV, N_SCB = 20, 12
INV_AC_KW, INV_DC_KWP = 2500.0, 3125.0
SCB_DC_KWP = INV_DC_KWP / N_SCB
LAT, LON = 27.53, 71.92
TARIFF = 2.6  # Rs/kWh, SECI ISTS solar range


def generate(out: Path, start="2026-03-15", end="2026-06-30", seed=7) -> dict:
    rng = np.random.default_rng(seed)
    out.mkdir(parents=True, exist_ok=True)
    idx = pd.date_range(f"{start} 00:00", f"{end} 23:45", freq="15min", tz=TZ)
    days = pd.date_range(start, end, freq="D")
    nd = len(days)

    # ---- weather: clear sky x cloud factor, temperature, rain
    mid = idx + pd.Timedelta(minutes=7.5)
    cs = pv_model.clearsky_poa(LAT, LON, mid.tz_convert("UTC")).to_numpy()
    monsoon = days >= pd.Timestamp(end) - pd.Timedelta(days=12)
    day_cloud = np.where(monsoon, rng.uniform(0.35, 0.9, nd), np.where(rng.random(nd) < 0.15, rng.uniform(0.6, 0.9, nd), rng.uniform(0.95, 1.0, nd)))
    rain = np.where(monsoon & (rng.random(nd) < 0.5), rng.gamma(2, 6, nd), 0.0)
    rain[(~monsoon) & (rng.random(nd) < 0.04)] = rng.uniform(1, 9)
    dust_storm = np.zeros(nd, bool)
    dust_storm[[d for d in rng.choice(np.arange(nd // 2, nd - 14), 3, replace=False)]] = True
    di = (idx.normalize().tz_localize(None) - pd.Timestamp(start)).days.to_numpy()
    noise = np.convolve(rng.normal(0, 0.06, len(idx)), np.ones(4) / 4, mode="same")
    cloud = np.clip(day_cloud[di] + noise * (1 - day_cloud[di] + 0.1) * 3, 0.1, 1.05)
    poa = cs * cloud
    hour = (idx.hour + idx.minute / 60).to_numpy()
    temp = 26 + 10 * np.sin((hour - 9) / 24 * 2 * np.pi).clip(-0.6) + np.linspace(0, 8, len(idx)) - 4 * (1 - cloud)

    # ---- soiling per inverter, washes, rain resets, dust storms
    rate = rng.uniform(0.0025, 0.005, N_INV)
    wash_every = 15
    first_wash = rng.integers(0, wash_every, N_INV)
    soil = np.zeros((nd, N_INV))  # fraction lost at start of day
    s = rng.uniform(0.0, 0.03, N_INV)
    log = []
    # washes logged but not done: INV07's 3rd and INV15's 4th scheduled wash
    skipped = {(6, int(first_wash[6]) + 2 * wash_every), (14, int(first_wash[14]) + 3 * wash_every)}
    for d in range(nd):
        if rain[d] > 5:
            s *= 0.2
        if dust_storm[d]:
            s += rng.uniform(0.02, 0.04, N_INV)
        soil[d] = s
        for i in range(N_INV):
            if (d - first_wash[i]) % wash_every == 0 and not monsoon[d]:
                log.append({"date": days[d].date().isoformat(), "inverter_id": f"INV{i+1:02d}", "done_by": "O&M contractor"})
                if (i, d) in skipped:
                    continue
                s[i] = 0.003
        s = s + rate
    soil_b = soil[di]  # (blocks, inverters)

    # ---- faults at SCB level
    fault_factor = np.ones((len(idx), N_INV, N_SCB))
    faults = []
    for k in range(6):
        i, j = rng.integers(0, N_INV), rng.integers(0, N_SCB)
        frac = [0.083, 0.167, 0.083, 0.25, 0.35, 0.10][k]
        d0 = int(rng.integers(5, nd - 10))
        fault_factor[di >= d0, i, j] = 1 - frac
        faults.append({"inverter_id": f"INV{i+1:02d}", "scb_id": f"INV{i+1:02d}-SCB{j+1:02d}", "from": days[d0].date().isoformat(), "loss_fraction": frac})
    trip_inv, trip_day = 11, int(nd * 0.6)
    fault_factor[(di >= trip_day) & (di < trip_day + 2), trip_inv, :] = 0.0

    # ---- power
    exp_scb = pv_model.expected_ac_kw(poa, temp, SCB_DC_KWP, 1e9) / (1 - pv_model.SYSTEM_LOSSES) * 0.985  # DC-side kW
    scb_kw = exp_scb[:, None, None] * (1 - soil_b)[:, :, None] * fault_factor
    scb_kw *= rng.normal(1, 0.006, scb_kw.shape)  # sensor and mismatch noise
    inv_kw = np.minimum(scb_kw.sum(axis=2) * (1 - pv_model.SYSTEM_LOSSES) / 0.985, INV_AC_KW)

    # ---- curtailment instructions
    curtail = []
    cdays = sorted(rng.choice(np.arange(10, nd - 14), 6, replace=False))
    freq = 50.0 + np.convolve(rng.normal(0, 0.02, len(idx)), np.ones(8) / 8, mode="same")
    for n, d in enumerate(cdays):
        s_ts = pd.Timestamp(days[d].date().isoformat() + " 11:00", tz=TZ)
        e_ts = s_ts + pd.Timedelta(hours=4)
        cap_mw = float(rng.choice([30, 35, 40]))
        m = (idx >= s_ts) & (idx < e_ts)
        tot = inv_kw[m].sum(axis=1, keepdims=True)
        scale = np.minimum(1.0, cap_mw * 1000 / np.maximum(tot, 1))
        inv_kw[m] *= scale
        if n in (1, 4):
            freq[m] = 50.08 + rng.normal(0, 0.01, m.sum())  # high-frequency: grid security
        curtail.append({"start": s_ts.isoformat(), "end": e_ts.isoformat(), "instructed_mw": cap_mw, "issued_by": "SLDC" if n != 3 else "RLDC",
                        "reason": "transmission constraint" if n == 2 else "not stated"})
    # SCB readings follow their inverter's actual output (curtailment acts at the inverter)
    ratio = np.divide(inv_kw, scb_kw.sum(axis=2) * (1 - pv_model.SYSTEM_LOSSES) / 0.985, out=np.ones_like(inv_kw), where=scb_kw.sum(axis=2) > 1)
    scb_kw = scb_kw * np.minimum(ratio, 1.0)[:, :, None]

    plant_kw = inv_kw.sum(axis=1)
    meter_mwh = plant_kw * 0.985 / 1000 * 0.25

    # ---- QCA day-ahead schedule: knows weather imperfectly, assumes PR, ignores curtailment and faults
    day_bias = np.where(monsoon, rng.normal(0, 0.18, nd), rng.normal(0.02, 0.06, nd))
    fc_cloud = np.clip(np.where(monsoon, 0.65, 0.97)[di] * (1 + day_bias[di]), 0.2, 1.05)
    fc_poa = cs * fc_cloud
    fc_kw = np.minimum(pv_model.expected_ac_kw(fc_poa, temp, INV_DC_KWP, INV_AC_KW) * 0.965, INV_AC_KW) * N_INV
    schedule_mwh = np.round(fc_kw * 0.985 / 1000 * 0.25, 3)
    avc_mw = np.full(len(idx), 50.0)
    avc_mw[(di >= trip_day) & (di < trip_day + 2)] = 47.5

    # ---- write files
    ts = idx.strftime("%Y-%m-%dT%H:%M:%S%z")
    pd.DataFrame({"ts": ts, "poa_wm2": poa.round(1), "temp_air_c": temp.round(1)}).to_csv(out / "weather.csv", index=False)
    pd.DataFrame({"date": days.date, "rain_mm": rain.round(1)}).to_csv(out / "rain_daily.csv", index=False)
    pd.DataFrame({"ts": ts, "actual_mwh": meter_mwh.round(4)}).to_csv(out / "meter.csv", index=False)
    pd.DataFrame({"ts": ts, "schedule_mwh": schedule_mwh, "avc_mw": avc_mw, "revision": 0}).to_csv(out / "schedule.csv", index=False)
    pd.DataFrame({"ts": ts, "hz": freq.round(3)}).to_csv(out / "frequency.csv", index=False)
    scb_ids = [f"INV{i+1:02d}-SCB{j+1:02d}" for i in range(N_INV) for j in range(N_SCB)]
    day_mask = cs > 5
    scb_long = pd.DataFrame(scb_kw[day_mask].reshape(day_mask.sum(), -1).round(2), columns=scb_ids)
    scb_long.insert(0, "ts", ts[day_mask])
    scb_long.to_csv(out / "scb_power_wide.csv", index=False)
    inv_cols = [f"INV{i+1:02d}" for i in range(N_INV)]
    inv_df = pd.DataFrame(inv_kw[day_mask].round(2), columns=inv_cols)
    inv_df.insert(0, "ts", ts[day_mask])
    inv_df.to_csv(out / "inverter_power_wide.csv", index=False)
    pd.DataFrame(log).to_csv(out / "cleaning_log.csv", index=False)
    pd.DataFrame(curtail).to_csv(out / "curtailment_log.csv", index=False)
    fc_days = pd.date_range(pd.Timestamp(end) + pd.Timedelta(days=1), periods=7)
    pd.DataFrame({"date": fc_days.date, "rain_mm": [0, 0, 2.0, 14.0, 6.0, 0, 9.0]}).to_csv(out / "rain_forecast.csv", index=False)

    plant = {
        "plant_id": "IN-RJ-SAMPLE-01", "name": "Sample Plant (synthetic)", "lat": LAT, "lon": LON,
        "capacity_ac_mw": N_INV * INV_AC_KW / 1000, "capacity_dc_mwp": N_INV * INV_DC_KWP / 1000,
        "connection": "ists", "state_code": "IN-RJ", "country_code": "IND", "technology": "solar",
        "contract_rate_inr_kwh": TARIFF, "dsm_regime_override": None,
        "cost_per_wash_inr": 9500, "max_washes_per_day": 3,
        "inverters": [{"inverter_id": f"INV{i+1:02d}", "ac_kw": INV_AC_KW, "dc_kwp": INV_DC_KWP,
                       "scbs": [{"scb_id": f"INV{i+1:02d}-SCB{j+1:02d}", "dc_kwp": SCB_DC_KWP, "strings": 12} for j in range(N_SCB)]}
                      for i in range(N_INV)],
        "source": "synthetic: data/sources/sample-plant", "as_of": end,
    }
    (out / "plant.json").write_text(json.dumps(plant, indent=1))

    # official weekly DSM account (what the RPC publishes); one week deliberately wrong
    truth = {"faults": faults, "trip": {"inverter_id": f"INV{trip_inv+1:02d}", "from": days[trip_day].date().isoformat(), "days": 2},
             "skipped_washes": [{"inverter_id": f"INV{i+1:02d}", "date": days[d].date().isoformat()} for i, d in skipped],
             "curtailment_grid_security_events": [curtail[1]["start"], curtail[4]["start"]],
             # frequency stays in band, but the instruction states a grid-security reason
             "curtailment_stated_reason_events": [curtail[2]["start"]],
             "dust_storms": [days[d].date().isoformat() for d in np.where(dust_storm)[0]],
             "soiling_rate_per_day": dict(zip(inv_cols, rate.round(4)))}
    blocks = pd.DataFrame({"actual_mwh": meter_mwh, "schedule_mwh": schedule_mwh, "avc_mw": avc_mw}, index=idx)
    ch = dsm_rules.block_charges(blocks, TARIFF)
    weekly = ch["settlement_inr"].groupby(idx.tz_localize(None).to_period("W-SUN").start_time).sum()
    write_official_dsm_account(out, weekly)
    truth["official_account_error"] = {"week_start": str(weekly.index[5].date()), "error_inr": -185000.0}
    (out / "_truth.json").write_text(json.dumps(truth, indent=1))
    return truth


def write_official_dsm_account(out: Path, weekly_settlement: pd.Series, wrong_week: int = 5, error_inr: float = -185000.0):
    """Mimic the RPC weekly account from our own correct maths, with one week off by error_inr."""
    acc = weekly_settlement.round(0).copy()
    if len(acc) > wrong_week:
        acc.iloc[wrong_week] += error_inr
    acc.rename("dsm_charge_inr").rename_axis("week_start").reset_index().to_csv(out / "dsm_account_weekly.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--start", default="2026-03-15")
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    print(json.dumps(generate(Path(a.out), a.start, a.end, a.seed), indent=1)[:2000])
