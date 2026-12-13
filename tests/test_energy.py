import io, pandas as pd, pytest
from ecogrid import energy, analytics


def test_formulas_exact():
    df = pd.DataFrame({"kwh": [10.0, 20.0], "tariff": [0.2, 0.1], "emission_factor": [0.5, 0.25]})
    assert energy.total_kwh(df) == 30.0
    assert energy.cost_eur(df) == pytest.approx(4.0)         # 10*.2 + 20*.1
    assert energy.carbon_kg(df) == pytest.approx(10.0)       # 10*.5 + 20*.25
    assert energy.energy_savings(100, 80) == 20
    assert energy.financial_savings(20, 0.15) == pytest.approx(3.0)
    assert energy.savings_pct(200, 30) == pytest.approx(15.0)
    assert energy.payback_years(12000, 3000) == 4.0
    assert energy.payback_years(1000, 0) is None


def test_validation_rejects_and_reports():
    csv = ("timestamp,site,meter_id,kwh,tariff_eur_per_kwh,emission_factor_kg_per_kwh,factor_source,unit\n"
           "2026-01-01 00:00,A,M1,10,0.2,0.1,src,kWh\n"
           "2026-01-01 00:00,A,M1,11,0.2,0.1,src,kWh\n"     # duplicate
           "not-a-date,A,M1,5,0.2,0.1,src,kWh\n"             # bad ts
           "2026-01-01 02:00,A,M1,abc,0.2,0.1,src,kWh\n"     # bad kwh
           "2026-01-01 03:00,A,M1,-4,0.2,0.1,src,kWh\n"      # negative
           "2026-01-01 04:00,A,M1,1,0.2,0.1,src,GWh\n"       # bad unit
           "2026-01-01 05:00,A,M1,2,0.2,0.1,src,MWh\n")      # unit conversion
    clean, rep = energy.validate(energy.read_upload("x.csv", csv.encode()))
    assert rep["rows_total"] == 7 and rep["rows_valid"] == 2
    assert clean["kwh"].tolist() == [10.0, 2000.0]
    assert len(rep["rejected"]) == 5


def test_missing_required_column():
    with pytest.raises(ValueError):
        energy.validate(pd.DataFrame({"timestamp": ["2026-01-01"]}))


def test_upload_type_and_size_limits():
    with pytest.raises(ValueError): energy.read_upload("evil.exe", b"x")
    with pytest.raises(ValueError): energy.read_upload("big.csv", b"x" * (energy.MAX_UPLOAD_BYTES + 1))


def test_template_roundtrip():
    clean, rep = energy.validate(energy.read_upload("t.csv", energy.template_csv().encode()))
    assert rep["rows_valid"] == 2


def test_forecast_no_leakage_and_validation():
    idx = pd.date_range("2026-01-01", periods=60, freq="D")
    base = pd.Series([100 + 20 * (d.dayofweek >= 5) for d in idx], index=idx, dtype=float)
    # poison the final day: walk-forward predictions for earlier days must not change
    poisoned = base.copy(); poisoned.iloc[-1] = 9999
    a = analytics.walk_forward(base.iloc[:-1], "ridge_dow_trend", 10)
    b = analytics.walk_forward(poisoned.iloc[:-1], "ridge_dow_trend", 10)
    assert a == b
    res = analytics.forecast_series(base)
    assert res["validated"] and res["mae"] < 1.0 and len(res["forecast_7d"]) == 7 and len(res["forecast_30d"]) == 30


def test_forecast_insufficient_history_is_stated():
    idx = pd.date_range("2026-01-01", periods=10, freq="D")
    r = analytics.forecast_series(pd.Series(range(10), index=idx, dtype=float))
    assert r["model"] is None and "Only 10 days" in r["limitations"][0]
    idx = pd.date_range("2026-01-01", periods=20, freq="D")
    r = analytics.forecast_series(pd.Series([5.0] * 20, index=idx))
    assert r["validated"] is False and "NOT validated" in r["limitations"][0]


def test_anomaly_detection_finds_injected_spike():
    idx = pd.date_range("2026-01-01", periods=60 * 24, freq="h")
    kwh = pd.Series(50.0, index=idx) + (idx.hour * 0.5)
    kwh = kwh * (1 + 0.01 * ((idx.dayofyear * 7) % 3))
    kwh.loc["2026-02-10 03:00"] *= 4
    df = pd.DataFrame({"ts": idx, "site": "S", "meter_id": "M", "kwh": kwh.values})
    found = analytics.detect_anomalies(df)
    assert any(a["kind"] == "interval_peak" and a["ts"].startswith("2026-02-10 03") for a in found)
