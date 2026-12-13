"""Task lifecycle: creation, dependencies, atomic claiming, retries, recovery, audit trail."""
import datetime as dt, json, re
from . import db, config

STALE_MINUTES = 15
RETRY_BACKOFF_MIN = [1, 5, 15]


class NoDataBlock(Exception):
    """Raised by agents when required inputs are missing. Task becomes Blocked (not retried)."""


def _next_id(c):
    c.execute("INSERT INTO settings(key,value) VALUES('task_seq','0') ON CONFLICT(key) DO NOTHING")
    c.execute("UPDATE settings SET value=CAST(value AS INTEGER)+1 WHERE key='task_seq'")
    n = int(c.execute("SELECT value FROM settings WHERE key='task_seq'").fetchone()[0])
    return f"T-{n:04d}"


def event(c, task_id, actor, ev, detail=""):
    c.execute("INSERT INTO task_events(task_id,ts,actor,event,detail) VALUES(?,?,?,?,?)", (task_id, db.now(), actor, ev, detail[:2000]))


def create(agent, title, description="", priority="Medium", deadline="", assigned_by="Boss", parent_id="", depends_on=(),
           dataset_id=None, kind="analysis", dedupe_key=None):
    title = (title or "").strip()
    agent = (agent or "").upper()
    if agent not in config.ROLES:
        raise ValueError(f"Unknown employee '{agent}'. Valid: {', '.join(config.ROLES)}")
    if priority not in config.PRIORITIES:
        raise ValueError("Priority must be one of " + ", ".join(config.PRIORITIES))
    if not title or len(title) > 200:
        raise ValueError("Title is required (max 200 characters)")
    if len(description) > 5000:
        raise ValueError("Description too long (max 5000 characters)")
    if deadline:
        dt.date.fromisoformat(deadline)  # validates YYYY-MM-DD
    if dataset_id is None:
        r = db.q1("SELECT id FROM datasets WHERE active=1 ORDER BY id DESC LIMIT 1")
        dataset_id = r["id"] if r else None
    with db.tx() as c:
        if dedupe_key:
            ex = c.execute("SELECT id FROM tasks WHERE dedupe_key=?", (dedupe_key,)).fetchone()
            if ex:
                return ex[0]
        tid = _next_id(c)
        c.execute("""INSERT INTO tasks(id,title,description,agent,priority,status,assigned_by,created_at,deadline,parent_id,dataset_id,kind,dedupe_key,updated_at)
                     VALUES(?,?,?,?,?,'Queued',?,?,?,?,?,?,?,?)""",
                  (tid, title, description, agent, priority, assigned_by, db.now(), deadline, parent_id, dataset_id, kind, dedupe_key, db.now()))
        for d in depends_on:
            c.execute("INSERT OR IGNORE INTO task_deps(task_id,depends_on) VALUES(?,?)", (tid, d))
        event(c, tid, assigned_by, "created", f"assigned to {agent}, priority {priority}")
    db.bump_dirty()
    return tid


def get(tid):
    return db.q1("SELECT * FROM tasks WHERE id=?", (tid,))


def all_tasks():
    return db.q("SELECT * FROM tasks ORDER BY created_at DESC, id DESC")


def children(tid):
    return db.q("SELECT * FROM tasks WHERE parent_id=? ORDER BY id", (tid,))


def deps(tid):
    return [r["depends_on"] for r in db.q("SELECT depends_on FROM task_deps WHERE task_id=?", (tid,))]


def events(tid):
    return db.q("SELECT * FROM task_events WHERE task_id=? ORDER BY id", (tid,))


def claim_next(worker_id):
    """Atomically claim the highest-priority runnable task. Returns task dict or None.

    Runnable = Queued, backoff elapsed, all dependencies Completed. A dependency that is Blocked blocks the dependant.
    The claim is a single immediate-transaction UPDATE, so two workers can never run the same task.
    """
    with db.tx() as c:
        now = db.now()
        rows = c.execute("""SELECT t.* FROM tasks t WHERE t.status='Queued' AND (t.next_run_at='' OR t.next_run_at<=?)
                            ORDER BY CASE t.priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, t.created_at, t.id""", (now,)).fetchall()
        for t in rows:
            ds = c.execute("SELECT d.status FROM task_deps x JOIN tasks d ON d.id=x.depends_on WHERE x.task_id=?", (t["id"],)).fetchall()
            states = [r[0] for r in ds]
            if any(s == "Blocked" for s in states):
                c.execute("UPDATE tasks SET status='Blocked', blocked_reason=?, updated_at=? WHERE id=? AND status='Queued'",
                          ("Upstream dependency is blocked: " + ", ".join(r[0] for r in c.execute("SELECT x.depends_on FROM task_deps x JOIN tasks d ON d.id=x.depends_on WHERE x.task_id=? AND d.status='Blocked'", (t["id"],)).fetchall()), now, t["id"]))
                event(c, t["id"], "ATLAS", "blocked", "upstream dependency blocked")
                continue
            if any(s != "Completed" for s in states):
                continue
            n = c.execute("UPDATE tasks SET status='In Progress', started_at=CASE WHEN started_at='' THEN ? ELSE started_at END, locked_by=?, locked_at=?, attempts=attempts+1, updated_at=? WHERE id=? AND status='Queued'",
                          (now, worker_id, now, now, t["id"])).rowcount
            if n == 1:
                event(c, t["id"], t["agent"], "started", f"attempt {t['attempts'] + 1} by {worker_id}")
                d = dict(t); d["attempts"] += 1
                return d
    return None


