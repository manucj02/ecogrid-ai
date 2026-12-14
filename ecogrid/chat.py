"""Boss chat: answers come from stored records via deterministic queries; the LLM is only a fallback
for open-ended questions and is given ONLY a snapshot of real data. Chat can also create tasks."""
import re, json, datetime as dt
import pandas as pd
from . import db, tasks, energy, config, llm, reports, agents

ALIASES = {
    "ATLAS": ["atlas", "project manager", "chief of staff", "pm"], "PULSE": ["pulse", "data analyst", "energy data analyst"],
    "SENTINEL": ["sentinel", "waste detection", "waste agent", "anomaly agent"], "ORACLE": ["oracle", "forecasting agent", "forecaster", "forecasting"],
    "ECONOVA": ["econova", "cost agent", "cost optimization", "cost optimisation"], "CARBON": ["carbon", "sustainability agent", "emissions agent"],
    "OPTIMA": ["optima", "efficiency agent", "recommendation agent"], "VISION": ["vision", "reporting agent", "sustainability reporting"],
}
VERBS = r"^(please\s+)?(assign|ask|tell|have|create (?:a )?(?:new )?task(?: for)?|delegate|instruct|request|schedule)\b"


def find_agent(text):
    t = text.lower()
    for a, names in ALIASES.items():
        for n in names:
            if re.search(r"\b" + re.escape(n) + r"\b", t):
                return a
    return None


def parse_deadline(text):
    t = text.lower(); today = dt.date.fromisoformat(db.today())
    m = re.search(r"\b(20\d\d-\d\d-\d\d)\b", t)
    if m:
        try: return dt.date.fromisoformat(m.group(1)).isoformat()
        except ValueError: pass
    if "tomorrow" in t: return (today + dt.timedelta(days=1)).isoformat()
    if re.search(r"\btoday\b|\btonight\b|\bend of (the )?day\b", t): return today.isoformat()
    m = re.search(r"in (\d{1,3}) days?", t)
    if m: return (today + dt.timedelta(days=int(m.group(1)))).isoformat()
    if "next week" in t: return (today + dt.timedelta(days=7)).isoformat()
    if "end of (the )?week" in t: return (today + dt.timedelta(days=(4 - today.weekday()) % 7)).isoformat()
    return ""


def parse_priority(text):
    t = text.lower()
    if re.search(r"critical|asap|emergency", t): return "Critical"
    if re.search(r"urgent|high priority|important", t): return "High"
    if re.search(r"low priority|whenever|no rush", t): return "Low"
    return "Medium"


def try_create_task(msg, chat_agent):
    """Returns (reply, sources) if the message is a task instruction, else None."""
    st = msg.strip()
    explicit = re.match(r"^(please\s+)?(assign|create (?:a )?(?:new )?task)", st, re.I)
    if not re.search(VERBS, st, re.I):
        return None
    if st.endswith("?") and not explicit:
        return None  # a question, not an instruction
    agent = find_agent(msg)
    if not agent and not explicit and chat_agent == "ATLAS":
        return None  # "tell me ..." with no named employee is conversation
    agent = agent or chat_agent
    # strip leading command words to make a readable title
    body = re.sub(VERBS, "", msg.strip(), flags=re.I).strip()
    for n in ALIASES.get(agent, []):
        body = re.sub(r"^(to|the)?\s*" + re.escape(n) + r"\b\s*(to|:|,|-)?", "", body, flags=re.I).strip()
    body = re.sub(r"^(a|an)\s+", "", body, flags=re.I)
    deadline = parse_deadline(msg); prio = parse_priority(msg)
    title = body[:1].upper() + body[1:] if body else msg
    title = re.sub(r"\s*,?\s*(due|by)\s+(tomorrow|today|next week|in \d+ days?|20\d\d-\d\d-\d\d)\.?$", "", title, flags=re.I)[:120]
    kind = "project" if agent == "ATLAS" else "analysis"
    try:
        tid = tasks.create(agent, title, msg, prio, deadline, assigned_by="Boss (chat)", kind=kind)
    except ValueError as e:
        return f"I could not create that task: {e}", ""
    extra = ""
    if not energy.active_dataset():
        extra = " Note: no energy dataset is uploaded yet, so it will be Blocked until data is available (it re-queues automatically after upload)."
    return (f"Task **{tid}** created and queued for **{agent}** - \"{title}\" (priority {prio}, deadline {deadline or 'none'}). "
            f"It will appear on the task board and in the Google Sheets ledger.{extra}"), tid


