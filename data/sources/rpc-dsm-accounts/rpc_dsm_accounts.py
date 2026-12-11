"""Regional power committee (RPC) weekly DSM accounts. Public entry of data/sources/rpc-dsm-accounts.

Reads the weekly Deviation Settlement Account PDF that ERPC publishes and, when present, its
block-wise data workbook. Every parse is checked against the PDF's own totals; a mismatch stops
with AccountTotalsError instead of returning numbers.

Tables read from the PDF:
- summary: "Deviation Settlement Account" in Rs lakh, one row per entity with its section
  (e.g. "RE GENERATORS"), payable B, receivable C, final payable D, final receivable E.
- daywise: "Day-wise schedule, actual and Deviation charge statement", one row per entity per day,
  in MWh and rupees, plus the "Week total" rows of the weekly summary.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

LAKH = 100_000
RE_SECTION = "RE GENERATORS"
_NUM = r"-?\d+(?:\.\d+)?"
_DAY_ROW = re.compile(rf"^(\d{{4}}-\d{{2}}-\d{{2}}|Week total)\s+(.+?)((?:\s+{_NUM}){{5,6}})$")
_PERIOD = re.compile(r"for the period (\d{2}-\d{2}-\d{4}) to (\d{2}-\d{2}-\d{4})", re.I)
_SECTIONS = {"BENEFICIARIES OF EASTERN REGION", "GENERATORS (TARIFF UNDER SEC 62 OR 63)",
             "GENERATORS (PART TARIFF UNDER SEC 62 OR 63)", "OTHER GENERATORS", "INTER-REGIONAL",
             "INTER-NATIONAL", "INFIRM GENERATORS", RE_SECTION}
DAY_COLS = ["schedule_mwh", "actual_mwh", "sras_mwh", "deviation_mwh", "dsm_payable_inr", "dsm_receivable_inr"]


class AccountTotalsError(ValueError):
    """Extracted rows do not add up to the totals printed in the account."""


@dataclass
class WeeklyAccount:
    rpc: str
    period_start: pd.Timestamp
    period_end: pd.Timestamp
    summary: pd.DataFrame          # entity, section, payable_inr, receivable_inr, final_payable_inr, final_receivable_inr
    daywise: pd.DataFrame          # date, entity, section + DAY_COLS
    week_totals: pd.DataFrame      # entity + DAY_COLS, as printed
    printed_totals: dict = field(default_factory=dict)
    source: dict = field(default_factory=dict)

    def solar(self) -> pd.DataFrame:
        """Day-wise rows of the RE generators (in ERPC, the solar entities)."""
        return self.daywise[self.daywise["section"] == RE_SECTION].reset_index(drop=True)


def _num(s: str) -> float:
    return float(s)


def _parse_summary(pages) -> tuple[pd.DataFrame, dict]:
    """Summary table: assign each number to column B-E by x-position under the A..E letter row."""
    rows, section, printed, cols = [], None, {}, None
    for page in pages:
        text = page.extract_text() or ""
        if "Name of Entity" not in text:
            continue
        words = page.extract_words()
        letters = {w["text"]: (w["x0"] + w["x1"]) / 2 for w in words if w["text"] in "BCDE" and len(w["text"]) == 1}
        if set(letters) == set("BCDE"):
            cols = letters
        if cols is None:
            raise AccountTotalsError("summary table has no B..E column header")
        lines: dict[int, list] = {}
        for w in words:
            lines.setdefault(round(w["top"]), []).append(w)
        for top in sorted(lines):
            ws = sorted(lines[top], key=lambda w: w["x0"])
            label = " ".join(w["text"] for w in ws if not re.fullmatch(_NUM, w["text"]))
            nums = [w for w in ws if re.fullmatch(_NUM, w["text"])]
            whole = " ".join(w["text"] for w in ws).upper()
            if whole in _SECTIONS:
                section = whole
                continue
            if section is None or label in ("", "A B C D E", "Name of Entity") or "DSM Charges" in label \
                    or label.startswith(("Payable", "(All figures")):
                continue
            vals = {}
            for w in nums:
                x = (w["x0"] + w["x1"]) / 2
                col = min(cols, key=lambda c: abs(cols[c] - x))
                vals[col] = _num(w["text"]) * LAKH
            if label == "Total":
                printed = {f"total_{c}": v for c, v in vals.items()}
                section = None
                continue
            rows.append({"entity": label, "section": section,
                         "payable_inr": vals.get("B", 0.0), "receivable_inr": vals.get("C", 0.0),
                         "final_payable_inr": vals.get("D", 0.0), "final_receivable_inr": vals.get("E", 0.0)})
        m = re.search(r"Payable To The Pool \(A\)\s*:\s*(" + _NUM + ")", text)
        if m:
            printed["pool_payable_inr"] = _num(m.group(1)) * LAKH
        m = re.search(r"Receivable From The Pool \(B\)\s*:\s*(" + _NUM + ")", text)
        if m:
            printed["pool_receivable_inr"] = _num(m.group(1)) * LAKH
    if not rows:
        raise AccountTotalsError("no summary rows found")
    return pd.DataFrame(rows), printed


def _parse_daywise(pages) -> tuple[pd.DataFrame, pd.DataFrame]:
    days, weeks = [], []
    for page in pages:
        text = page.extract_text() or ""
        if "Deviation charge statement" not in text and "SUMMARY OF WEEKLY DEVIATION" not in text \
                and "Week total" not in text:
            continue
        for line in text.splitlines():
            m = _DAY_ROW.match(line.strip())
            if not m:
                continue
            nums = [_num(x) for x in m.group(3).split()]
            blank = len(nums) == 5  # schedule cell left blank (e.g. infirm power): 5 numbers, not 6
            sched, actual, sras, dev, pay, recv = ([0.0] + nums) if blank else nums
            row = {"entity": m.group(2).strip(), "schedule_mwh": sched, "actual_mwh": actual, "sras_mwh": sras,
                   "deviation_mwh": dev, "dsm_payable_inr": pay, "dsm_receivable_inr": recv,
                   "schedule_blank": blank}
            if m.group(1) == "Week total":
                weeks.append(row)
            else:
                days.append({"date": pd.Timestamp(m.group(1)), **row})
    return pd.DataFrame(days), pd.DataFrame(weeks)


def parse_weekly_pdf(path: str | Path, rpc: str = "ERPC") -> WeeklyAccount:
    """Parse an ERPC weekly DSM account PDF and check it against its own totals."""
    import pdfplumber

    path = Path(path)
    with pdfplumber.open(path) as pdf:
        pages = pdf.pages
        full = "\n".join((p.extract_text() or "") for p in pages)
        m = _PERIOD.search(full)
        if not m:
            raise AccountTotalsError("no 'for the period dd-mm-yyyy to dd-mm-yyyy' line found")
        start, end = (pd.to_datetime(x, format="%d-%m-%Y") for x in m.groups())
        summary, printed = _parse_summary(pages)
        daywise, weeks = _parse_daywise(pages)
    sections = dict(zip(summary["entity"], summary["section"]))
    daywise["section"] = daywise["entity"].map(sections)
    source_file = path.with_name("source.json")
    source = json.loads(source_file.read_text()) if source_file.exists() else {}
    acct = WeeklyAccount(rpc, start, end, summary, daywise, weeks, printed, source)
    check_totals(acct)
    return acct


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol + 1e-9


def check_totals(acct: WeeklyAccount) -> None:
    """Stop on any mismatch between extracted rows and the account's printed totals.

    1. Each entity's day rows add up to its printed Week total (MWh within 0.001 per day,
       rupees within Rs 1 per day: the day rows are rounded to whole rupees).
    2. Each entity's Week total rupees equal the summary's payable B and receivable C (Rs lakh, 5 dp = Rs 1).
    3. Summary rows add up to the printed Total row and to Payable To / Receivable From The Pool.
    4. Final D/E are B minus C netted to one side.
    5. Every day of the period is present for every entity, and every RE generator has day rows.
    """
    errs = []
    d, w, s = acct.daywise, acct.week_totals, acct.summary
    n_days = (acct.period_end - acct.period_start).days + 1
    if d.empty or w.empty:
        raise AccountTotalsError("no day-wise or week-total rows extracted")
    sums = d.groupby("entity")[DAY_COLS].sum()
    counts = d.groupby("entity")["date"].nunique()
    for _, row in w.iterrows():
        e = row["entity"]
        if e not in sums.index:
            errs.append(f"{e}: week total printed but no day rows")
            continue
        if counts[e] != n_days:
            errs.append(f"{e}: {counts[e]} days, expected {n_days}")
        for c in DAY_COLS:
            tol = n_days * (1.0 if c.endswith("_inr") else 0.001)
            if not _close(sums.at[e, c], row[c], tol):
                errs.append(f"{e} {c}: days add to {sums.at[e, c]:.3f}, week total says {row[c]:.3f}")
    extra = set(sums.index) - set(w["entity"])
    errs += [f"{e}: day rows but no week total" for e in sorted(extra)]
    wk = w.set_index("entity")
    for _, row in s.iterrows():
        e = row["entity"]
        if e not in wk.index:
            continue  # inter-regional and pool lines are not in the day-wise table
        for wc, sc in (("dsm_payable_inr", "payable_inr"), ("dsm_receivable_inr", "receivable_inr")):
            if not _close(wk.at[e, wc], row[sc], 1.0):
                errs.append(f"{e} {sc}: summary says {row[sc]:.0f}, week total says {wk.at[e, wc]:.0f}")
        net = row["payable_inr"] - row["receivable_inr"]
        if not (_close(row["final_payable_inr"], max(net, 0), 1.0) and _close(row["final_receivable_inr"], max(-net, 0), 1.0)):
            errs.append(f"{e}: final D/E do not equal B - C")
    p = acct.printed_totals
    for c, key in (("payable_inr", "total_B"), ("receivable_inr", "total_C"),
                   ("final_payable_inr", "total_D"), ("final_receivable_inr", "total_E")):
        if key not in p:
            errs.append(f"printed Total row has no column {key[-1]}")
        elif not _close(s[c].sum(), p[key], len(s) * 1.0):
            errs.append(f"summary {c} adds to {s[c].sum():.0f}, printed Total says {p[key]:.0f}")
    if "pool_payable_inr" in p and "total_D" in p and not _close(p["pool_payable_inr"], p["total_D"], 1.0):
        errs.append("Payable To The Pool differs from Total D")
    if "pool_receivable_inr" in p and "total_E" in p and not _close(p["pool_receivable_inr"], p["total_E"], 1.0):
        errs.append("Receivable From The Pool differs from Total E")
    re_entities = set(s.loc[s["section"] == RE_SECTION, "entity"])
    errs += [f"{e}: RE generator in summary but no day rows" for e in sorted(re_entities - set(d["entity"]))]
    if errs:
        raise AccountTotalsError("; ".join(errs))


def load_blockwise_xlsx(path: str | Path, entity: str) -> pd.DataFrame:
    """One entity's sheet of ERPC's 'DSM_Blockwise_Data' workbook, indexed by block start (Asia/Kolkata).

    Columns: block, freq_hz, actual_mwh, schedule_mwh, sras_mwh, deviation_mwh, deviation_pct,
    dsm_payable_inr, dsm_receivable_inr, contract_rate_inr_mwh.
    """
    raw = pd.read_excel(path, sheet_name=entity, header=None)
    hdr = raw.index[raw.iloc[:, 0].astype(str).str.strip() == "Date"]
    if len(hdr) != 1:
        raise AccountTotalsError(f"{entity}: no single 'Date' header row in block-wise sheet")
    df = raw.iloc[hdr[0] + 1:].copy()
    df.columns = [str(c).replace("\\n", "\n").split("\n")[0].strip() for c in raw.iloc[hdr[0]]]
    df = df[pd.to_numeric(df["Block"], errors="coerce").notna()]
    block = df["Block"].astype(int).to_numpy()
    start = pd.to_datetime(df["Date"].astype(str)).to_numpy() + pd.to_timedelta((block - 1) * 15, unit="min")
    out = pd.DataFrame({
        "block": block,
        "freq_hz": df["Freq (Hz)"].astype(float).to_numpy(),
        "actual_mwh": df["Actual (MWH)"].astype(float).to_numpy(),
        "schedule_mwh": df["Schedule (MWH)"].astype(float).to_numpy(),
        "sras_mwh": df["SRAS (MWH)"].astype(float).to_numpy(),
        "deviation_mwh": df["Deviation (MWH)"].astype(float).to_numpy(),
        "deviation_pct": df["Deviation (%)"].astype(float).to_numpy(),
        "dsm_payable_inr": df["DSM Payable (Rs.)"].astype(float).to_numpy(),
        "dsm_receivable_inr": df["DSM Receivable (Rs.)"].astype(float).to_numpy(),
        "contract_rate_inr_mwh": df["Contract Rate (RE Gen)"].astype(float).to_numpy(),
    }, index=pd.DatetimeIndex(start).tz_localize("Asia/Kolkata"))
    if len(out) % 96:
        raise AccountTotalsError(f"{entity}: {len(out)} blocks, not whole days of 96")
    return out


def check_blockwise_against_account(blocks: pd.DataFrame, acct: WeeklyAccount, entity: str) -> pd.DataFrame:
    """Block sums per day must equal the PDF's day rows (MWh within 0.001, rupees within Rs 1). Returns the day table."""
    day = blocks.groupby(blocks.index.tz_localize(None).normalize())[
        ["schedule_mwh", "actual_mwh", "deviation_mwh", "dsm_payable_inr", "dsm_receivable_inr"]].sum()
    pdf = acct.daywise[acct.daywise["entity"] == entity].set_index("date")
    errs = []
    for c in day.columns:
        tol = 1.0 if c.endswith("_inr") else 0.001
        gap = (day[c] - pdf[c].reindex(day.index)).abs()
        if gap.isna().any() or (gap > tol + 1e-9).any():
            errs.append(f"{entity} {c}: block sums differ from the PDF by up to {gap.max():.3f}")
    if errs:
        raise AccountTotalsError("; ".join(errs))
    return day


