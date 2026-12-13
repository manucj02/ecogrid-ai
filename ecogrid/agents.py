"""The eight EcoGrid AI employees. Each executor returns (summary, payload) and persists domain records.

All numerical results are computed here with pandas/numpy/scikit-learn. The LLM (llm.py) is only used
for optional narrative text and is never the source of a figure.
"""
import re, datetime as dt
import numpy as np, pandas as pd
from . import db, energy, analytics, llm, tasks, config
from .tasks import NoDataBlock

NO_DATA = "No energy data uploaded yet. Upload a CSV/Excel dataset on the Energy Data page; this task re-queues automatically."


def save_output(task, kind, summary, payload):
    db.ex("INSERT INTO outputs(task_id,agent,kind,summary,payload,created_at,dataset_id) VALUES(?,?,?,?,?,?,?)",
          (task["id"], task["agent"], kind, summary, db.j(payload), db.now(), task.get("dataset_id")))


def latest_output(agent, kind=None, dataset_id=None):
    sql, args = "SELECT * FROM outputs WHERE agent=?", [agent]
    if kind: sql += " AND kind=?"; args.append(kind)
    if dataset_id: sql += " AND dataset_id=?"; args.append(dataset_id)
    r = db.q1(sql + " ORDER BY id DESC LIMIT 1", args)
    if r:
        r["payload"] = __import__("json").loads(r["payload"])
    return r


def _load(task):
    df = energy.load(task.get("dataset_id"))
    if df.empty:
        raise NoDataBlock(NO_DATA)
    return df


def _daily_total(df):
    s = df.groupby(df["ts"].dt.normalize())["kwh"].sum()
    s.index = pd.DatetimeIndex(s.index)
    return s


# ------------------------------------------------------------------ PULSE
def run_pulse(task):
    df = _load(task)
    s = energy.summary(df)
    d = energy.daily(df)
    ds = df.copy(); ds["week"] = ds["ts"].dt.strftime("%G-W%V"); ds["month"] = ds["ts"].dt.strftime("%Y-%m"); ds["hour"] = ds["ts"].dt.hour
    weekly = ds.groupby("week")["kwh"].sum().round(2).to_dict()
    monthly = ds.groupby("month")["kwh"].sum().round(2).to_dict()
    by_site = ds.groupby("site")["kwh"].sum().round(2).to_dict()
    by_hour = ds.groupby("hour")["kwh"].mean().round(3).to_dict()
    top_days = d.nlargest(5, "kwh")[["date", "kwh"]].round(2).to_dict("records")
    peak_hours = sorted(by_hour, key=by_hour.get, reverse=True)[:3]
    last30 = d.tail(30)["kwh"].sum(); prev30 = d.iloc[-60:-30]["kwh"].sum() if len(d) >= 60 else None
    cmp = None if prev30 in (None, 0) else {"last_30d_kwh": round(last30, 2), "previous_30d_kwh": round(prev30, 2), "change_pct": round((last30 - prev30) / prev30 * 100, 2)}
    payload = dict(summary=s, weekly_kwh=weekly, monthly_kwh=monthly, by_site_kwh=by_site, avg_kwh_by_hour=by_hour, top_5_days=top_days,
                   peak_hours_of_day=peak_hours, comparison_last30_vs_prev30=cmp, daily=d.round(3).to_dict("records"),
                   kpis=dict(records_processed=s["records"], total_kwh=round(s["total_kwh"], 2), data_completeness_pct=s["completeness_pct"]),
                   validated_dataset_id=task.get("dataset_id"))
    summ = (f"Analysed {s['records']:,} records from {len(s['sites'])} site(s), {s['start']} to {s['end']}. Total {s['total_kwh']:,.1f} kWh, "
            f"average {s['avg_daily_kwh']:,.1f} kWh/day, maximum day {s['max_daily_kwh']:,.1f} kWh on {s['max_daily_date']}, "
            f"peak interval {s['peak_interval_kwh']:,.1f} kWh at {s['peak_interval_ts']}. Peak hours of day: {', '.join(f'{h:02d}:00' for h in peak_hours)}. "
            f"Data completeness {s['completeness_pct']}%." + (f" Last 30 days vs previous 30: {cmp['change_pct']:+.1f}%." if cmp else ""))
    save_output(task, "energy_analysis", summ, payload)
    return summ