def _fmt_t(t): return f"{t['id']} ({t['agent']}: {t['title']})"


def answer(msg, agent="ATLAS"):
    """Returns (reply_markdown, sources_str)."""
    m = msg.lower().strip()
    created = try_create_task(msg, agent)
    if created:
        return created
    allt = tasks.all_tasks(); ds = energy.active_dataset()
    df = energy.load(ds["id"]) if ds else pd.DataFrame()
    mention = find_agent(m)
    tid = re.search(r"\bt-\d{3,}\b", m)
    if tid:
        t = tasks.get(tid.group(0).upper())
        if not t: return f"No task {tid.group(0).upper()} exists in the database.", ""
        o = db.q1("SELECT summary FROM outputs WHERE task_id=? ORDER BY id DESC LIMIT 1", (t["id"],))
        ev = tasks.events(t["id"])
        return (f"**{t['id']}** - {t['title']}\n- Agent: {t['agent']} | Priority: {t['priority']} | Status: **{t['status']}**\n- Created {t['created_at']}, started {t['started_at'] or '-'}, completed {t['completed_at'] or '-'}, deadline {t['deadline'] or '-'}\n"
                + (f"- Blocked reason: {t['blocked_reason']}\n" if t["blocked_reason"] else "") + (f"- Output: {o['summary']}\n" if o else "- No output yet.\n") + f"- Events: {len(ev)}"), t["id"]
    if re.search(r"how many (tasks|projects).*(running|in progress|active)|currently running|tasks? (are )?running", m):
        r = [t for t in allt if t["status"] == "In Progress"]
        return (f"**{len(r)}** task(s) are currently In Progress" + (": " + "; ".join(_fmt_t(t) for t in r) if r else ".") + f" Queued: {sum(t['status'] == 'Queued' for t in allt)}."), ", ".join(t["id"] for t in r)
    if re.search(r"blocked", m):
        b = [t for t in allt if t["status"] == "Blocked"]
        if not b: return "No tasks are currently Blocked.", ""
        return "**Blocked tasks:**\n" + "\n".join(f"- {t['id']} ({t['agent']}): {t['blocked_reason']}" for t in b), ", ".join(t["id"] for t in b)
    if re.search(r"(which|who).*(complete|finish).*(most|more)|most tasks|top (employee|performer)", m):
        wk = (dt.date.fromisoformat(db.today()) - dt.timedelta(days=6)).isoformat()
        c = {}
        for t in allt:
            if t["status"] == "Completed" and t["completed_at"][:10] >= wk: c[t["agent"]] = c.get(t["agent"], 0) + 1
        if not c: return f"No tasks were completed in the last 7 days ({wk} to {db.today()}).", ""
        top = max(c.values()); w = [a for a, v in c.items() if v == top]
        return f"**{', '.join(w)}** completed the most tasks in the last 7 days with **{top}**. Breakdown: " + ", ".join(f"{a} {v}" for a, v in sorted(c.items(), key=lambda x: -x[1])) + ".", "tasks table (completed_at)"
    if re.search(r"anomal", m):
        if not ds: return "No energy data is uploaded, so no anomalies can be reported.", ""
        a = db.q("SELECT * FROM energy_anomalies WHERE dataset_id=? ORDER BY ts DESC", (ds["id"],))
        if not a: return "No anomaly records exist yet. SENTINEL has not completed an analysis of the active dataset.", ""
        today = db.today(); td = [x for x in a if x["ts"].startswith(today)]
        head = f"**{len(td)}** anomalies on {today}; " if td else f"No anomalies dated today ({today}). "
        top = a[:5]
        return head + f"{len(a)} anomalies are stored for the dataset (latest SENTINEL task {a[0]['task_id']}). Most recent:\n" + "\n".join(f"- [{x['severity']}] {x['site']} {x['ts']}: {x['detail']}" for x in top), a[0]["task_id"]
    if re.search(r"consum|electricity (use|used)|kwh|energy use", m) and not re.search(r"forecast|saving", m):
        if df.empty: return "No energy readings are stored, so I cannot state consumption. Upload a dataset on the Energy Data page.", ""
        today = db.today(); td = df[df["ts"].dt.strftime("%Y-%m-%d") == today]
        s = energy.summary(df)
        if td.empty:
            last = energy.daily(df).iloc[-1]
            return (f"There are no readings dated today ({today}). The latest day in the active dataset is {last['date']} with **{last['kwh']:,.1f} kWh**. Dataset total: {s['total_kwh']:,.1f} kWh ({s['start']} to {s['end']})."
                    + (" _Dataset is SYNTHETIC demo data._" if ds["is_synthetic"] else "")), f"dataset {ds['id']} ({ds['name']})"
        return f"Today's consumption ({today}): **{td['kwh'].sum():,.1f} kWh**. Dataset total {s['total_kwh']:,.1f} kWh.", f"dataset {ds['id']}"
    if re.search(r"expenditure|expense|cost|spend|bill|euro", m) and not re.search(r"saving|optimi", m):
        if df.empty or not df["tariff"].notna().any(): return "No energy readings with tariffs are stored, so I cannot state electricity expenditure.", ""
        mon = db.today()[:7]; cur = df[df["ts"].dt.strftime("%Y-%m") == mon]
        if cur.empty:
            lm = df["ts"].dt.strftime("%Y-%m").max(); l = df[df["ts"].dt.strftime("%Y-%m") == lm]
            return f"No readings for this month ({mon}). Latest month in the data, {lm}: **{energy.cost_eur(l):,.2f} EUR**. Whole dataset: {energy.cost_eur(df):,.2f} EUR (tariff coverage {100 * df['tariff'].notna().mean():.0f}%).", f"dataset {ds['id']}"
        return (f"Estimated expenditure for {mon}: **{energy.cost_eur(cur):,.2f} EUR** (consumption x stored tariff). "
                f"Whole dataset ({df['ts'].min():%Y-%m-%d} to {df['ts'].max():%Y-%m-%d}): **{energy.cost_eur(df):,.2f} EUR** (tariff coverage {100 * df['tariff'].notna().mean():.0f}%)."
                + (" _Dataset is SYNTHETIC demo data._" if ds["is_synthetic"] else "")), f"dataset {ds['id']}"
    if re.search(r"carbon|co2|emission|footprint", m):
        if df.empty or not df["emission_factor"].notna().any(): return "No readings with emission factors are stored, so I cannot state a carbon footprint.", ""
        c = db.q("SELECT DISTINCT factor_source FROM carbon_calcs WHERE dataset_id=?", (ds["id"],)); src = "; ".join(x["factor_source"] for x in c) or "; ".join(sorted(set(df["factor_source"]))[:3])
        return f"Estimated carbon footprint: **{energy.carbon_kg(df):,.1f} kg CO2e** for the active dataset (energy x emission factor). Factor source(s): {src or 'not stated'}." + (" _Synthetic demo data._" if ds["is_synthetic"] else ""), f"dataset {ds['id']}"
    if re.search(r"saving|potential|recommend|efficien", m):
        r = db.q("SELECT * FROM recommendations WHERE dataset_id=? ORDER BY priority_rank", (ds["id"],)) if ds else []
        if not r: return "OPTIMA has not produced recommendations yet, so there is no savings figure. Ask ATLAS for a monthly energy efficiency audit.", ""
        return (f"Estimated saving potential: **{sum(x['est_kwh_saving'] for x in r):,.1f} kWh** and **{sum(x['est_eur_saving'] or 0 for x in r):,.2f} EUR** over the dataset period (estimates, assumption-based, need human approval). Top items:\n"
                + "\n".join(f"- #{x['priority_rank']} {x['title']} (~{x['est_kwh_saving']:,.0f} kWh)" for x in r[:4])), r[0]["task_id"]
    if re.search(r"forecast|predict|next (week|7|30)", m):
        f = db.q("SELECT * FROM energy_forecasts WHERE dataset_id=? ORDER BY horizon_days, target_date", (ds["id"],)) if ds else []
        if not f: return "ORACLE has not produced a forecast yet.", ""
        f7 = [x for x in f if x["horizon_days"] == 7]; f30 = [x for x in f if x["horizon_days"] == 30]
        return f"ORACLE forecast (model {f[0]['model']}, task {f[0]['task_id']}): next 7 days **{sum(x['predicted_kwh'] for x in f7):,.1f} kWh**, next 30 days **{sum(x['predicted_kwh'] for x in f30):,.1f} kWh**. " + (f"Validated MAE {f[0]['mae']:.1f} kWh, RMSE {f[0]['rmse']:.1f} kWh." if f[0]["validated"] else "Not validated (insufficient history)."), f[0]["task_id"]
    if re.search(r"kpi|status of|how is|performance|productiv|what (has|did)|employee", m) or mention:
        who = mention or agent; k = tasks.kpis(allt)[who]; o = agents.latest_output(who); cur = [t for t in allt if t["agent"] == who and t["status"] == "In Progress"]
        return (f"**{who}** ({config.ROLES[who]}): {'Active' if cur else 'Idle'}" + (f" on {_fmt_t(cur[0])}" if cur else "") + f". Completed {k['completed']}, queued {k['queued']}, in progress {k['in_progress']}, blocked {k['blocked']}, overdue {k['overdue']}, completed today {k['completed_today']}, average completion {k['avg_seconds'] if k['avg_seconds'] is not None else 'n/a'} s."
                + (f"\nLatest output ({o['task_id']}): {o['summary']}" if o else "\nNo output produced yet.")), who
    if re.search(r"how many tasks|task summary|overview|summary|status", m):
        c = {s: sum(t["status"] == s for t in allt) for s in config.STATUSES}
        return "Task counts: " + ", ".join(f"{s} {n}" for s, n in c.items()) + f" (total {len(allt)}).", "tasks table"
    # open-ended: give the LLM only a real-data snapshot
    if llm.available():
        snap = dict(task_counts={s: sum(t["status"] == s for t in allt) for s in config.STATUSES}, blocked=[dict(id=t["id"], agent=t["agent"], reason=t["blocked_reason"]) for t in allt if t["status"] == "Blocked"],
                    recent_tasks=[dict(id=t["id"], agent=t["agent"], title=t["title"], status=t["status"]) for t in allt[:15]], employee_kpis=tasks.kpis(allt),
                    energy=energy.summary(df) if not df.empty else "no dataset", today=db.now())
        txt, used = llm.try_complete(f"You are {agent}. Answer the Boss's question ONLY from this data snapshot; if the data does not contain the answer, say so plainly.\nSnapshot: {db.j(snap)}\nQuestion: {msg}", "I cannot answer that from stored data.")
        return txt, "database snapshot"
    return ("I answer from stored records. Try: running tasks, blocked tasks and reasons, who completed the most tasks this week, consumption, expenditure, carbon footprint, anomalies, savings potential, forecast, a task ID (e.g. T-0001), or give an instruction such as "
            "\"Assign ORACLE a seven-day demand forecast due tomorrow\"."), ""


def ask(user_id, agent, msg):
    msg = msg.strip()[:2000]
    db.ex("INSERT INTO chat_history(user_id,agent,role,message,sources,created_at) VALUES(?,?,?,?,?,?)", (user_id, agent, "user", msg, "", db.now()))
    try: reply, src = answer(msg, agent)
    except Exception as e: reply, src = f"I hit an internal error while reading the records ({type(e).__name__}). No figures were invented.", ""
    db.ex("INSERT INTO chat_history(user_id,agent,role,message,sources,created_at) VALUES(?,?,?,?,?,?)", (user_id, agent, "assistant", reply, str(src), db.now()))
    return reply, src


def history(agent, user_id=None, limit=100):
    return db.q("SELECT * FROM (SELECT * FROM chat_history WHERE agent=? ORDER BY id DESC LIMIT ?) ORDER BY id", (agent, limit))
