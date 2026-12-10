"""Read and validate a plant's uploaded exports. Public entry of data/sources/plant-uploads.

One call, `load(folder)`, returns a PlantData with every frame indexed by 15-min block
start in IST. Validation runs on ingest and raises IngestError listing every problem,
so a bad upload stops the run instead of producing a wrong ledger.

File formats are in shared/contracts/plant-data.md. Inverter API adapters (Huawei,
Sungrow) will be their own source folders that write these same files.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

TZ = "Asia/Kolkata"


class IngestError(ValueError):
    pass


@dataclass
class PlantData:
    plant: dict
    weather: pd.DataFrame          # poa_wm2, temp_air_c
    meter: pd.DataFrame            # actual_mwh
    schedule: pd.DataFrame         # schedule_mwh, avc_mw
    scb_kw: pd.DataFrame | None    # wide: one column per scb_id
    inverter_kw: pd.DataFrame      # wide: one column per inverter_id
    frequency: pd.DataFrame | None
    cleaning_log: pd.DataFrame
    curtailment_log: pd.DataFrame
    rain_daily: pd.DataFrame | None
    rain_forecast: pd.DataFrame | None
    dsm_account: pd.DataFrame | None
    warnings: list = field(default_factory=list)

    @property
    def source_note(self) -> str:
        return f"{self.plant.get('source', 'customer upload')}, as of {self.plant.get('as_of', 'unknown')}"


def _ts_frame(path: Path, required: list[str], errors: list, ranges: dict | None = None) -> pd.DataFrame | None:
    if not path.exists():
        errors.append(f"{path.name}: missing")
        return None
    df = pd.read_csv(path)
    miss = [c for c in ["ts", *required] if c not in df.columns]
    if miss:
        errors.append(f"{path.name}: missing columns {miss}")
        return None
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(TZ)
    if df["ts"].duplicated().any():
        errors.append(f"{path.name}: {int(df['ts'].duplicated().sum())} duplicate timestamps")
    bad_grid = (df["ts"].dt.minute % 15 != 0) | (df["ts"].dt.second != 0)
    if bad_grid.any():
        errors.append(f"{path.name}: {int(bad_grid.sum())} timestamps not on 15-min block starts")
    for col, (lo, hi) in (ranges or {}).items():
        out = ~df[col].between(lo, hi) & df[col].notna()
        if out.any():
            errors.append(f"{path.name}: {int(out.sum())} values of {col} outside [{lo}, {hi}]")
    return df.set_index("ts").sort_index()


def _optional(path: Path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


def load(folder: str | Path) -> PlantData:
    folder = Path(folder)
    errors: list[str] = []
    warnings: list[str] = []
    plant = json.loads((folder / "plant.json").read_text())
    for k in ["plant_id", "lat", "lon", "capacity_ac_mw", "contract_rate_inr_kwh", "inverters", "connection"]:
        if k not in plant:
            errors.append(f"plant.json: missing {k}")
    cap = plant.get("capacity_ac_mw", 1e6)
    block_cap = cap * 0.25 * 1.1

    weather = _ts_frame(folder / "weather.csv", ["poa_wm2", "temp_air_c"], errors,
                        {"poa_wm2": (0, 1500), "temp_air_c": (-10, 60)})
    meter = _ts_frame(folder / "meter.csv", ["actual_mwh"], errors, {"actual_mwh": (-0.05 * block_cap, block_cap)})
    schedule = _ts_frame(folder / "schedule.csv", ["schedule_mwh", "avc_mw"], errors,
                         {"schedule_mwh": (0, block_cap), "avc_mw": (0, cap * 1.1)})
    inverter = _ts_frame(folder / "inverter_power_wide.csv", [], errors)
    scb = None
    if (folder / "scb_power_wide.csv").exists():
        scb = _ts_frame(folder / "scb_power_wide.csv", [], errors)
    else:
        warnings.append("no SCB data: fault finding runs at inverter level only")
    freq = None
    if (folder / "frequency.csv").exists():
        freq = _ts_frame(folder / "frequency.csv", ["hz"], errors, {"hz": (48.5, 51.5)})
    else:
        warnings.append("no grid frequency: curtailment claims cannot be tested for grid security")

    if inverter is not None:
        expected_inv = {i["inverter_id"] for i in plant.get("inverters", [])}
        missing = expected_inv - set(inverter.columns)
        if missing:
            errors.append(f"inverter_power_wide.csv: no column for {sorted(missing)[:5]}")
    if inverter is not None and meter is not None:
        producing = meter.index[meter["actual_mwh"] > 0.02 * cap * 0.25]  # above twilight output
        cols = [c for c in inverter.columns if c in {i["inverter_id"] for i in plant.get("inverters", [])}]
        have = inverter.reindex(producing)[cols]
        gaps = producing[have.isna().any(axis=1).to_numpy()]
        if len(gaps):
            warnings.append(f"inverter_power_wide.csv: {len(gaps)} blocks with metered export have no reading for at least "
                            f"one inverter (first {gaps[0]:%d %b %Y %H:%M}); the ledger reports them as data gaps and "
                            "leaves them out of the loss split")
    if meter is not None and schedule is not None:
        gap = meter.index.difference(schedule.index)
        if len(gap) > 0.01 * len(meter):
            errors.append(f"schedule.csv: {len(gap)} metered blocks have no schedule")

    clog = _optional(folder / "cleaning_log.csv")
    if clog is None:
        warnings.append("no cleaning log: wash verification skipped")
        clog = pd.DataFrame(columns=["date", "inverter_id"])
    clog["date"] = pd.to_datetime(clog["date"])
    curt = _optional(folder / "curtailment_log.csv")
    if curt is None:
        curt = pd.DataFrame(columns=["start", "end", "instructed_mw"])
    for c in ("start", "end"):
        curt[c] = pd.to_datetime(curt[c], utc=True).dt.tz_convert(TZ)

    rain = _optional(folder / "rain_daily.csv")
    rain_fc = _optional(folder / "rain_forecast.csv")
    dsm = _optional(folder / "dsm_account_weekly.csv")
    if dsm is not None:
        dsm["week_start"] = pd.to_datetime(dsm["week_start"])

    if errors:
        raise IngestError("upload failed validation:\n- " + "\n- ".join(errors))
    return PlantData(plant, weather, meter, schedule, scb, inverter, freq, clog, curt, rain, rain_fc, dsm, warnings)