def compare_with_rules(acct: WeeklyAccount, entity: str, contract_rate_inr_kwh: float, avc_mw: float,
                       blocks: pd.DataFrame | None = None, rules=None) -> dict:
    """Compare the account's DSM for one RE entity with shared/india-dsm-rules.

    daily: from the day-wise totals only. Net settlement is approximated as deviation x contract
      rate, which is exact only when every block stays inside the first (100%) band; gross payable
      and receivable cannot be rebuilt from day totals.
    blockwise (if blocks given): the 15-min rows run through dsm_rules.block_charges.
    Nothing here changes a rule's status.
    """
    import dsm_rules

    rate_mwh = contract_rate_inr_kwh * 1000
    d = acct.daywise[acct.daywise["entity"] == entity].set_index("date").sort_index()
    wk = acct.week_totals.set_index("entity").loc[entity]
    acct_net = d["dsm_receivable_inr"] - d["dsm_payable_inr"]
    est_net = d["deviation_mwh"] * rate_mwh
    daily = pd.DataFrame({"account_net_inr": acct_net, "daily_estimate_net_inr": est_net,
                          "gap_inr": est_net - acct_net})
    out = {"entity": entity, "period": f"{acct.period_start.date()} to {acct.period_end.date()}",
           "contract_rate_inr_kwh": contract_rate_inr_kwh, "avc_mw": avc_mw,
           "account_payable_inr": float(wk["dsm_payable_inr"]),
           "account_receivable_inr": float(wk["dsm_receivable_inr"]),
           "account_net_inr": float(wk["dsm_receivable_inr"] - wk["dsm_payable_inr"]),
           "daily_estimate_net_inr": float(est_net.sum()),
           "daily": daily}
    if blocks is not None:
        b = pd.DataFrame({"actual_mwh": blocks["actual_mwh"], "schedule_mwh": blocks["schedule_mwh"],
                          "avc_mw": avc_mw}, index=blocks.index)
        res = dsm_rules.block_charges(b, contract_rate_inr_kwh, rules=rules)
        acct_block = blocks["dsm_receivable_inr"] - blocks["dsm_payable_inr"]
        gap = res["settlement_inr"] - acct_block
        pct_gap = (res["deviation_pct"].abs() - blocks["deviation_pct"]).abs()
        out.update({
            "rule_ids": sorted(set(res["rule_id"])),
            "blocks": int(len(b)),
            "engine_net_inr": float(res["settlement_inr"].sum()),
            "engine_payable_inr": float((-res["settlement_inr"]).clip(lower=0).sum()),
            "engine_receivable_inr": float(res["settlement_inr"].clip(lower=0).sum()),
            "max_block_gap_inr": float(gap.abs().max()),
            "blocks_over_rs1": int((gap.abs() > 1).sum()),
            "max_deviation_pct_gap": float(pct_gap.max()),
            "blocks_by_band": {
                "within_first_band": int((blocks["deviation_pct"] <= _first_edge(res, rules)).sum()),
                "beyond_first_band": int((blocks["deviation_pct"] > _first_edge(res, rules)).sum()),
            },
            "over_injection_blocks_above_50_05_hz": int(((blocks["deviation_mwh"] > 0) & (blocks["freq_hz"] > 50.05)).sum()),
        })
    return out


