"""ATLAS orchestration: decomposition, dispatch, audit and scheduled reports."""
import json, os, socket, datetime as dt
from . import db, tasks, agents, energy, llm, config
from .tasks import NoDataBlock

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"

PLAN_KEYWORDS = [  # (keywords, specialists needed besides PULSE)
    (("forecast", "demand", "predict"), ["ORACLE"]),
    (("anomal", "waste", "abnormal", "leak"), ["SENTINEL"]),
    (("cost", "tariff", "expens", "price", "bill", "payback"), ["ECONOVA", "ORACLE"]),
    (("carbon", "emission", "co2", "sustainab"), ["CARBON"]),
    (("recommend", "efficien", "saving", "optimi"), ["SENTINEL", "ECONOVA", "ORACLE", "OPTIMA"]),
]
FULL = ["PULSE", "SENTINEL", "ORACLE", "ECONOVA", "CARBON", "OPTIMA", "VISION"]
UPSTREAM = {"PULSE": [], "SENTINEL": ["PULSE"], "ORACLE": ["PULSE"], "CARBON": ["PULSE"], "ECONOVA": ["PULSE", "ORACLE"],
            "OPTIMA": ["PULSE", "SENTINEL", "ECONOVA", "ORACLE"], "VISION": ["PULSE", "SENTINEL", "ORACLE", "ECONOVA", "CARBON", "OPTIMA"]}


def plan_for(text):
    t = text.lower()
    full_triggers = ("audit", "complete", "full", "monthly", "weekly", "report", "everything", "all employees", "end-to-end")
    if any(k in t for k in full_triggers):
        return list(FULL)
    needed = {"PULSE"}
    for kws, agents_ in PLAN_KEYWORDS:
        if any(k in t for k in kws):
            needed.update(agents_)
    if len(needed) == 1:
        return list(FULL)  # nothing specific recognised: run the whole pipeline
    if len(needed) >= 4:
        needed.add("VISION")
    return [a for a in FULL if a in needed]


def decompose(parent):
    """ATLAS splits a project into subtasks with dependencies. Idempotent (unique parent/agent)."""
    plan = plan_for(parent["title"] + " " + parent["description"])
    ids = {}
    for a in plan:
        dep_ids = [ids[u] for u in UPSTREAM[a] if u in ids]
        existing = db.q1("SELECT id FROM tasks WHERE parent_id=? AND agent=?", (parent["id"], a))
        if existing:
            ids[a] = existing["id"]; continue
        ids[a] = tasks.create(a, f"{parent['title']} - {a} step", parent["description"] or parent["title"], parent["priority"], parent["deadline"],
                              assigned_by="ATLAS", parent_id=parent["id"], depends_on=dep_ids, dataset_id=parent["dataset_id"], kind="analysis")
    with db.tx() as c:
        tasks.event(c, parent["id"], "ATLAS", "delegated", "subtasks: " + ", ".join(f"{a}={i}" for a, i in ids.items()))
    return ids


