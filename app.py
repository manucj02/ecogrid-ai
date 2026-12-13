"""EcoGrid AI - Boss Command Center (Streamlit)."""
import io, json, datetime as dt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ecogrid import db, auth, agency, tasks, energy, synthetic, chat, reports, sheets, mailer, llm, config, agents

st.set_page_config(page_title="EcoGrid AI | Boss Command Center", page_icon="⚡", layout="wide")
GREEN, DARK = "#10b981", "#0b3d2e"
st.markdown(f"""<style>
.block-container{{padding-top:1.4rem}}
.kpi{{background:linear-gradient(135deg,#16231c,#0b3d2e55);border:1px solid #1f3a2d;border-radius:14px;padding:14px 16px;margin-bottom:10px}}
.kpi .l{{color:#9fb5a8;font-size:.78rem;text-transform:uppercase;letter-spacing:.06em}} .kpi .v{{font-size:1.65rem;font-weight:700;color:#fff}} .kpi .s{{color:#7fd8b2;font-size:.75rem}}
.card{{background:#16231c;border:1px solid #1f3a2d;border-radius:14px;padding:16px;margin-bottom:12px}}
.badge{{display:inline-block;padding:2px 10px;border-radius:99px;font-size:.72rem;font-weight:600}}
.b-Queued{{background:#374151;color:#e5e7eb}} .b-In\\ Progress{{background:#1d4ed8;color:#fff}} .b-Blocked{{background:#b91c1c;color:#fff}} .b-Completed{{background:#047857;color:#fff}}
.b-active{{background:#047857;color:#fff}} .b-idle{{background:#374151;color:#d1d5db}}
section[data-testid=stSidebar]{{background:#0b1410}}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def boot():
    db.connect(); auth.bootstrap_boss(); agency.register(); return True


boot()


def kpi(col, label, value, sub=""):
    col.markdown(f"<div class='kpi'><div class='l'>{label}</div><div class='v'>{value}</div><div class='s'>{sub}</div></div>", unsafe_allow_html=True)


def fmt_kpis(d):
    return ", ".join(f"{k.replace('_', ' ')}: {round(v, 2) if isinstance(v, float) else v}" for k, v in (d or {}).items())


def badge(s): return f"<span class='badge b-{s}'>{s}</span>"


# ------------------------------------------------------------------ login
if not st.session_state.get("user"):
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("## ⚡ EcoGrid AI")
        st.caption("AI Energy Management & Sustainability Intelligence · Boss Command Center")
        if not config.env("BOSS_PASSWORD") and not db.q1("SELECT 1 FROM users LIMIT 1"):
            st.error("No Boss account is configured. Set BOSS_USER and BOSS_PASSWORD environment variables and restart.")
        with st.form("login"):
            u = st.text_input("Username"); p = st.text_input("Password", type="password")
            go_ = st.form_submit_button("Sign in", width="stretch")
        if go_:
            user, msg = auth.login(u, p)
            if user:
                st.session_state.user = {"id": user["id"], "username": user["username"]}; st.rerun()
            else:
                st.error(msg)
    st.stop()

user = st.session_state.user
ROLES = config.ROLES
NAV = ["Overview", "Assign Task", "Task Board", "Reports", "AI Chat", "Employees", "Energy Data", "System"]
if "nav" not in st.session_state: st.session_state.nav = "Overview"
with st.sidebar:
    st.markdown("## ⚡ EcoGrid AI")
    st.caption(f"Boss: **{user['username']}**")
    page = st.radio("Navigation", NAV, key="nav", label_visibility="collapsed")
    hb = db.setting("worker_heartbeat")
    alive = bool(hb) and (db.now_dt() - dt.datetime.fromisoformat(hb)).total_seconds() < 60
    st.markdown(f"Worker: {'🟢 running' if alive else '🔴 not responding'}")
    st.caption(f"Sheets: {db.setting('sheet_status', 'not synced yet')[:60]}")
    if st.button("Sign out", width="stretch"):
        st.session_state.clear(); st.rerun()

ds = energy.active_dataset()
if ds and ds["is_synthetic"]:
    st.warning("The active dataset is **SYNTHETIC demo data**, not real business consumption. Upload real meter data on the Energy Data page.")


def goto(page_name, **state):
    st.session_state.update(state); st.session_state.nav = page_name; st.rerun()


# ------------------------------------------------------------------ Overview
if page == "Overview":
    st.title("Overview")

    @st.fragment(run_every=10)
    def overview():
        allt = tasks.all_tasks(); df = energy.load(ds["id"]) if ds else pd.DataFrame()
        s = energy.summary(df) if not df.empty else {}
        recs = db.q("SELECT est_kwh_saving,est_eur_saving FROM recommendations WHERE dataset_id=?", (ds["id"],)) if ds else []
        sav = sum(r["est_kwh_saving"] or 0 for r in recs); sav_e = sum(r["est_eur_saving"] or 0 for r in recs)
        running = sum(t["status"] == "In Progress" for t in allt); active = len({t["agent"] for t in allt if t["status"] == "In Progress"})
        c = st.columns(4)
        kpi(c[0], "Total energy", f"{s['total_kwh']:,.0f} kWh" if s else "—", f"{s['start'][:10]} → {s['end'][:10]}" if s else "No data uploaded")
        kpi(c[1], "Electricity cost", f"€{s['cost_eur']:,.0f}" if s else "—", f"tariff coverage {s['tariff_coverage_pct']}%" if s else "")
        kpi(c[2], "Carbon (estimated)", f"{s['kg_co2e'] / 1000:,.1f} t CO₂e" if s else "—", f"factor coverage {s['factor_coverage_pct']}%" if s else "")
        kpi(c[3], "Saving potential (est.)", f"{sav:,.0f} kWh" if recs else "—", f"≈ €{sav_e:,.0f} · OPTIMA estimate" if recs else "Run an efficiency audit")
        c = st.columns(4)
        kpi(c[0], "Active AI employees", f"{active} / 8", "currently working"); kpi(c[1], "Tasks running", running, f"{sum(t['status'] == 'Queued' for t in allt)} queued")
        kpi(c[2], "Completed tasks", sum(t["status"] == "Completed" for t in allt), f"{sum(t['status'] == 'Completed' and t['completed_at'].startswith(db.today()) for t in allt)} today")
        kpi(c[3], "Blocked tasks", sum(t["status"] == "Blocked" for t in allt), "need attention" if any(t["status"] == "Blocked" for t in allt) else "none")
        if df.empty:
            st.info("No energy data yet. Upload a dataset on **Energy Data** to see consumption, cost and carbon trends. No numbers are invented."); return
        d = energy.daily(df)
        t1, t2, t3 = st.tabs(["Energy (kWh)", "Cost (EUR)", "Carbon (kg CO₂e)"])
        for tab, col, lab in ((t1, "kwh", "kWh"), (t2, "cost_eur", "EUR"), (t3, "kg_co2e", "kg CO₂e")):
            with tab:
                fig = px.area(d, x="date", y=col, labels={col: lab}, color_discrete_sequence=[GREEN]); fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), template="plotly_dark")
                st.plotly_chart(fig, width="stretch")
        l, r = st.columns(2)
        with l:
            st.subheader("Recent activity")
            ev = db.q("SELECT * FROM task_events ORDER BY id DESC LIMIT 12")
            for e in ev: st.caption(f"{e['ts'][5:16].replace('T', ' ')} · **{e['actor']}** · {e['task_id']} {e['event']} {('— ' + e['detail'][:70]) if e['detail'] else ''}")
            if not ev: st.caption("No activity yet.")
        with r:
            st.subheader("Alerts")
            an = db.q("SELECT * FROM energy_anomalies WHERE dataset_id=? AND severity IN ('Critical','High') ORDER BY ts DESC LIMIT 6", (ds["id"],))
            for a in an: st.warning(f"[{a['severity']}] {a['site']} {a['ts']}: {a['detail']}")
            for t in [t for t in allt if t["status"] == "Blocked"][:5]: st.error(f"{t['id']} blocked ({t['agent']}): {t['blocked_reason'][:140]}")
            if not an and not any(t["status"] == "Blocked" for t in allt): st.success("No active alerts.")
    overview()

# ------------------------------------------------------------------ Assign task
elif page == "Assign Task":
    st.title("Assign a task")
    st.caption("Assign to ATLAS for a delegated multi-employee project, or directly to any specialist. Tasks enter the execution queue immediately.")
    pre = st.session_state.pop("assign_to", None)
    dsl = db.q("SELECT id,name,is_synthetic FROM datasets ORDER BY id DESC")
    with st.form("assign"):
        a = st.selectbox("Assigned employee", list(ROLES), index=list(ROLES).index(pre) if pre else 0, format_func=lambda x: f"{x} — {ROLES[x]}")
        title = st.text_input("Task title", max_chars=200); desc = st.text_area("Description", max_chars=5000, placeholder="e.g. Produce a 7-day forecast. For payback, include 'investment 12000 EUR'.")
        c1, c2 = st.columns(2); prio = c1.selectbox("Priority", config.PRIORITIES, index=1); dl = c2.date_input("Deadline", value=dt.date.today() + dt.timedelta(days=1))
        dsel = st.selectbox("Supporting dataset (optional, default = active)", [None] + [d["id"] for d in dsl], format_func=lambda i: "Active dataset" if i is None else next(f"#{d['id']} {d['name']}{' (SYNTHETIC)' if d['is_synthetic'] else ''}" for d in dsl if d["id"] == i))
        ok = st.form_submit_button("Submit task", width="stretch")
    if ok:
        try:
            tid = tasks.create(a, title, desc, prio, dl.isoformat(), assigned_by=f"Boss ({user['username']})", dataset_id=dsel, kind="project" if a == "ATLAS" else "analysis")
            st.success(f"Task {tid} queued for {a}. Track it on the Task Board.")
        except ValueError as e: st.error(str(e))

# ------------------------------------------------------------------ Task board
elif page == "Task Board":
    st.title("Live task board")
    f1, f2, f3, f4 = st.columns(4)
    fa = f1.selectbox("Employee", ["All"] + list(ROLES)); fs = f2.selectbox("Status", ["All"] + config.STATUSES)
    fp = f3.selectbox("Priority", ["All"] + config.PRIORITIES); fd = f4.text_input("Date (YYYY-MM-DD, created)")

    @st.fragment(run_every=5)
    def board():
        rows = [t for t in tasks.all_tasks() if (fa == "All" or t["agent"] == fa) and (fs == "All" or t["status"] == fs) and (fp == "All" or t["priority"] == fp) and t["created_at"].startswith(fd.strip())]
        cnt = {s: sum(t["status"] == s for t in rows) for s in config.STATUSES}
        st.caption(f"{len(rows)} tasks · " + " · ".join(f"{k}: {v}" for k, v in cnt.items()) + f" · refreshed {dt.datetime.now().strftime('%H:%M:%S')}")
        if rows:
            st.dataframe(pd.DataFrame(rows)[["id", "agent", "title", "priority", "status", "created_at", "started_at", "completed_at", "deadline", "blocked_reason", "parent_id"]], width="stretch", hide_index=True, height=300)
        want = st.query_params.get("task")
        for t in rows[:60]:
            with st.expander(f"{t['id']} · {t['agent']} · {t['status']} · {t['title']}", expanded=(want == t["id"])):
                st.markdown(badge(t["status"]), unsafe_allow_html=True)
                st.write(t["description"] or "—")
                st.caption(f"Priority {t['priority']} · assigned by {t['assigned_by']} · created {t['created_at']} · started {t['started_at'] or '—'} · completed {t['completed_at'] or '—'} · deadline {t['deadline'] or '—'} · attempts {t['attempts']}/{t['max_attempts']}")
                dp = tasks.deps(t["id"])
                if dp: st.caption("Depends on: " + ", ".join(dp))
                if t["blocked_reason"]:
                    st.error("Blocked reason: " + t["blocked_reason"])
                    if st.button("Retry task", key="rt" + t["id"]): tasks.reset(t["id"], user["username"]); st.rerun()
                for o in db.q("SELECT * FROM outputs WHERE task_id=? ORDER BY id", (t["id"],)):
                    st.markdown(f"**Output ({o['kind']})**"); st.write(o["summary"])
                    with st.popover("Full output data"): st.json(json.loads(o["payload"]), expanded=False)
                with st.popover("Event history"):
                    for e in tasks.events(t["id"]): st.caption(f"{e['ts']} · {e['actor']} · {e['event']} · {e['detail']}")
    board()

# ------------------------------------------------------------------ Reports
elif page == "Reports":
    st.title("Reports & analytics")
    tabs = st.tabs(["Daily agency", "Weekly agency", "Employee productivity", "Consumption", "Waste", "Forecast", "Cost", "Carbon", "Efficiency", "Monthly / management"])
    def stored(kind, tab_title, gen_agent=None):
        r = db.q1("SELECT * FROM reports WHERE kind=? ORDER BY id DESC LIMIT 1", (kind,))
        if not r:
            st.info(f"No stored {tab_title.lower()} yet. It is created from real employee outputs when the relevant tasks complete.")
        else:
            st.caption(f"Stored report from task {r['task_id']} · generated {r['created_at']}"); st.markdown(r["body_md"])
            pdf = reports.report_pdf(kind)
            c1, c2 = st.columns(2)
            if pdf: c1.download_button("Download PDF", pdf, f"ecogrid_{kind}_report.pdf", "application/pdf", key=f"pdf{kind}")
            c2.download_button("Download Markdown/CSV text", r["body_md"], f"ecogrid_{kind}_report.md", key=f"md{kind}")
    with tabs[0]:
        if st.button("Generate daily agency report now"):
            tasks.create("ATLAS", f"Daily agency report {db.today()} (manual)", "Manual daily report", "High", db.today(), assigned_by=f"Boss ({user['username']})", kind="daily_report", dedupe_key=f"daily-manual:{db.now()}"); st.success("ATLAS queued the report; refresh in a few seconds.")
        stored("daily", "Daily agency report")
    with tabs[1]:
        if st.button("Generate weekly agency report now"):
            tasks.create("ATLAS", f"Weekly agency report {db.today()} (manual)", "Manual weekly report", "Medium", db.today(), assigned_by=f"Boss ({user['username']})", kind="weekly_report", dedupe_key=f"weekly-manual:{db.now()}"); st.success("ATLAS queued the report.")
        stored("weekly", "Weekly agency report")
    with tabs[2]:
        e = reports.employee_report_df(); st.dataframe(e.drop(columns=["latest_kpis"]), width="stretch", hide_index=True)
        fig = px.bar(e.melt(id_vars="employee", value_vars=["completed", "pending", "blocked"]), x="employee", y="value", color="variable", barmode="group", template="plotly_dark", color_discrete_sequence=[GREEN, "#6b7280", "#ef4444"]); st.plotly_chart(fig, width="stretch")
        who = st.selectbox("Employee detail", list(ROLES)); k = tasks.kpis()[who]; o = agents.latest_output(who)
        st.write(f"**{who}** — completed {k['completed']}, pending {k['queued'] + k['in_progress']}, average completion time {k['avg_seconds'] if k['avg_seconds'] is not None else 'n/a'} s")
        st.json(o["payload"].get("kpis", {}) if o else {"info": "no output yet"})
        st.download_button("Download employee report (CSV)", reports.report_csv("employees"), "employee_report.csv", key="csvemp")
    def energy_tab(i, kind, title, chart):
        with tabs[i]:
            stored(kind, title)
            csvk = {"consumption": "daily_energy", "waste": "anomalies", "forecast": "forecast", "cost": "daily_energy", "carbon": "carbon", "efficiency": "recommendations"}[kind]
            st.download_button("Download data (CSV)", reports.report_csv(csvk), f"ecogrid_{csvk}.csv", key="csv" + kind)
            chart()
    def ch_consumption():
        if ds:
            d = energy.daily(energy.load(ds["id"]), by_site=True); st.plotly_chart(px.line(d, x="date", y="kwh", color="site", template="plotly_dark", title="Daily consumption by site"), width="stretch")
    def ch_waste():
        a = pd.DataFrame(db.q("SELECT * FROM energy_anomalies WHERE dataset_id=?", (ds["id"],))) if ds else pd.DataFrame()
        if not a.empty: st.plotly_chart(px.scatter(a, x="ts", y="wasted_kwh", color="severity", size="wasted_kwh", hover_data=["site", "kind"], template="plotly_dark", title="Estimated wasted kWh per anomaly"), width="stretch"); st.dataframe(a[["severity", "site", "ts", "kind", "observed_kwh", "expected_kwh", "wasted_kwh", "detail"]], hide_index=True)
    def ch_forecast():
        f = pd.DataFrame(db.q("SELECT * FROM energy_forecasts WHERE dataset_id=? AND horizon_days=30", (ds["id"],))) if ds else pd.DataFrame()
        if not f.empty:
            hist = energy.daily(energy.load(ds["id"])).tail(60)
            fig = go.Figure(); fig.add_scatter(x=hist["date"], y=hist["kwh"], name="History", line=dict(color=GREEN)); fig.add_scatter(x=f["target_date"], y=f["predicted_kwh"], name=f"Forecast ({f['model'].iloc[0]})", line=dict(color="#f59e0b", dash="dash"))
            fig.update_layout(template="plotly_dark", title="History and 30-day demand forecast (kWh/day)"); st.plotly_chart(fig, width="stretch")
    def ch_cost():
        if ds:
            d = energy.daily(energy.load(ds["id"])); st.plotly_chart(px.bar(d, x="date", y="cost_eur", template="plotly_dark", color_discrete_sequence=[GREEN], title="Daily electricity cost (EUR)"), width="stretch")
    def ch_carbon():
        c = pd.DataFrame(db.q("SELECT period,site,kg_co2e FROM carbon_calcs WHERE dataset_id=?", (ds["id"],))) if ds else pd.DataFrame()
        if not c.empty: st.plotly_chart(px.bar(c.groupby(["period", "site"], as_index=False).sum(), x="period", y="kg_co2e", color="site", template="plotly_dark", title="Estimated CO₂e by month and site"), width="stretch")
    def ch_eff():
        r = pd.DataFrame(db.q("SELECT priority_rank,title,category,est_kwh_saving,est_eur_saving,assumptions,approval_status FROM recommendations WHERE dataset_id=?", (ds["id"],))) if ds else pd.DataFrame()
        if not r.empty: st.dataframe(r, hide_index=True); st.caption("All items are estimates and need human approval before any operational change.")
    for i, (k_, t_, c_) in enumerate([("consumption", "Consumption analysis", ch_consumption), ("waste", "Energy waste report", ch_waste), ("forecast", "Demand forecast report", ch_forecast), ("cost", "Cost optimization report", ch_cost), ("carbon", "Carbon footprint report", ch_carbon), ("efficiency", "Energy efficiency recommendations", ch_eff)], start=3):
        energy_tab(i, k_, t_, c_)
    with tabs[9]:
        if st.button("Ask ATLAS to generate a monthly energy report"):
            tasks.create("ATLAS", f"Monthly energy report {db.today()[:7]}", "Complete monthly energy report with all analyses", "High", "", assigned_by=f"Boss ({user['username']})", kind="project"); st.success("ATLAS queued the monthly project.")
        stored("management", "Monthly / management report")

# ------------------------------------------------------------------ AI chat
elif page == "AI Chat":
    st.title("Chat with your AI employees")
    who = st.session_state.pop("chat_with", None) or st.session_state.get("chat_agent", "ATLAS")
    agent = st.selectbox("Talk to", list(ROLES), index=list(ROLES).index(who), format_func=lambda x: f"{x} — {ROLES[x]}"); st.session_state.chat_agent = agent
    st.caption("Answers come from stored task and energy records. If data is missing, the employee says so. You can also give instructions to create tasks.")
    ex = ["How many tasks are currently running?", "Which tasks are blocked and why?", "Which employee completed the most tasks this week?", "How much electricity was consumed today?",
          "What is our estimated electricity expenditure this month?", "What energy anomalies were detected today?", "What is our estimated carbon footprint?", "What are our potential energy savings?",
          "Assign ORACLE a seven-day energy demand forecast task due tomorrow.", "Assign ATLAS a complete monthly energy efficiency audit."]
    with st.expander("Example questions"):
        for i, e_ in enumerate(ex):
            if st.button(e_, key=f"ex{i}"): st.session_state.pending_q = e_
    for h in chat.history(agent):
        with st.chat_message("user" if h["role"] == "user" else "assistant"):
            st.markdown(h["message"])
            if h["sources"]: st.caption("Source: " + h["sources"])
    q = st.chat_input(f"Ask {agent}…") or st.session_state.pop("pending_q", None)
    if q:
        with st.chat_message("user"): st.markdown(q)
        with st.chat_message("assistant"):
            with st.spinner("Checking records…"): reply, src = chat.ask(user["id"], agent, q)
            st.markdown(reply)
            if src: st.caption("Source: " + str(src))
        st.rerun()

# ------------------------------------------------------------------ Employees
elif page == "Employees":
    st.title("AI employees")

    @st.fragment(run_every=8)
    def emp():
        allt = tasks.all_tasks(); kp = tasks.kpis(allt)
        for row in [list(ROLES)[i:i + 2] for i in range(0, 8, 2)]:
            cols = st.columns(2)
            for col, a in zip(cols, row):
                k = kp[a]; cur = [t for t in allt if t["agent"] == a and t["status"] == "In Progress"]; o = agents.latest_output(a); d = agency.DEFS[a]
                with col.container(border=True):
                    st.markdown(f"### {a} <span class='badge b-{'active' if cur else 'idle'}'>{'Active' if cur else 'Idle'}</span>", unsafe_allow_html=True)
                    st.markdown(f"**{ROLES[a]}** · reports to {d['reports_to']}"); st.caption(d["outputs"])
                    st.write(f"**Current task:** {cur[0]['id'] + ' ' + cur[0]['title'] if cur else 'None'}")
                    m = st.columns(4); m[0].metric("Today", k["completed_today"]); m[1].metric("Completed", k["completed"]); m[2].metric("Pending", k["queued"] + k["in_progress"]); m[3].metric("Blocked", k["blocked"])
                    st.caption("Avg completion: " + (f"{k['avg_seconds']} s" if k["avg_seconds"] is not None else "n/a") + " · KPIs: " + (fmt_kpis(o["payload"].get("kpis", {}))[:230] if o else "no output yet"))
                    b = st.columns(2)
                    if b[0].button("Chat", key=f"c{a}"): goto("AI Chat", chat_with=a)
                    if b[1].button("Assign task", key=f"a{a}"): goto("Assign Task", assign_to=a)
    emp()

# ------------------------------------------------------------------ Energy data
elif page == "Energy Data":
    st.title("Energy data management")
    st.download_button("Download CSV template", energy.template_csv(), "ecogrid_energy_template.csv", "text/csv")
    st.caption("Columns: timestamp, site, meter_id, kwh, tariff_eur_per_kwh, emission_factor_kg_per_kwh, factor_source, unit (Wh/kWh/MWh). Multiple sites/meters supported. Do not upload data you are not allowed to process.")
    up = st.file_uploader("Upload CSV or Excel (.xlsx)", type=["csv", "xlsx"])
    with st.expander("Optional defaults for missing tariff / emission factor"):
        dtar = st.number_input("Default tariff EUR/kWh (0 = none)", 0.0, 10.0, 0.0, 0.001, format="%.4f")
        dfac = st.number_input("Default emission factor kg CO₂e/kWh (0 = none)", 0.0, 5.0, 0.0, 0.001, format="%.4f")
        dsrc = st.text_input("Emission factor source (publisher, country/location, year, units)")
    if up is not None:
        try:
            raw = up.getvalue(); df0 = energy.read_upload(up.name, raw)
            clean, rep = energy.validate(df0, dtar or None, dfac or None, dsrc)
            st.write(f"**{rep['rows_valid']:,}** valid of {rep['rows_total']:,} rows" + (f" · completeness {rep['completeness_pct']}%" if "completeness_pct" in rep else ""))
            for k_, v in rep["rejected"].items(): st.warning(f"Rejected {v} row(s): {k_}")
            for w in rep["warnings"]: st.info(w)
            st.dataframe(clean.head(20), hide_index=True)
            if rep["rows_valid"] and st.button("Save dataset and activate", type="primary"):
                dsid = energy.save_dataset(up.name, clean, rep, notes="uploaded by " + user["username"], raw_bytes=raw); n = tasks.unblock_for_new_data()
                st.success(f"Dataset #{dsid} saved ({rep['rows_valid']:,} rows). {n} blocked task(s) were re-queued."); st.rerun()
        except Exception as e:
            st.error(f"Upload rejected: {e}")
    st.divider(); st.subheader("Datasets")
    if st.button("Load labelled SYNTHETIC sample dataset (120 days, 2 sites)"):
        end = (dt.date.today() - dt.timedelta(days=1)).isoformat(); clean, rep = energy.validate(synthetic.generate(120, end=end))
        energy.save_dataset("SYNTHETIC sample", clean, rep, synthetic=True, notes="generated demo data"); tasks.unblock_for_new_data(); st.rerun()
    for d in db.q("SELECT * FROM datasets ORDER BY id DESC"):
        c = st.columns([5, 1, 1])
        c[0].write(f"#{d['id']} **{d['name']}** · {d['rows_valid']:,} rows · {d['uploaded_at'][:16]}" + (" · 🧪 SYNTHETIC" if d["is_synthetic"] else "") + (" · **ACTIVE**" if d["active"] else ""))
        if not d["active"] and c[1].button("Activate", key=f"act{d['id']}"): db.ex("UPDATE datasets SET active=(id=?)", (d["id"],)); st.rerun()
        if c[2].button("Delete", key=f"del{d['id']}"): db.ex("DELETE FROM readings WHERE dataset_id=?", (d["id"],)); db.ex("DELETE FROM datasets WHERE id=?", (d["id"],)); st.rerun()
    st.subheader("Sustainability target")
    tgt = st.number_input("Carbon reduction target (%) — used by CARBON to track progress", 0.0, 100.0, float(db.setting("carbon_target_reduction_pct", "0") or 0), 1.0)
    if st.button("Save target"): db.setting("carbon_target_reduction_pct", value=tgt if tgt else ""); st.success("Saved")

# ------------------------------------------------------------------ System
elif page == "System":
    st.title("System & integrations")
    c = st.columns(4)
    kpi(c[0], "Worker", "running" if alive else "stopped", f"heartbeat {hb[11:19] if hb else '—'}"); kpi(c[1], "LLM provider", llm.provider(), "narrative/fallback only" if llm.available() else "deterministic mode")
    kpi(c[2], "Google Sheets", "configured" if sheets.configured() else "not set", db.setting("sheet_status", "—")[:40]); kpi(c[3], "Email", "configured" if mailer.configured() else "not set", db.setting("email_status", "no email sent yet")[:40])
    st.subheader("Google Sheets ledger")
    sid = config.env("SHEET_ID")
    if sid: st.write(f"[Open ledger](https://docs.google.com/spreadsheets/d/{sid})")
    b = st.columns(2)
    if b[0].button("Sync ledger now"): ok, m = sheets.sync(force=True); (st.success if ok else st.error)(m)
    if b[1].button("Verify sheet matches database"): ok, m = sheets.verify(); (st.success if ok else st.error)(m)
    st.dataframe(pd.DataFrame(db.q("SELECT ts,status,rows_written,detail FROM sync_logs ORDER BY id DESC LIMIT 10")), hide_index=True)
    st.subheader("Daily email")
    st.caption(f"Scheduled daily at {config.daily_email_time()} ({config.TZ}). Sent once per day; failures retry every 10 minutes (max 5).")
    if st.button("Send test email now"): ok, m = mailer.send_test(); (st.success if ok else st.error)(m)
    st.dataframe(pd.DataFrame(db.q("SELECT kind,report_date,recipient,status,attempts,error,sent_at FROM email_logs ORDER BY id DESC LIMIT 15")), hide_index=True)
    st.subheader("Database")
    st.json({t: db.q1(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ["tasks", "task_events", "outputs", "readings", "energy_anomalies", "energy_forecasts", "recommendations", "carbon_calcs", "reports", "chat_history"]})