def _first_edge(res: pd.DataFrame, rules) -> float:
    import dsm_rules

    rid = res["rule_id"].iloc[0]
    rule = next(r for r in (rules or dsm_rules.load_rules()) if r.id == rid)
    return float(rule.edges[0])


ERPC_LISTING = "https://www.erpc.gov.in/dsm-rras-fras-and-sced-accts"


def fetch_erpc_week(week_start: str, out_dir: str | Path) -> Path:
    """Download one ERPC weekly account (PDF and block-wise workbook) into out_dir, untouched,
    with source.json recording URL, fetch time and sha256. week_start like '2025-11-17'."""
    ws = pd.Timestamp(week_start)
    key = ws.strftime("%d.%m.%Y")
    listing = f"{ERPC_LISTING}?{urllib.parse.urlencode({'search': key})}"
    html = urllib.request.urlopen(listing, timeout=60).read().decode("utf-8", "ignore")
    links = re.findall(r'<a[^>]*href="([^"]+/download/[^"]+)"[^>]*>(.*?)</a>', html, re.S)
    title = None
    pdf_url = xlsx_url = None
    for i, (url, text) in enumerate(links):
        t = " ".join(re.sub(r"<[^>]+>", "", text).split())
        if url.endswith(".pdf") and key in t and "Revised" not in t and "Account" in t:
            pdf_url, title = url, t
            for url2, text2 in links[i + 1:i + 2]:
                if "upload-doc" in url2:
                    xlsx_url = url2
            break
    if not pdf_url:
        raise LookupError(f"no ERPC weekly account titled with {key} at {listing}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = {"publisher": "Eastern Regional Power Committee (ERPC)", "title": title,
            "period_start": str(ws.date()), "period_end": str((ws + pd.Timedelta(days=6)).date()),
            "listing_url": listing, "files": {}}
    for name, url in (("account.pdf", pdf_url), ("blockwise.xlsx", xlsx_url)):
        if not url:
            continue
        with urllib.request.urlopen(url, timeout=180) as r:
            body = r.read()
            meta["files"][name] = {"url": url, "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   "server_last_modified": r.headers.get("Last-Modified"),
                                   "sha256": sha256(body).hexdigest(), "bytes": len(body)}
        (out / name).write_bytes(body)
    (out / "source.json").write_text(json.dumps(meta, indent=1))
    return out


