"""Energy data ingestion/validation and deterministic calculations.

Every number shown anywhere in EcoGrid comes from these pure functions or from SQL over
the `readings` table. The LLM never computes figures.
"""
import hashlib, io, re
import numpy as np
import pandas as pd
from . import db

TEMPLATE_COLUMNS = ["timestamp", "site", "meter_id", "kwh", "tariff_eur_per_kwh", "emission_factor_kg_per_kwh", "factor_source", "unit"]
ALIASES = {
    "timestamp": ["timestamp", "datetime", "date", "time", "ts"],
    "site": ["site", "building", "location"],
    "meter_id": ["meter_id", "meter", "equipment", "equipment_id", "meter_or_equipment"],
    "kwh": ["kwh", "energy_kwh", "consumption_kwh", "consumption", "energy", "value"],
    "tariff_eur_per_kwh": ["tariff_eur_per_kwh", "tariff", "price_eur_per_kwh", "tariff_eur_kwh", "price"],
    "emission_factor_kg_per_kwh": ["emission_factor_kg_per_kwh", "emission_factor", "factor", "ef_kg_co2e_kwh", "emission_factor_kg_co2e_kwh"],
    "factor_source": ["factor_source", "source", "emission_factor_source"],
    "unit": ["unit", "units"],
}
UNIT_TO_KWH = {"kwh": 1.0, "mwh": 1000.0, "wh": 0.001, "": 1.0}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_ROWS = 500_000


def template_csv():
    rows = [
        ["2026-01-01 00:00", "Main Warehouse", "METER-01", 42.5, 0.145, 0.120, "Example only - replace with your supplier/national source and year", "kWh"],
        ["2026-01-01 01:00", "Main Warehouse", "METER-01", 40.1, 0.145, 0.120, "Example only - replace with your supplier/national source and year", "kWh"],
    ]
    return pd.DataFrame(rows, columns=TEMPLATE_COLUMNS).to_csv(index=False)