def complete(tid, actor, detail=""):
    with db.tx() as c:
        c.execute("UPDATE tasks SET status='Completed', completed_at=?, locked_by='', blocked_reason='', updated_at=? WHERE id=?", (db.now(), db.now(), tid))
        event(c, tid, actor, "completed", detail)
    db.bump_dirty()


def block(tid, actor, reason):
    with db.tx() as c:
        c.execute("UPDATE tasks SET status='Blocked', blocked_reason=?, locked_by='', updated_at=? WHERE id=?", (reason[:500], db.now(), tid))
        event(c, tid, actor, "blocked", reason)
    db.bump_dirty()


def fail_or_retry(t, actor, err):
    """Retry with back-off until max_attempts, then Blocked."""
    msg = f"{type(err).__name__}: {str(err)[:300]}"
    if t["attempts"] < t["max_attempts"]:
        wait = RETRY_BACKOFF_MIN[min(t["attempts"] - 1, len(RETRY_BACKOFF_MIN) - 1)]
        nxt = (db.now_dt() + dt.timedelta(minutes=wait)).isoformat(timespec="seconds")
        with db.tx() as c:
            c.execute("UPDATE tasks SET status='Queued', next_run_at=?, locked_by='', updated_at=? WHERE id=?", (nxt, db.now(), t["id"]))
            event(c, t["id"], actor, "retry_scheduled", f"{msg}; retry in {wait} min (attempt {t['attempts']}/{t['max_attempts']})")
    else:
        block(t["id"], actor, f"Failed after {t['attempts']} attempts: {msg}")
    db.bump_dirty()


def recover_stale():
    """Worker-crash recovery: tasks left 'In Progress' by a dead worker go back to the queue."""
    cutoff = (db.now_dt() - dt.timedelta(minutes=STALE_MINUTES)).isoformat(timespec="seconds")
    stale = db.q("SELECT id,agent,kind FROM tasks WHERE status='In Progress' AND locked_by<>'' AND locked_at<?", (cutoff,))
    for s in stale:
        with db.tx() as c:
            c.execute("UPDATE tasks SET status='Queued', locked_by='', updated_at=? WHERE id=? AND status='In Progress'", (db.now(), s["id"]))
            event(c, s["id"], "ATLAS", "recovered", "worker stopped mid-task; re-queued")
    if stale:
        db.bump_dirty()
    return len(stale)


def unblock_for_new_data():
    """When data is uploaded, re-queue tasks that were blocked only for missing data (and their blocked dependants)."""
    rows = db.q("SELECT id FROM tasks WHERE status='Blocked' AND (blocked_reason LIKE 'No energy data%' OR blocked_reason LIKE 'Upstream dependency%')")
    ds = db.q1("SELECT id FROM datasets WHERE active=1 ORDER BY id DESC LIMIT 1")
    for r in rows:
        with db.tx() as c:
            c.execute("UPDATE tasks SET status='Queued', blocked_reason='', attempts=0, next_run_at='', dataset_id=COALESCE(?,dataset_id), updated_at=? WHERE id=? AND status='Blocked'", (ds["id"] if ds else None, db.now(), r["id"]))
            event(c, r["id"], "ATLAS", "unblocked", "data available / dependency cleared")
    if rows:
        db.bump_dirty()
    return len(rows)


def reset(tid, actor="Boss"):
    """Manual retry of a Blocked task."""
    with db.tx() as c:
        n = c.execute("UPDATE tasks SET status='Queued', blocked_reason='', attempts=0, next_run_at='', updated_at=? WHERE id=? AND status='Blocked'", (db.now(), tid)).rowcount
        if n:
            event(c, tid, actor, "manual_retry", "")
    db.bump_dirty()
    return bool(n)


def kpis(task_rows=None):
    """Per-employee task KPIs computed from stored tasks."""
    task_rows = task_rows if task_rows is not None else all_tasks()
    out = {}
    for a in config.ROLES:
        t = [x for x in task_rows if x["agent"] == a]
        done = [x for x in t if x["status"] == "Completed"]
        dur = []
        for x in done:
            if x["started_at"] and x["completed_at"]:
                dur.append((dt.datetime.fromisoformat(x["completed_at"]) - dt.datetime.fromisoformat(x["started_at"])).total_seconds())
        td = db.today()
        out[a] = dict(total=len(t), completed=len(done), queued=sum(x["status"] == "Queued" for x in t), in_progress=sum(x["status"] == "In Progress" for x in t),
                      blocked=sum(x["status"] == "Blocked" for x in t), overdue=sum(1 for x in t if x["status"] != "Completed" and x["deadline"] and x["deadline"] < td),
                      completed_today=sum(1 for x in done if x["completed_at"].startswith(td)),
                      avg_seconds=round(sum(dur) / len(dur), 1) if dur else None,
                      completion_rate_pct=round(100 * len(done) / len(t), 1) if t else None)
    return out