def verify_raw(sample_dir: str | Path) -> None:
    """Raw files must still match the sha256 recorded when they were fetched."""
    sample_dir = Path(sample_dir)
    meta = json.loads((sample_dir / "source.json").read_text())
    for name, info in meta["files"].items():
        got = sha256((sample_dir / name).read_bytes()).hexdigest()
        if got != info["sha256"]:
            raise AccountTotalsError(f"{name}: sha256 {got} differs from source.json; raw file was changed")


def _report(acct: WeeklyAccount, cmp: dict) -> str:
    lines = [f"{cmp['entity']} {cmp['period']} (ERPC account, as fetched {acct.source.get('files', {}).get('account.pdf', {}).get('fetched_at', '?')})",
             f"  account   payable {cmp['account_payable_inr']:>10,.0f}  receivable {cmp['account_receivable_inr']:>10,.0f}  net {cmp['account_net_inr']:>10,.0f}",
             f"  daily est                                                net {cmp['daily_estimate_net_inr']:>10,.0f}"]
    if "engine_net_inr" in cmp:
        lines.append(f"  engine    payable {cmp['engine_payable_inr']:>10,.0f}  receivable {cmp['engine_receivable_inr']:>10,.0f}  net {cmp['engine_net_inr']:>10,.0f}"
                     f"  (rule {', '.join(cmp['rule_ids'])}; max block gap Rs {cmp['max_block_gap_inr']:.3f})")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared" / "india-dsm-rules"))

    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("samples") / "erpc-2025-11-17"
    verify_raw(folder)
    a = parse_weekly_pdf(folder / "account.pdf")
    print(f"{a.rpc} {a.period_start.date()} to {a.period_end.date()}: {a.daywise['entity'].nunique()} entities, totals check passed")
    for e in a.solar()["entity"].unique():
        blocks = load_blockwise_xlsx(folder / "blockwise.xlsx", e) if (folder / "blockwise.xlsx").exists() else None
        if blocks is None:
            continue
        check_blockwise_against_account(blocks, a, e)
        rate = float(np.median(blocks["contract_rate_inr_mwh"])) / 1000
        avc = float(np.median((blocks["deviation_mwh"].abs() / (blocks["deviation_pct"] / 100))[blocks["deviation_pct"] > 0.5])) / 0.25
        print(_report(a, compare_with_rules(a, e, rate, round(avc, 3), blocks)))