def _rename(df):
    low = {c: re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_") for c in df.columns}
    df = df.rename(columns=low)
    mapping = {}
    for canon, alts in ALIASES.items():
        for a in alts:
            if a in df.columns and canon not in mapping.values():
                mapping[a] = canon
                break
    return df.rename(columns=mapping)


def read_upload(filename, data):
    """Parse CSV/XLSX bytes safely (untrusted input). Returns DataFrame."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File too large (limit 25 MB)")
    name = filename.lower()
    if name.endswith(".csv") or name.endswith(".txt"):
        try:
            df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, na_values=[""], nrows=MAX_ROWS + 1, sep=None, engine="python", encoding="utf-8-sig")
        except UnicodeDecodeError:
            df = pd.read_csv(io.BytesIO(data), dtype=str, na_values=[""], nrows=MAX_ROWS + 1, sep=None, engine="python", encoding="latin-1")
    elif name.endswith(".xlsx"):
        df = pd.read_excel(io.BytesIO(data), dtype=str, engine="openpyxl", nrows=MAX_ROWS + 1)
    else:
        raise ValueError("Only .csv and .xlsx files are accepted")
    if len(df) > MAX_ROWS:
        raise ValueError(f"Too many rows (limit {MAX_ROWS})")
    return df


def validate(df, default_tariff=None, default_factor=None, default_factor_source=""):
    """Validate/normalise. Returns (clean_df, report dict). Rows with problems are rejected and counted by reason."""
    df = _rename(df.copy())
    report = {"rows_total": int(len(df)), "rejected": {}, "warnings": [], "columns_found": list(df.columns)}
    missing = [c for c in ("timestamp", "kwh") if c not in df.columns]
    if missing:
        raise ValueError("Missing required column(s): " + ", ".join(missing) + ". Download the template for the expected format.")
    for opt, default in (("site", "Site 1"), ("meter_id", "METER-1"), ("factor_source", ""), ("unit", "kWh")):
        if opt not in df.columns:
            df[opt] = default
            report["warnings"].append(f"Column '{opt}' not provided - using '{default}'.")
        df[opt] = df[opt].fillna(default).astype(str).str.strip()
    for opt in ("tariff_eur_per_kwh", "emission_factor_kg_per_kwh"):
        if opt not in df.columns:
            df[opt] = np.nan
    ok = pd.Series(True, index=df.index)

    def reject(mask, reason):
        nonlocal ok
        m = mask & ok
        if m.any():
            report["rejected"][reason] = report["rejected"].get(reason, 0) + int(m.sum())
        ok &= ~mask

    ts = pd.to_datetime(df["timestamp"], errors="coerce", dayfirst=False)
    reject(ts.isna(), "unparseable or missing timestamp")
    kwh = pd.to_numeric(df["kwh"].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    reject(kwh.isna(), "missing or non-numeric kWh")
    unit = df["unit"].str.lower().str.replace(" ", "")
    bad_unit = ~unit.isin(UNIT_TO_KWH)
    reject(bad_unit, "unsupported unit (use Wh, kWh or MWh)")
    kwh = kwh * unit.map(UNIT_TO_KWH).fillna(1.0)
    reject(kwh < 0, "negative kWh")
    reject(kwh > 1e7, "implausible kWh (>10 GWh in one interval)")
    tariff = pd.to_numeric(df["tariff_eur_per_kwh"], errors="coerce")
    factor = pd.to_numeric(df["emission_factor_kg_per_kwh"], errors="coerce")
    if default_tariff is not None:
        tariff = tariff.fillna(default_tariff)
    if default_factor is not None:
        factor = factor.fillna(default_factor)
        df.loc[df["factor_source"] == "", "factor_source"] = default_factor_source
    reject(tariff.notna() & ((tariff < 0) | (tariff > 10)), "tariff outside 0-10 EUR/kWh")
    reject(factor.notna() & ((factor < 0) | (factor > 5)), "emission factor outside 0-5 kg CO2e/kWh")
    out = pd.DataFrame({"ts": ts, "site": df["site"].str[:80], "meter_id": df["meter_id"].str[:80], "kwh": kwh,
                        "tariff": tariff, "emission_factor": factor, "factor_source": df["factor_source"].str[:300]})[ok]
    dup = out.duplicated(["ts", "site", "meter_id"], keep="first")
    if dup.any():
        report["rejected"]["duplicate timestamp/site/meter"] = int(dup.sum())
        out = out[~dup]
    if out["tariff"].isna().any():
        report["warnings"].append(f"{int(out['tariff'].isna().sum())} rows have no tariff - cost cannot be calculated for them.")
    if out["emission_factor"].isna().any():
        report["warnings"].append(f"{int(out['emission_factor'].isna().sum())} rows have no emission factor - carbon cannot be calculated for them.")
    out = out.sort_values(["site", "meter_id", "ts"]).reset_index(drop=True)
    report["rows_valid"] = int(len(out))
    report["rows_rejected"] = report["rows_total"] - report["rows_valid"]
    if len(out) >= 3:
        report["completeness_pct"] = completeness(out)
    return out, report


def completeness(df):
    """Share of expected intervals present per (site, meter), using the median step as the expected cadence."""
    exp = got = 0
    for _, g in df.groupby(["site", "meter_id"]):
        t = g["ts"].sort_values()
        if len(t) < 3:
            got += len(t); exp += len(t); continue
        step = t.diff().dropna().median()
        if step <= pd.Timedelta(0):
            continue
        expected = int((t.iloc[-1] - t.iloc[0]) / step) + 1
        exp += expected; got += len(t)
    return round(100 * got / exp, 1) if exp else 100.0


def save_dataset(name, df, report, synthetic=False, notes="", raw_bytes=b""):
    sha = hashlib.sha256(raw_bytes).hexdigest() if raw_bytes else ""
    with db.tx() as c:
        c.execute("UPDATE datasets SET active=0")
        cur = c.execute("INSERT INTO datasets(name,uploaded_at,rows_total,rows_valid,rows_rejected,is_synthetic,active,notes,sha256) VALUES(?,?,?,?,?,?,1,?,?)",
                        (name, db.now(), report["rows_total"], report["rows_valid"], report["rows_rejected"], int(synthetic), notes + " | " + db.j(report), sha))
        ds = cur.lastrowid
        rows = [(ds, r.ts.strftime("%Y-%m-%d %H:%M:%S"), r.site, r.meter_id, float(r.kwh),
                 None if pd.isna(r.tariff) else float(r.tariff), None if pd.isna(r.emission_factor) else float(r.emission_factor), r.factor_source)
                for r in df.itertuples(index=False)]
        c.executemany("INSERT INTO readings(dataset_id,ts,site,meter_id,kwh,tariff,emission_factor,factor_source) VALUES(?,?,?,?,?,?,?,?)", rows)
    db.bump_dirty()
    return ds


def active_dataset():
    return db.q1("SELECT * FROM datasets WHERE active=1 ORDER BY id DESC LIMIT 1")


def load(dataset_id=None):
    if dataset_id is None:
        ds = active_dataset()
        if not ds:
            return pd.DataFrame(columns=["ts", "site", "meter_id", "kwh", "tariff", "emission_factor", "factor_source"])
        dataset_id = ds["id"]
    rows = db.q("SELECT ts,site,meter_id,kwh,tariff,emission_factor,factor_source FROM readings WHERE dataset_id=? ORDER BY ts", (dataset_id,))
    df = pd.DataFrame(rows, columns=["ts", "site", "meter_id", "kwh", "tariff", "emission_factor", "factor_source"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df


# ---------- deterministic formulas required by the assignment ----------
def total_kwh(df): return float(df["kwh"].sum())
def cost_eur(df):
    d = df.dropna(subset=["tariff"]); return float((d["kwh"] * d["tariff"]).sum())
def carbon_kg(df):
    d = df.dropna(subset=["emission_factor"]); return float((d["kwh"] * d["emission_factor"]).sum())
def energy_savings(baseline_kwh, improved_kwh): return baseline_kwh - improved_kwh
def financial_savings(saved_kwh, tariff): return saved_kwh * tariff
def savings_pct(baseline_kwh, saved_kwh): return (saved_kwh / baseline_kwh * 100) if baseline_kwh else 0.0
def payback_years(investment_eur, annual_saving_eur):
    return (investment_eur / annual_saving_eur) if annual_saving_eur and annual_saving_eur > 0 else None


def daily(df, by_site=False):
    d = df.copy(); d["date"] = d["ts"].dt.strftime("%Y-%m-%d")
    d["cost"] = d["kwh"] * d["tariff"]; d["carbon"] = d["kwh"] * d["emission_factor"]
    keys = ["date", "site"] if by_site else ["date"]
    g = d.groupby(keys).agg(kwh=("kwh", "sum"), cost_eur=("cost", "sum"), kg_co2e=("carbon", "sum")).reset_index()
    return g.sort_values(keys)


def summary(df):
    if df.empty:
        return {}
    dd = daily(df)
    peak = df.groupby("ts")["kwh"].sum()
    return {
        "records": int(len(df)), "sites": sorted(df["site"].unique().tolist()), "meters": int(df["meter_id"].nunique()),
        "start": df["ts"].min().strftime("%Y-%m-%d %H:%M"), "end": df["ts"].max().strftime("%Y-%m-%d %H:%M"),
        "days": int(len(dd)), "total_kwh": total_kwh(df), "avg_daily_kwh": float(dd["kwh"].mean()),
        "max_daily_kwh": float(dd["kwh"].max()), "max_daily_date": dd.loc[dd["kwh"].idxmax(), "date"],
        "peak_interval_kwh": float(peak.max()), "peak_interval_ts": peak.idxmax().strftime("%Y-%m-%d %H:%M"),
        "cost_eur": cost_eur(df), "kg_co2e": carbon_kg(df),
        "tariff_coverage_pct": round(100 * df["tariff"].notna().mean(), 1), "factor_coverage_pct": round(100 * df["emission_factor"].notna().mean(), 1),
        "completeness_pct": completeness(df),
    }
