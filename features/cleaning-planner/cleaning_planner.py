"""Soiling rate, wash verification and a rain-aware wash plan. Public entry of features/cleaning-planner.

Uses the plant ledger's per-inverter soiling estimate (performance index vs its own best level
in the last 30 days), so no soiling sensor is needed.

- verify_washes(ledger, cleaning_log): each logged wash should lift the inverter's performance
  index by about the soiling it carried. A wash that recovers under half of that (and under
  0.5 percentage points) is 'not verified'.
- wash_plan(ledger, plant, rain_forecast, horizon_days=7): per inverter block, the rupees lost
  per day to dust; wash where the loss until the next useful rain (>5 mm) beats the cost of a
  wash, best first, at most max_washes_per_day a day. Same contract, better dates.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

USEFUL_RAIN_MM = 5.0
MIN_SOILING = 0.015      # below 1.5% dust a wash's effect is inside the noise
PLANT_WIDE_JUMP = 0.01   # peers rose >1% too: rain or weather, not the wash


def verify_washes(ledger, cleaning_log: pd.DataFrame) -> pd.DataFrame:
    soil = ledger.inv_daily["soiling_frac"]
    pi = ledger.inv_daily["pi"]
    days = soil.index.tz_localize(None).normalize()
    soil = soil.set_axis(days)
    pi = pi.set_axis(days)
    rows = []
    for _, w in cleaning_log.iterrows():
        d, inv = pd.Timestamp(w["date"]).normalize(), w["inverter_id"]
        if inv not in soil.columns or d not in soil.index:
            continue
        before = pi[inv].loc[:d - pd.Timedelta(days=1)].dropna().tail(2)
        after = pi[inv].loc[d + pd.Timedelta(days=1):].dropna().head(2)
        carried = soil[inv].loc[:d - pd.Timedelta(days=1)].tail(1)
        if before.empty or after.empty or carried.empty:
            continue
        # compare with inverters not washed around that day, so a dust storm or cloud change cancels
        near = cleaning_log[(pd.to_datetime(cleaning_log["date"]) - d).abs() <= pd.Timedelta(days=2)]["inverter_id"]
        peers = [c for c in pi.columns if c not in set(near)]
        jump_own = float(after.mean() / before.mean() - 1)
        pb = pi[peers].loc[before.index].mean(axis=1).mean()
        pa = pi[peers].loc[after.index].mean(axis=1).mean()
        peer_jump = float(pa / pb - 1) if peers and pb > 0 else 0.0
        jump = jump_own - peer_jump
        exp = float(carried.iloc[0])
        unclear = "too little dust to tell" if exp < MIN_SOILING else (
            "rain or a plant-wide change the same day: cannot tell" if peer_jump > PLANT_WIDE_JUMP else "")
        if unclear:
            rows.append({"date": d.date(), "inverter_id": inv, "soiling_before_pct": round(100 * exp, 2),
                         "recovery_pct": round(100 * jump, 2), "verified": None, "note": unclear})
            continue
        ok = jump >= 0.5 * exp
        rows.append({"date": d.date(), "inverter_id": inv, "soiling_before_pct": round(100 * exp, 2),
                     "recovery_pct": round(100 * jump, 2), "verified": ok,
                     "note": "" if ok else "no recovery seen: ask for photos or withhold payment for this wash"})
    return pd.DataFrame(rows)


def soiling_rates(ledger) -> pd.Series:
    """Median daily increase of soiling fraction per inverter, ignoring wash and rain days (drops)."""
    s = ledger.inv_daily["soiling_frac"]
    d = s.diff()
    return d.where(d > 0).median().rename("soiling_per_day")


def wash_plan(ledger, plant: dict, rain_forecast: pd.DataFrame | None, horizon_days: int = 7) -> pd.DataFrame:
    tariff = plant["contract_rate_inr_kwh"] * 1000
    cost = plant.get("cost_per_wash_inr", 10000)
    cap = plant.get("max_washes_per_day", 3)
    soil_now = ledger.inv_daily["soiling_frac"].iloc[-1]
    rate = soiling_rates(ledger).fillna(0.003)
    exp_day = ledger.inv_daily["expected_mwh"].tail(14).median()
    last = ledger.inv_daily.index[-1].tz_localize(None).normalize()
    dates = pd.date_range(last + pd.Timedelta(days=1), periods=horizon_days)
    rain = pd.Series(0.0, index=dates)
    if rain_forecast is not None:
        rf = rain_forecast.assign(date=pd.to_datetime(rain_forecast["date"])).set_index("date")["rain_mm"]
        rain = rf.reindex(dates).fillna(0)
    rain_days = [i for i, r in enumerate(rain) if r >= USEFUL_RAIN_MM]
    days_to_rain = rain_days[0] if rain_days else horizon_days
    rows = []
    for inv in soil_now.index:
        s0, r = float(soil_now[inv]), float(rate[inv])
        # loss avoided by washing today vs waiting for rain (rain resets most dust)
        avoided = sum((s0 + r * k) * exp_day[inv] * tariff for k in range(days_to_rain))
        rows.append({"inverter_id": inv, "soiling_pct": round(100 * s0, 2), "rate_pct_per_day": round(100 * r, 3),
                     "loss_inr_per_day": round(s0 * exp_day[inv] * tariff, 0),
                     "days_to_useful_rain": days_to_rain, "net_benefit_inr": round(avoided - cost, 0)})
    plan = pd.DataFrame(rows).sort_values("net_benefit_inr", ascending=False)
    plan["action"] = np.where(plan["net_benefit_inr"] > 0, "wash", "wait for rain" if rain_days else "wait")
    washes = plan.index[plan["action"] == "wash"]
    plan["wash_on"] = None
    for n, i in enumerate(washes):
        plan.loc[i, "wash_on"] = dates[min(n // cap, len(dates) - 1)].date()
    return plan.reset_index(drop=True)
