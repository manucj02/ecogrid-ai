"""Report data assembly (from stored records only) plus CSV/PDF export."""
import io, json, datetime as dt
import pandas as pd
from . import db, tasks, energy, config, agents


def period_bounds(kind, ref=None):
    ref = dt.date.fromisoformat(ref or db.today())
    start = ref if kind == "daily" else ref - dt.timedelta(days=6)
    return start.isoformat(), ref.isoformat()


def agency_data(kind="daily", ref=None):
    """Everything the daily/weekly report and email contain, read from the database."""
    start, end = period_bounds(kind, ref)
    allt = tasks.all_tasks()
    in_period = lambda x: (x["created_at"][:10] >= start and x["created_at"][:10] <= end) or (x["completed_at"] and start <= x["completed_at"][:10] <= end)
    completed = [t for t in allt if t["status"] == "Completed" and t["completed_at"] and start <= t["completed_at"][:10] <= end]
    ds = energy.active_dataset()
    df = energy.load(ds["id"]) if ds else pd.DataFrame()
    eperiod = df[(df["ts"] >= pd.Timestamp(start)) & (df["ts"] < pd.Timestamp(end) + pd.Timedelta(days=1))] if not df.empty else df
    data = dict(kind=kind, start=start, end=end, generated=db.now(),
                completed=completed, in_progress=[t for t in allt if t["status"] == "In Progress"], queued=[t for t in allt if t["status"] == "Queued"],
                blocked=[t for t in allt if t["status"] == "Blocked"], created_in_period=[t for t in allt if in_period(t)], kpis=tasks.kpis(allt),
                dataset=ds, energy_all=energy.summary(df) if not df.empty else {}, energy_period=energy.summary(eperiod) if not eperiod.empty else {})
    ds_id = ds["id"] if ds else None
    data["anomalies"] = db.q("SELECT * FROM energy_anomalies WHERE dataset_id=? ORDER BY CASE severity WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 ELSE 2 END, ts DESC LIMIT 20", (ds_id,)) if ds_id else []
    data["recommendations"] = db.q("SELECT * FROM recommendations WHERE dataset_id=? ORDER BY priority_rank", (ds_id,)) if ds_id else []
    data["savings_kwh"] = sum(r["est_kwh_saving"] or 0 for r in data["recommendations"])
    data["savings_eur"] = sum(r["est_eur_saving"] or 0 for r in data["recommendations"])
    data["waste_kwh"] = sum(a["wasted_kwh"] or 0 for a in db.q("SELECT wasted_kwh FROM energy_anomalies WHERE dataset_id=?", (ds_id,))) if ds_id else 0
    return data


def _t(t): return f"{t['id']} [{t['agent']}] {t['title']}"


def render_markdown(d):
    k = d["kind"]; e = d["energy_period"] or {}; ea = d["energy_all"] or {}
    L = [f"# EcoGrid AI {k.title()} Agency Report", f"Period {d['start']} to {d['end']} - generated {d['generated']}",
         "", "## Task summary",
         f"- Completed in period: **{len(d['completed'])}**", f"- In progress now: **{len(d['in_progress'])}**", f"- Queued: **{len(d['queued'])}**", f"- Blocked: **{len(d['blocked'])}**"]
    if d["completed"]: L += ["", "### Completed"] + [f"- {_t(t)} (done {t['completed_at'][11:16]})" for t in d["completed"]]
    if d["in_progress"]: L += ["", "### In progress"] + [f"- {_t(t)}" for t in d["in_progress"]]
    if d["queued"]: L += ["", "### Queued"] + [f"- {_t(t)}" for t in d["queued"]]
    if d["blocked"]: L += ["", "### Blocked"] + [f"- {_t(t)} - reason: {t['blocked_reason']}" for t in d["blocked"]]
    L += ["", "## Employee KPIs"]
    for a, v in d["kpis"].items():
        L.append(f"- **{a}**: completed {v['completed']}, in progress {v['in_progress']}, queued {v['queued']}, blocked {v['blocked']}, overdue {v['overdue']}, avg completion {v['avg_seconds'] if v['avg_seconds'] is not None else 'n/a'} s")
    L += ["", "## Energy (computed from stored readings)"]
    if not ea:
        L.append("No energy dataset uploaded - no energy figures available.")
    else:
        if d["dataset"] and d["dataset"]["is_synthetic"]: L.append("**NOTE: the active dataset is SYNTHETIC demo data, not real business consumption.**")
        L += [f"- Dataset: {d['dataset']['name']} ({ea['start']} to {ea['end']})", f"- Period consumption: {e.get('total_kwh', 0):,.1f} kWh (no readings in this period)" if not e else f"- Period consumption: {e['total_kwh']:,.1f} kWh",
              f"- Period electricity cost: {e.get('cost_eur', 0):,.2f} EUR", f"- Period carbon (estimated): {e.get('kg_co2e', 0):,.1f} kg CO2e",
              f"- Whole dataset: {ea['total_kwh']:,.1f} kWh, {ea['cost_eur']:,.2f} EUR, {ea['kg_co2e']:,.1f} kg CO2e"]
        L += ["", "### Detected anomalies (top)"] + ([f"- [{a['severity']}] {a['site']} {a['ts']}: {a['detail']}" for a in d["anomalies"][:8]] or ["- None recorded (run SENTINEL)."])
        L += ["", "### Estimated savings (OPTIMA, estimates requiring approval)", f"- {d['savings_kwh']:,.1f} kWh / {d['savings_eur']:,.2f} EUR over the dataset period" if d["recommendations"] else "- No recommendations generated yet (run OPTIMA)."]
        L += ["", "### Important recommendations"] + ([f"- #{r['priority_rank']} {r['title']} (~{r['est_kwh_saving']:,.0f} kWh)" for r in d["recommendations"][:5]] or ["- None yet."])
    return "\n".join(L)