# ------------------------------------------------------------------ SENTINEL
def run_sentinel(task):
    df = _load(task)
    found = analytics.detect_anomalies(df)
    with db.tx() as c:
        c.execute("DELETE FROM energy_anomalies WHERE dataset_id=?", (task.get("dataset_id"),))
        c.executemany("INSERT INTO energy_anomalies(task_id,dataset_id,site,ts,kind,severity,observed_kwh,expected_kwh,wasted_kwh,score,detail,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(task["id"], task.get("dataset_id"), a["site"], a["ts"], a["kind"], a["severity"], a["observed_kwh"], a["expected_kwh"], a["wasted_kwh"], a["score"], a["detail"], db.now()) for a in found])
    sev = pd.Series([a["severity"] for a in found]).value_counts().to_dict() if found else {}
    waste = round(sum(a["wasted_kwh"] for a in found), 2)
    payload = dict(anomalies=found, by_severity=sev, kpis=dict(anomalies_detected=len(found), records_evaluated=int(len(df)), estimated_wasted_kwh=waste),
                   method="Robust z-score (median/MAD) vs same-weekday and same-hour medians; night-baseload ratio. Estimates, not metered waste.")
    summ = (f"Evaluated {len(df):,} records; detected {len(found)} anomalies ({', '.join(f'{k}: {v}' for k, v in sev.items()) or 'none'}). "
            f"Estimated wasted energy {waste:,.1f} kWh (statistical estimate vs expected load, not a measured value).")
    save_output(task, "anomaly_report", summ, payload)
    return summ


# ------------------------------------------------------------------ ORACLE
def run_oracle(task):
    df = _load(task)
    total = _daily_total(df)
    if len(total) < 14:
        raise NoDataBlock(f"No energy data of sufficient length: only {len(total)} day(s) of history; at least 14 days are needed to forecast (28 to validate).")
    res = analytics.forecast_series(total)
    with db.tx() as c:
        c.execute("DELETE FROM energy_forecasts WHERE dataset_id=?", (task.get("dataset_id"),))
        for h in (7, 30):
            for f in res[f"forecast_{h}d"]:
                c.execute("INSERT INTO energy_forecasts(task_id,dataset_id,site,horizon_days,target_date,predicted_kwh,model,mae,rmse,validated,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                              (task["id"], task.get("dataset_id"), "ALL", h, f["date"], f["kwh"], res["model"], res.get("mae"), res.get("rmse"), int(res["validated"]), db.now()))
    hist = [{"date": i.strftime("%Y-%m-%d"), "kwh": round(float(v), 2)} for i, v in total.tail(60).items()]
    payload = dict(res, history_tail=hist, kpis=dict(mae=res.get("mae"), rmse=res.get("rmse"), forecast_7d_kwh=res["forecast_7d_total_kwh"], forecast_30d_kwh=res["forecast_30d_total_kwh"],
                                                   accuracy_pct=(round(100 - res["mape"], 1) if res.get("mape") is not None else None)))
    summ = (f"Model {res['model']} on {res['days_history']} days of history. 7-day forecast {res['forecast_7d_total_kwh']:,.1f} kWh, 30-day {res['forecast_30d_total_kwh']:,.1f} kWh. "
            + (f"Validated walk-forward: MAE {res['mae']:.1f} kWh, RMSE {res['rmse']:.1f} kWh, MAPE {res['mape']:.1f}%. " if res["validated"] else "NOT validated (insufficient history). ")
            + f"Expected peak days: {', '.join(res['expected_peak_days'])}. " + " ".join(res["limitations"]))
    save_output(task, "forecast", summ, payload)
    return summ


# ------------------------------------------------------------------ ECONOVA
def _investment_from_text(text):
    m = re.search(r"(?:investment|invest|capex|cost of)\D{0,15}(?:€|eur\s*)?\s*([0-9][0-9\s,\.]*)\s*(?:€|eur)?", text, re.I) or re.search(r"€\s*([0-9][0-9,\.]*)", text)
    if not m: return None
    try: return float(m.group(1).replace(",", "").replace(" ", "").rstrip("."))
    except ValueError: return None


def run_econova(task):
    df = _load(task)
    priced = df.dropna(subset=["tariff"])
    if priced.empty:
        raise NoDataBlock("No energy data with electricity tariffs: add a tariff_eur_per_kwh column (or set a default tariff) to calculate costs.")
    total_cost = energy.cost_eur(df); kwh_priced = float(priced["kwh"].sum())
    avg_tariff = total_cost / kwh_priced
    p = priced.copy(); p["month"] = p["ts"].dt.strftime("%Y-%m"); p["cost"] = p["kwh"] * p["tariff"]; p["hour"] = p["ts"].dt.hour
    by_site = p.groupby("site")["cost"].sum().round(2).to_dict(); by_month = p.groupby("month")["cost"].sum().round(2).to_dict()
    days = max(1, p["ts"].dt.normalize().nunique())
    # tariff structure
    tar_by_hour = p.groupby("hour").apply(lambda g: g["cost"].sum() / g["kwh"].sum() if g["kwh"].sum() else np.nan, include_groups=False)
    hi, lo = tar_by_hour.max(), tar_by_hour.min()
    scenarios = []
    save10_kwh = energy.energy_savings(kwh_priced, kwh_priced * 0.9)
    scenarios.append(dict(name="Scenario A (HYPOTHETICAL): 10% consumption reduction", saved_kwh=round(save10_kwh, 2), saved_eur=round(energy.financial_savings(save10_kwh, avg_tariff), 2),
                          savings_pct=round(energy.savings_pct(kwh_priced, save10_kwh), 2), assumption="Uniform 10% reduction; illustrative only, not a verified saving."))
    if hi - lo > 0.005:
        peak_hours = tar_by_hour[tar_by_hour > (hi + lo) / 2].index
        peak = p[p["hour"].isin(peak_hours)]; shifted = 0.15 * float(peak["kwh"].sum())
        eur = shifted * (peak["cost"].sum() / peak["kwh"].sum() - p[~p["hour"].isin(peak_hours)]["cost"].sum() / p[~p["hour"].isin(peak_hours)]["kwh"].sum())
        scenarios.append(dict(name="Scenario B (HYPOTHETICAL): shift 15% of high-tariff-hour load to low-tariff hours", saved_kwh=0.0, saved_eur=round(eur, 2),
                              savings_pct=round(100 * eur / total_cost, 2), assumption=f"Observed tariff range {lo:.3f}-{hi:.3f} EUR/kWh; requires operational flexibility to move load."))
    else:
        scenarios.append(dict(name="Tariff comparison", saved_kwh=0, saved_eur=0, savings_pct=0, assumption="Tariff is flat in the data; no time-of-use comparison possible."))
    annual = {s["name"]: s["saved_eur"] * 365 / days for s in scenarios}
    inv = _investment_from_text(task["title"] + " " + task["description"])
    payback = None
    if inv:
        best = max(annual.values())
        payback = energy.payback_years(inv, best)
    # forecast expenditure
    fc = analytics.forecast_series(_daily_total(df), horizons=(30,))
    last30_tariff = p[p["ts"] >= p["ts"].max() - pd.Timedelta(days=30)]
    t30 = float((last30_tariff["kwh"] * last30_tariff["tariff"]).sum() / last30_tariff["kwh"].sum())
    cost_fc = round(fc["forecast_30d_total_kwh"] * t30, 2) if fc.get("model") else None
    payload = dict(total_cost_eur=round(total_cost, 2), avg_tariff_eur_per_kwh=round(avg_tariff, 4), cost_by_site=by_site, cost_by_month=by_month,
                   tariff_by_hour={int(k): round(float(v), 4) for k, v in tar_by_hour.items()}, scenarios=scenarios,
                   annualised_saving_eur={k: round(v, 2) for k, v in annual.items()}, investment_eur=inv, payback_years=None if payback is None else round(payback, 2),
                   forecast_30d_cost_eur=cost_fc, tariff_coverage_pct=round(100 * len(priced) / len(df), 1),
                   kpis=dict(total_energy_expenses_eur=round(total_cost, 2), estimated_savings_eur=scenarios[0]["saved_eur"] if scenarios else 0,
                             savings_pct=scenarios[0]["savings_pct"], payback_years=None if payback is None else round(payback, 2)),
                   notes=["All scenarios are hypothetical estimates.", "Payback requires an investment amount in the task text (e.g. 'investment 12000 EUR')." if inv is None else f"Payback uses investment {inv:,.0f} EUR and the best annualised scenario saving."])
    summ = (f"Electricity cost {total_cost:,.2f} EUR over {days} days (avg tariff {avg_tariff:.4f} EUR/kWh, coverage {payload['tariff_coverage_pct']}%). "
            + "; ".join(f"{s['name']}: {s['saved_eur']:,.2f} EUR ({s['savings_pct']:.1f}%)" for s in scenarios)
            + (f". Next-30-day cost forecast ~{cost_fc:,.2f} EUR." if cost_fc else ".")
            + (f" Payback {payback:.1f} years on {inv:,.0f} EUR (hypothetical)." if payback else " Payback not calculated (no investment amount supplied)."))
    save_output(task, "cost_report", summ, payload)
    return summ


# ------------------------------------------------------------------ CARBON
def run_carbon(task):
    df = _load(task)
    e = df.dropna(subset=["emission_factor"])
    if e.empty:
        raise NoDataBlock("No energy data with emission factors: add emission_factor_kg_per_kwh and factor_source columns, citing a legitimate source, location and year.")
    e = e.copy(); e["kg"] = e["kwh"] * e["emission_factor"]; e["month"] = e["ts"].dt.strftime("%Y-%m")
    total_kg = float(e["kg"].sum()); kwh_f = float(e["kwh"].sum())
    with db.tx() as c:
        c.execute("DELETE FROM carbon_calcs WHERE dataset_id=?", (task.get("dataset_id"),))
        for (site, month, src), g in e.groupby(["site", "month", "factor_source"]):
            c.execute("INSERT INTO carbon_calcs(task_id,dataset_id,site,period,kwh,kg_co2e,factor_kg_per_kwh,factor_source,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                      (task["id"], task.get("dataset_id"), site, month, float(g["kwh"].sum()), float(g["kg"].sum()), float(g["kg"].sum() / g["kwh"].sum()), src or "NOT STATED", db.now()))
    monthly = e.groupby("month")["kg"].sum().round(2); mi = (e.groupby("month")["kg"].sum() / e.groupby("month")["kwh"].sum()).round(4)
    trend = None
    if len(monthly) >= 2 and monthly.iloc[-2] > 0:
        trend = round((monthly.iloc[-1] - monthly.iloc[-2]) / monthly.iloc[-2] * 100, 2)
    sources = sorted({s or "NOT STATED" for s in e["factor_source"]})
    rec = latest_output("OPTIMA", "recommendations", task.get("dataset_id"))
    if rec:
        red = sum(x.get("est_kwh_saving", 0) for x in rec["payload"]["recommendations"]) * (total_kg / kwh_f)
        red_basis = f"OPTIMA recommendations (task {rec['task_id']}), estimated"
    else:
        red = 0.1 * total_kg; red_basis = "HYPOTHETICAL 10% consumption reduction (no OPTIMA result yet)"
    target = db.setting("carbon_target_reduction_pct", "")
    payload = dict(total_kg_co2e=round(total_kg, 2), intensity_kg_per_kwh=round(total_kg / kwh_f, 4), by_site={k: round(v, 2) for k, v in e.groupby("site")["kg"].sum().items()},
                   monthly_kg_co2e=monthly.to_dict(), monthly_intensity=mi.to_dict(), month_over_month_change_pct=trend, factor_sources=sources,
                   factor_coverage_pct=round(100 * len(e) / len(df), 1), potential_reduction_kg=round(red, 2), potential_reduction_basis=red_basis,
                   target_reduction_pct=target or None, factor_units="kg CO2e per kWh",
                   kpis=dict(total_kg_co2e=round(total_kg, 2), emission_intensity=round(total_kg / kwh_f, 4), estimated_reduction_kg=round(red, 2)))
    summ = (f"Estimated {total_kg:,.1f} kg CO2e from {kwh_f:,.0f} kWh (intensity {total_kg / kwh_f:.4f} kg CO2e/kWh; factor coverage {payload['factor_coverage_pct']}%). "
            f"Emission-factor source(s): {'; '.join(sources)}. Potential reduction {red:,.1f} kg CO2e [{red_basis}]."
            + (f" Month-over-month change {trend:+.1f}%." if trend is not None else "") + (f" Target: {target}% reduction (tracked against baseline)." if target else " No sustainability target configured."))
    save_output(task, "carbon_report", summ, payload)
    return summ


# ------------------------------------------------------------------ OPTIMA
def build_recommendations(df, anomalies):
    """Transparent rule-based savings estimates. Period = the dataset span; annualised value shown separately."""
    recs = []
    avg_t = energy.cost_eur(df) / float(df.dropna(subset=["tariff"])["kwh"].sum()) if df["tariff"].notna().any() else None
    days = max(1, df["ts"].dt.normalize().nunique())
    total = energy.total_kwh(df)
    anom_ts = set()
    for a in anomalies:
        if a["kind"] == "interval_peak": anom_ts.add((a["site"], a["ts"]))
    waste_anom = sum(a["wasted_kwh"] for a in anomalies if a["kind"] in ("daily_deviation", "interval_peak"))
    if waste_anom > 0:
        recs.append(dict(title="Investigate and eliminate recurring abnormal-load events", category="Operations", est_kwh_saving=0.5 * waste_anom,
                         assumptions=f"Detected excess load totals {waste_anom:,.0f} kWh; assume 50% is avoidable once root causes (faulty controls, equipment left running) are fixed.",
                         detail="Review SENTINEL's anomaly list, check equipment schedules at those timestamps, add alerts."))
    night = [a for a in anomalies if a["kind"] == "high_night_baseload"]
    for a in night:
        recs.append(dict(title=f"Reduce night-time baseload at {a['site']}", category="Scheduling", est_kwh_saving=0.5 * a["wasted_kwh"],
                         assumptions="Night load above 40% of daytime load treated as excess (reference assumption); 50% of that excess is assumed recoverable via switch-off schedules.",
                         detail="Introduce automatic shutdown schedules for HVAC, lighting and non-critical equipment outside operating hours (human approval required before any equipment change)."))
    hourly = df.groupby("ts")["kwh"].sum()
    if len(hourly) > 100:
        thr = hourly.quantile(0.95); top = hourly[hourly >= thr]
        top = top[[not any(str(i)[:16] == a_ts[1][:16] for a_ts in anom_ts) for i in top.index]]
        pk = float(top.sum()) * 0.05
        if pk > 0:
            recs.append(dict(title="Peak-load shaving: stagger start-up of large loads", category="Demand management", est_kwh_saving=pk,
                             assumptions="Top 5% load intervals reduced by 5% through staggering/set-point optimisation (assumption). Anomaly intervals excluded to avoid double counting.",
                             detail="Stagger compressors/HVAC/charging; evaluate demand-response or battery storage after a site survey."))
    dow = df.assign(wk=df["ts"].dt.dayofweek >= 5).groupby("wk")["kwh"].sum()
    d_cnt = df.assign(wk=df["ts"].dt.dayofweek >= 5).groupby("wk")["ts"].apply(lambda s: s.dt.normalize().nunique())
    if len(dow) == 2 and d_cnt[True] and d_cnt[False]:
        ratio = (dow[True] / d_cnt[True]) / (dow[False] / d_cnt[False])
        if ratio >= 0.85:
            sav = 0.1 * (dow[True])
            recs.append(dict(title="Weekend set-back: weekend load is close to weekday load", category="Scheduling", est_kwh_saving=sav,
                             assumptions=f"Weekend/weekday daily load ratio {ratio:.2f}; assume 10% of weekend consumption removable by set-back schedules.",
                             detail="Check which loads must run at weekends; apply set-back temperatures and lighting schedules."))
    for r in recs:
        r["est_eur_saving"] = round(r["est_kwh_saving"] * avg_t, 2) if avg_t else None
        r["est_kwh_saving"] = round(r["est_kwh_saving"], 2)
        r["annualised_kwh"] = round(r["est_kwh_saving"] * 365 / days, 1)
    recs.sort(key=lambda r: -(r["est_eur_saving"] or r["est_kwh_saving"]))
    for i, r in enumerate(recs, 1): r["priority_rank"] = i
    return recs, days, total


def run_optima(task):
    df = _load(task)
    s_out = latest_output("SENTINEL", "anomaly_report", task.get("dataset_id"))
    anomalies = s_out["payload"]["anomalies"] if s_out else analytics.detect_anomalies(df)
    recs, days, total = build_recommendations(df, anomalies)
    with db.tx() as c:
        c.execute("DELETE FROM recommendations WHERE dataset_id=?", (task.get("dataset_id"),))
        for r in recs:
            c.execute("INSERT INTO recommendations(task_id,dataset_id,title,category,detail,est_kwh_saving,est_eur_saving,assumptions,priority_rank,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (task["id"], task.get("dataset_id"), r["title"], r["category"], r["detail"], r["est_kwh_saving"], r["est_eur_saving"], r["assumptions"], r["priority_rank"], db.now()))
    kwh = round(sum(r["est_kwh_saving"] for r in recs), 2); eur = round(sum(r["est_eur_saving"] or 0 for r in recs), 2)
    upstream = {k: (latest_output(a, kind, task.get("dataset_id")) or {}).get("task_id") for k, (a, kind) in
                {"SENTINEL": ("SENTINEL", "anomaly_report"), "ECONOVA": ("ECONOVA", "cost_report"), "ORACLE": ("ORACLE", "forecast")}.items()}
    base = (f"{len(recs)} recommendation(s); estimated potential saving {kwh:,.1f} kWh ({energy.savings_pct(total, kwh):.1f}% of {total:,.0f} kWh) and {eur:,.2f} EUR over the {days}-day dataset "
            f"(annualised ~{kwh * 365 / days:,.0f} kWh). All values are ESTIMATES based on stated assumptions; every action requires human approval.")
    narr, used = llm.try_complete("Write a short, practical action-plan narrative (max 150 words) for the Boss from these recommendations. Use only these facts:\n" + db.j(recs), base)
    payload = dict(recommendations=recs, period_days=days, upstream_tasks=upstream, narrative=narr if used else "", llm_used=used,
                   kpis=dict(recommendations_generated=len(recs), potential_kwh_savings=kwh, potential_eur_savings=eur, improvement_opportunities=len({r['category'] for r in recs})),
                   approval_notice="OPTIMA only recommends. No equipment is controlled; implementing any item needs human approval.")
    save_output(task, "recommendations", base, payload)
    return base


# ------------------------------------------------------------------ VISION
REPORT_KINDS = {"consumption": ("PULSE", "energy_analysis", "Consumption analysis"), "waste": ("SENTINEL", "anomaly_report", "Energy waste report"),
                "forecast": ("ORACLE", "forecast", "Demand forecast report"), "cost": ("ECONOVA", "cost_report", "Cost optimization report"),
                "carbon": ("CARBON", "carbon_report", "Carbon footprint report"), "efficiency": ("OPTIMA", "recommendations", "Energy efficiency recommendations")}


def run_vision(task):
    df = _load(task)
    ds = task.get("dataset_id")
    parts, missing, kp = [], [], {}
    for key, (agent, kind, title) in REPORT_KINDS.items():
        o = latest_output(agent, kind, ds)
        if not o:
            missing.append(f"{title} ({agent} output not available)"); continue
        parts.append((key, title, o))
        kp[agent] = o["payload"].get("kpis", {})
        body = f"# {title}\n\nSource: task {o['task_id']} ({agent}), generated {o['created_at']}.\n\n{o['summary']}\n"
        db.ex("DELETE FROM reports WHERE kind=? AND period_key=? AND dataset_id=?", (key, db.today(), ds))
        db.ex("INSERT INTO reports(task_id,kind,period_key,title,body_md,data_json,created_at,dataset_id) VALUES(?,?,?,?,?,?,?,?)",
              (task["id"], key, db.today(), title, body, o["payload_raw"] if "payload_raw" in o else db.j(o["payload"]), db.now(), ds))
    s = energy.summary(df)
    period = "monthly" if "month" in (task["title"] + task["description"]).lower() else "weekly" if "week" in (task["title"] + task["description"]).lower() else "management"
    lines = [f"# EcoGrid AI {period.title()} Sustainability & Energy Report", f"Generated {db.now()} (Europe/Riga). Dataset {ds}: {s['start']} to {s['end']}.",
             f"\n## Headline figures (computed)", f"- Energy: **{s['total_kwh']:,.1f} kWh** over {s['days']} days (avg {s['avg_daily_kwh']:,.1f} kWh/day)",
             f"- Electricity cost: **{s['cost_eur']:,.2f} EUR** (tariff coverage {s['tariff_coverage_pct']}%)", f"- Estimated carbon: **{s['kg_co2e']:,.1f} kg CO2e** (factor coverage {s['factor_coverage_pct']}%)"]
    for key, title, o in parts:
        lines += [f"\n## {title}", o["summary"], f"_Source task: {o['task_id']} ({o['agent']})_"]
    if missing:
        lines += ["\n## Data not available", *[f"- {m}" for m in missing]]
    lines.append("\n_Estimates and scenarios are labelled as such. Recommendations require human approval before implementation._")
    body = "\n".join(lines)
    db.ex("DELETE FROM reports WHERE kind='management' AND period_key=? AND dataset_id=?", (db.today(), ds))
    db.ex("INSERT INTO reports(task_id,kind,period_key,title,body_md,data_json,created_at,dataset_id) VALUES(?,?,?,?,?,?,?,?)",
          (task["id"], "management", db.today(), f"{period.title()} management report", body, db.j({"summary": s, "kpis": kp, "missing": missing}), db.now(), ds))
    payload = dict(report_md=body, kpis=dict(reports_generated=len(parts) + 1, data_completeness_pct=round(100 * len(parts) / len(REPORT_KINDS), 1), sections_missing=len(missing)), missing=missing)
    summ = f"Consolidated report with {len(parts)}/{len(REPORT_KINDS)} sections from stored employee outputs" + (f"; missing: {'; '.join(missing)}" if missing else "") + "."
    save_output(task, "management_report", summ, payload)
    return summ