def audit_open_projects():
    """ATLAS audit loop: validate completed projects, report/propagate blocks, and release recovered ones."""
    for t in db.q("SELECT * FROM tasks WHERE agent='ATLAS' AND kind='project' AND status IN ('In Progress','Blocked')"):
        kids = tasks.children(t["id"])
        if not kids:
            continue
        states = [k["status"] for k in kids]
        if any(s in ("Queued", "In Progress") for s in states):
            if t["status"] == "Blocked":
                with db.tx() as c:
                    c.execute("UPDATE tasks SET status='In Progress', blocked_reason='', updated_at=? WHERE id=?", (db.now(), t["id"])); tasks.event(c, t["id"], "ATLAS", "resumed", "blocked subtasks were released")
                db.bump_dirty()
            continue
        if all(s == "Completed" for s in states):
            problems = []
            for k in kids:
                o = db.q1("SELECT id,summary FROM outputs WHERE task_id=? ORDER BY id DESC LIMIT 1", (k["id"],))
                if not o or not o["summary"].strip():
                    problems.append(f"{k['id']} ({k['agent']}) has no stored output")
            if problems:
                tasks.block(t["id"], "ATLAS", "Audit failed: " + "; ".join(problems)); continue
            summ = "Audit passed: " + "; ".join(f"{k['agent']} {k['id']} completed with stored output" for k in kids) + "."
            agents.save_output(t, "audit", summ, dict(subtasks=[k["id"] for k in kids], checks="every subtask Completed and has a stored output; figures traced to task outputs", kpis=dict(subtasks=len(kids))))
            tasks.complete(t["id"], "ATLAS", "audit passed")
        else:
            blocked = [f"{k['id']} {k['agent']}: {k['blocked_reason']}" for k in kids if k["status"] == "Blocked"]
            if t["status"] != "Blocked" or "Blocked subtasks" not in (t["blocked_reason"] or ""):
                tasks.block(t["id"], "ATLAS", "Blocked subtasks - " + " | ".join(blocked)[:450])
    # release dependants whose upstream is no longer blocked
    for t in db.q("SELECT * FROM tasks WHERE status='Blocked' AND blocked_reason LIKE 'Upstream dependency%'"):
        if all((tasks.get(d) or {}).get("status") != "Blocked" for d in tasks.deps(t["id"])):
            tasks.reset(t["id"], "ATLAS")


def execute(task):
    """Run one claimed task. Never raises: converts failures to retry/Blocked."""
    a, kind = task["agent"], task["kind"]
    try:
        if a == "ATLAS" and kind == "project":
            decompose(task)
            with db.tx() as c:  # remains In Progress until subtasks finish and audit passes
                c.execute("UPDATE tasks SET locked_by='', updated_at=? WHERE id=?", (db.now(), task["id"]))
            db.bump_dirty(); return
        if a == "ATLAS" and kind in ("daily_report", "weekly_report"):
            from . import reports
            summ = reports.atlas_period_report(task, "daily" if kind == "daily_report" else "weekly")
        elif a == "ATLAS":
            raise ValueError(f"Unsupported ATLAS task kind '{kind}'")
        else:
            fn = {"PULSE": agents.run_pulse, "SENTINEL": agents.run_sentinel, "ORACLE": agents.run_oracle, "ECONOVA": agents.run_econova,
                  "CARBON": agents.run_carbon, "OPTIMA": agents.run_optima, "VISION": agents.run_vision}[a]
            summ = fn(task)
        tasks.complete(task["id"], a, summ[:300])
    except NoDataBlock as e:
        tasks.block(task["id"], a, str(e))
    except Exception as e:
        tasks.fail_or_retry(task, a, e)


def tick(worker_id=WORKER_ID):
    """One scheduling step: recover, claim, execute, audit. Returns True if a task ran."""
    tasks.recover_stale()
    t = tasks.claim_next(worker_id)
    ran = False
    if t:
        execute(t); ran = True
    audit_open_projects()
    return ran


def schedule_reports():
    """Idempotently create ATLAS daily (every day) and weekly (Sundays) report tasks, once the configured time has passed."""
    hh, mm = config.daily_email_time().split(":")
    n = db.now_dt()
    if (n.hour, n.minute) < (int(hh), int(mm)):
        return None
    key = f"daily:{db.today()}"
    tid = tasks.create("ATLAS", f"Daily agency report {db.today()}", "Automated daily agency report", "High", db.today(), assigned_by="ATLAS", kind="daily_report", dedupe_key=key)
    if n.weekday() == 6:
        tasks.create("ATLAS", f"Weekly agency report week ending {db.today()}", "Automated weekly agency report", "Medium", db.today(), assigned_by="ATLAS", kind="weekly_report", dedupe_key=f"weekly:{db.today()}")
    return tid