def atlas_period_report(task, kind):
    d = agency_data(kind)
    md = render_markdown(d)
    db.ex("DELETE FROM reports WHERE kind=? AND period_key=?", (kind, d["end"]))
    slim = {k: v for k, v in d.items() if k in ("kind", "start", "end", "kpis", "savings_kwh", "savings_eur", "waste_kwh")}
    db.ex("INSERT INTO reports(task_id,kind,period_key,title,body_md,data_json,created_at,dataset_id) VALUES(?,?,?,?,?,?,?,?)",
          (task["id"], kind, d["end"], f"{kind.title()} agency report {d['end']}", md, db.j(slim), db.now(), (d["dataset"] or {}).get("id")))
    agents.save_output(task, f"{kind}_report", f"{kind.title()} report {d['start']}..{d['end']}: {len(d['completed'])} completed, {len(d['blocked'])} blocked.", dict(report_md=md, kpis=dict(completed=len(d["completed"]), blocked=len(d["blocked"]))))
    return f"{kind.title()} agency report generated ({len(d['completed'])} completed, {len(d['in_progress'])} in progress, {len(d['queued'])} queued, {len(d['blocked'])} blocked)."


def employee_report_df():
    rows = []
    for a, v in tasks.kpis().items():
        o = agents.latest_output(a)
        rows.append(dict(employee=a, role=config.ROLES[a], completed=v["completed"], pending=v["queued"] + v["in_progress"], blocked=v["blocked"], overdue=v["overdue"],
                         completed_today=v["completed_today"], avg_completion_seconds=v["avg_seconds"], completion_rate_pct=v["completion_rate_pct"],
                         latest_kpis=json.dumps(o["payload"].get("kpis", {})) if o else ""))
    return pd.DataFrame(rows)


def report_csv(kind, rep=None):
    if kind == "employees":
        return employee_report_df().to_csv(index=False)
    if kind == "tasks":
        return pd.DataFrame(tasks.all_tasks()).to_csv(index=False)
    ds = energy.active_dataset()
    if not ds: return "No dataset\n"
    if kind == "daily_energy": return energy.daily(energy.load(ds["id"]), by_site=True).to_csv(index=False)
    if kind == "anomalies": return pd.DataFrame(db.q("SELECT * FROM energy_anomalies WHERE dataset_id=?", (ds["id"],))).to_csv(index=False)
    if kind == "forecast": return pd.DataFrame(db.q("SELECT * FROM energy_forecasts WHERE dataset_id=?", (ds["id"],))).to_csv(index=False)
    if kind == "recommendations": return pd.DataFrame(db.q("SELECT * FROM recommendations WHERE dataset_id=?", (ds["id"],))).to_csv(index=False)
    if kind == "carbon": return pd.DataFrame(db.q("SELECT * FROM carbon_calcs WHERE dataset_id=?", (ds["id"],))).to_csv(index=False)
    return "unknown report\n"


def markdown_to_pdf(title, md, charts=()):
    """Render markdown-ish report text (and optional matplotlib figures) to PDF bytes with reportlab."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
    from xml.sax.saxutils import escape
    buf = io.BytesIO(); st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Heading1"], textColor=colors.HexColor("#0b3d2e")); h2 = ParagraphStyle("h2", parent=st["Heading2"], textColor=colors.HexColor("#0f6b4f"))
    body = ParagraphStyle("b", parent=st["BodyText"], fontSize=9.5, leading=13)
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=title)
    flow = []
    import re
    def fmt(s): return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(s))
    for line in md.splitlines():
        if line.startswith("# "): flow.append(Paragraph(fmt(line[2:]), h1))
        elif line.startswith("## "): flow.append(Paragraph(fmt(line[3:]), h2))
        elif line.startswith("### "): flow.append(Paragraph("<b>" + fmt(line[4:]) + "</b>", body))
        elif line.startswith("- "): flow.append(Paragraph("&bull; " + fmt(line[2:]), body))
        elif line.strip(): flow.append(Paragraph(fmt(line.strip("_")), body))
        else: flow.append(Spacer(1, 4))
    for png in charts:
        flow.append(Image(io.BytesIO(png), width=16 * cm, height=7 * cm))
    doc.build(flow)
    return buf.getvalue()


def chart_png(x, y, title, ylabel):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 3.4)); ax.plot(x, y, color="#0f6b4f"); ax.set_title(title); ax.set_ylabel(ylabel); ax.grid(alpha=.3)
    fig.autofmt_xdate(); b = io.BytesIO(); fig.tight_layout(); fig.savefig(b, format="png", dpi=130); plt.close(fig)
    return b.getvalue()


def report_pdf(kind):
    """Stored report (by kind) -> PDF with a consumption chart where data exists."""
    r = db.q1("SELECT * FROM reports WHERE kind=? ORDER BY id DESC LIMIT 1", (kind,))
    if not r: return None
    charts = []
    ds = energy.active_dataset()
    if ds and kind in ("management", "consumption", "daily", "weekly"):
        d = energy.daily(energy.load(ds["id"])).tail(60)
        if len(d): charts.append(chart_png(d["date"], d["kwh"], "Daily energy consumption (kWh)", "kWh"))
    return markdown_to_pdf(r["title"], r["body_md"], charts)
