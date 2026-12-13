"""Forecasting and anomaly detection (deterministic, validated, leakage-free)."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

MIN_DAYS_VALIDATED = 28


def _features(dates, t0):
    d = pd.DatetimeIndex(dates)
    X = np.zeros((len(d), 8))
    X[np.arange(len(d)), d.dayofweek] = 1.0
    X[:, 7] = (d - t0).days / 365.0
    return X


def _fit_predict(name, train, future_dates):
    """Fit using ONLY `train` (a Series indexed by date) and predict `future_dates`."""
    if name == "seasonal_naive_7d":
        last = train.iloc[-7:] if len(train) >= 7 else train
        out = []
        for d in future_dates:
            same = train[train.index.dayofweek == d.dayofweek]
            out.append(float(same.iloc[-1]) if len(same) else float(last.mean()))
        return np.array(out)
    if name == "moving_avg_7d":
        return np.repeat(float(train.iloc[-7:].mean()), len(future_dates))
    if name == "ridge_dow_trend":
        t0 = train.index[0]
        m = Ridge(alpha=1.0).fit(_features(train.index, t0), train.values)
        return np.clip(m.predict(_features(future_dates, t0)), 0, None)
    raise ValueError(name)


MODELS = ["seasonal_naive_7d", "moving_avg_7d", "ridge_dow_trend"]


def walk_forward(series, model, n_test):
    """Rolling-origin evaluation: each test day is predicted from data strictly before it (no leakage)."""
    preds, actual = [], []
    start = len(series) - n_test
    for i in range(start, len(series)):
        train = series.iloc[:i]
        preds.append(_fit_predict(model, train, [series.index[i]])[0])
        actual.append(series.iloc[i])
    p, a = np.array(preds), np.array(actual)
    mae = float(np.mean(np.abs(p - a)))
    rmse = float(np.sqrt(np.mean((p - a) ** 2)))
    nz = a > 0
    mape = float(np.mean(np.abs((p[nz] - a[nz]) / a[nz])) * 100) if nz.any() else None
    return {"mae": mae, "rmse": rmse, "mape": mape, "n_test": int(n_test)}


def forecast_series(series, horizons=(7, 30)):
    """series: daily kWh indexed by DatetimeIndex (contiguous days). Returns dict with forecasts and validation."""
    s = series.asfreq("D")
    missing = int(s.isna().sum())
    s = s.interpolate(limit_direction="both")
    n = len(s)
    res = {"days_history": n, "interpolated_days": missing, "validated": False, "limitations": []}
    if n < 14:
        res["limitations"].append(f"Only {n} days of history; at least 14 are needed for any forecast and {MIN_DAYS_VALIDATED} for validation. No forecast produced.")
        res["model"] = None
        return res
    if n < MIN_DAYS_VALIDATED:
        model = "seasonal_naive_7d"
        res["limitations"].append(f"Only {n} days of history (<{MIN_DAYS_VALIDATED}): forecast is NOT validated against held-out data; accuracy unknown.")
        res["scores"] = {}
    else:
        n_test = min(14, n // 4)
        scores = {m: walk_forward(s, m, n_test) for m in MODELS}
        model = min(scores, key=lambda m: scores[m]["mae"])
        res.update(validated=True, scores=scores, mae=scores[model]["mae"], rmse=scores[model]["rmse"], mape=scores[model]["mape"],
                   validation="Walk-forward over the last %d days; every prediction used only earlier data." % n_test)
    res["model"] = model
    last = s.index[-1]
    for h in horizons:
        fd = pd.date_range(last + pd.Timedelta(days=1), periods=h, freq="D")
        pr = _fit_predict(model, s, fd)
        res[f"forecast_{h}d"] = [{"date": d.strftime("%Y-%m-%d"), "kwh": round(float(v), 2)} for d, v in zip(fd, pr)]
        res[f"forecast_{h}d_total_kwh"] = round(float(pr.sum()), 2)
    first = res[f"forecast_{min(horizons)}d"]
    res["expected_peak_days"] = [x["date"] for x in sorted(first, key=lambda x: -x["kwh"])[:2]]
    return res


def detect_anomalies(df):
    """Robust statistical detection on a tidy readings frame.

    1. Daily kWh per site vs the median of the same weekday, scaled by MAD (robust z-score).
    2. Interval peaks: interval kWh vs site robust distribution (z>=6 on hourly-or-finer data).
    3. Night baseload: share of 22:00-05:00 load vs daytime load when intervals are sub-daily.
    Severity: |z|>=3.5 Low-Medium, >=5 High, >=7 Critical. Waste = positive excess over expected.
    """
    out = []
    d = df.copy()
    d["date"] = d["ts"].dt.normalize()
    for site, g in d.groupby("site"):
        day = g.groupby("date")["kwh"].sum()
        if len(day) >= 14:
            dow = day.index.dayofweek
            med = day.groupby(dow).transform("median")
            resid = day - med
            mad = (resid - resid.median()).abs().median() * 1.4826
            scale = mad if mad > 0 else max(resid.std(ddof=0), 1e-9)
            z = (resid - resid.median()) / scale
            for dte, zz in z[z.abs() >= 3.5].items():
                obs, exp = float(day[dte]), float(med[dte])
                out.append(dict(site=site, ts=dte.strftime("%Y-%m-%d"), kind="daily_deviation", severity=_sev(abs(zz)),
                                observed_kwh=obs, expected_kwh=exp, wasted_kwh=max(0.0, obs - exp), score=float(zz),
                                detail=f"Daily use {obs:.1f} kWh vs typical {exp:.1f} kWh for this weekday (robust z={zz:.1f})."))
        hourly = g.groupby("ts")["kwh"].sum()
        if len(hourly) >= 200 and _step_hours(hourly) <= 1.01:
            med = hourly.groupby(hourly.index.hour).transform("median")
            res = hourly - med
            mad = (res - res.median()).abs().median() * 1.4826
            if mad > 0:
                z = (res - res.median()) / mad
                hits = z[z >= 6]
                # keep the worst interval per day to avoid flooding
                for dte, grp in hits.groupby(hits.index.normalize()):
                    t = grp.idxmax(); zz = float(grp.max())
                    out.append(dict(site=site, ts=t.strftime("%Y-%m-%d %H:%M"), kind="interval_peak", severity=_sev(zz),
                                    observed_kwh=float(hourly[t]), expected_kwh=float(med[t]), wasted_kwh=max(0.0, float(hourly[t] - med[t])),
                                    score=zz, detail=f"Interval load {hourly[t]:.1f} kWh vs typical {med[t]:.1f} kWh for this hour (robust z={zz:.1f})."))
            hrs = hourly.index.hour
            night = hourly[(hrs >= 22) | (hrs < 5)]; dayt = hourly[(hrs >= 8) & (hrs < 18)]
            if len(night) and len(dayt) and dayt.mean() > 0:
                ratio = night.mean() / dayt.mean()
                if ratio >= 0.6:
                    waste = float(max(0.0, night.mean() - 0.4 * dayt.mean()) * len(night))
                    out.append(dict(site=site, ts=hourly.index.min().strftime("%Y-%m-%d"), kind="high_night_baseload", severity="High" if ratio >= 0.8 else "Medium",
                                    observed_kwh=float(night.mean()), expected_kwh=float(0.4 * dayt.mean()), wasted_kwh=waste, score=float(ratio),
                                    detail=f"Night (22-05h) average load is {ratio*100:.0f}% of daytime average. Threshold 60%; waste estimated vs a 40% reference (assumption)."))
    return out


def _sev(z):
    return "Critical" if z >= 7 else "High" if z >= 5 else "Medium"


def _step_hours(s):
    if len(s) < 3:
        return 24.0
    return float(s.index.to_series().diff().dropna().median() / pd.Timedelta(hours=1))
