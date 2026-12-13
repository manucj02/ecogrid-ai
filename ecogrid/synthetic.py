"""Synthetic demo dataset generator. Always labelled SYNTHETIC; never represent as real business data."""
import numpy as np, pandas as pd

SOURCE = "SYNTHETIC demo values - not an official emission factor or tariff"


def generate(days=120, seed=42, end="2026-11-30"):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(end=pd.Timestamp(end) + pd.Timedelta(hours=23), periods=days * 24, freq="h")
    rows = []
    for site, base, night_leak in (("Demo Warehouse Riga", 55.0, 0.0), ("Demo Supermarket Riga", 90.0, 0.0)):
        hour = idx.hour.values; dow = idx.dayofweek.values
        shape = 0.55 + 0.45 * np.sin((hour - 6) / 24 * 2 * np.pi).clip(0, None) + (hour >= 8) * (hour < 19) * 0.25
        wk = np.where(dow >= 5, 0.8, 1.0)
        season = 1 + 0.12 * np.cos((idx.dayofyear.values - 20) / 365 * 2 * np.pi)
        kwh = base * shape * wk * season * rng.normal(1, 0.04, len(idx))
        # injected anomalies for demonstration (known positions)
        for k in rng.choice(len(idx) // 24, 4, replace=False):
            kwh[k * 24 + 2: k * 24 + 6] *= 2.2
        for k in rng.choice(len(idx) // 24, 2, replace=False):
            kwh[k * 24 + 10: k * 24 + 12] *= 2.8
        tariff = np.where((hour >= 7) & (hour < 23), 0.165, 0.105)
        for ts, k, t in zip(idx, kwh, tariff):
            rows.append((ts, site, "MAIN-METER", round(float(k), 3), float(t), 0.140, SOURCE, "kWh"))
    return pd.DataFrame(rows, columns=["timestamp", "site", "meter_id", "kwh", "tariff_eur_per_kwh", "emission_factor_kg_per_kwh", "factor_source", "unit"])
