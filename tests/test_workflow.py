import json, threading, datetime as dt
import pytest
from ecogrid import tasks, engine, db, chat, agents, energy, auth, sheets, mailer, reports, config


def drain():
    for _ in range(60):
        if not engine.tick("w1"): break


def test_no_data_blocks_then_unblocks_after_upload(fresh):
    tid = tasks.create("PULSE", "Analyze", "", "High", "2026-12-31")
    drain()
    t = tasks.get(tid); assert t["status"] == "Blocked" and "No energy data" in t["blocked_reason"]
    from ecogrid import synthetic
    clean, rep = energy.validate(synthetic.generate(days=30, end="2026-11-30")); energy.save_dataset("s", clean, rep, synthetic=True)
    assert tasks.unblock_for_new_data() == 1
    drain(); assert tasks.get(tid)["status"] == "Completed"


def test_full_atlas_pipeline_dependencies_and_audit(seeded):
    pid = tasks.create("ATLAS", "Complete monthly energy efficiency audit", "", "High", "2026-12-31", kind="project")
    drain()
    kids = tasks.children(pid)
    assert {k["agent"] for k in kids} == {"PULSE", "SENTINEL", "ORACLE", "ECONOVA", "CARBON", "OPTIMA", "VISION"}
    assert all(k["status"] == "Completed" for k in kids)
    assert tasks.get(pid)["status"] == "Completed"
    assert db.q1("SELECT 1 FROM outputs WHERE task_id=? AND kind='audit'", (pid,))
    # dependency order respected: VISION started after OPTIMA completed
    by = {k["agent"]: k for k in kids}
    assert by["VISION"]["started_at"] >= by["OPTIMA"]["completed_at"] and by["OPTIMA"]["started_at"] >= by["PULSE"]["completed_at"]
    assert db.q1("SELECT COUNT(*) n FROM reports WHERE kind='management'")["n"] == 1


def test_atlas_decomposition_is_idempotent(seeded):
    pid = tasks.create("ATLAS", "Forecast demand", "", "Low", "", kind="project")
    t = tasks.get(pid)
    a = engine.decompose(t); b = engine.decompose(t)
    assert a == b and len(tasks.children(pid)) == len(a)
    assert set(a) == {"PULSE", "ORACLE"} or "ORACLE" in a


def test_claim_is_exclusive_across_threads(fresh):
    for i in range(5): tasks.create("PULSE", f"t{i}", "", "Medium", "")
    got = []
    def w(n):
        while True:
            t = tasks.claim_next(f"w{n}")
            if not t: break
            got.append(t["id"])
    th = [threading.Thread(target=w, args=(i,)) for i in range(4)]
    [x.start() for x in th]; [x.join() for x in th]
    assert len(got) == 5 and len(set(got)) == 5


def test_retry_then_block_and_stale_recovery(seeded, monkeypatch):
    monkeypatch.setattr(agents, "run_pulse", lambda t: (_ for _ in ()).throw(RuntimeError("boom")))
    tid = tasks.create("PULSE", "x", "", "Medium", "")
    for _ in range(3):
        engine.tick("w"); db.ex("UPDATE tasks SET next_run_at='' WHERE id=?", (tid,))
    t = tasks.get(tid); assert t["status"] == "Blocked" and "Failed after 3 attempts" in t["blocked_reason"]
    t2 = tasks.create("SENTINEL", "y", "", "Medium", "")
    c = tasks.claim_next("dead-worker")
    db.ex("UPDATE tasks SET locked_at='2020-01-01T00:00:00+02:00' WHERE id=?", (c["id"],))
    assert tasks.recover_stale() == 1 and tasks.get(c["id"])["status"] == "Queued"


def test_priority_ordering(fresh):
    tasks.create("PULSE", "low", "", "Low", ""); tasks.create("SENTINEL", "crit", "", "Critical", "")
    assert tasks.claim_next("w")["title"] == "crit"


def test_dedupe_key(fresh):
    a = tasks.create("ATLAS", "d", "", "High", "", kind="daily_report", dedupe_key="daily:2026-12-01")
    b = tasks.create("ATLAS", "d", "", "High", "", kind="daily_report", dedupe_key="daily:2026-12-01")
    assert a == b and len(tasks.all_tasks()) == 1


def test_validation_of_task_input(fresh):
    for bad in (dict(agent="NOBODY", title="x"), dict(agent="PULSE", title=""), dict(agent="PULSE", title="x", priority="Urgent"), dict(agent="PULSE", title="x", deadline="tomorrow")):
        with pytest.raises(ValueError): tasks.create(**{"description": "", "priority": "Low", "deadline": "", **bad})


def test_sql_injection_is_inert(fresh):
    tid = tasks.create("PULSE", "x'); DROP TABLE tasks;--", "' OR 1=1 --", "Low", "")
    assert tasks.get(tid)["title"].startswith("x'); DROP") and db.q1("SELECT COUNT(*) n FROM tasks")["n"] == 1


# ---------------- chat grounded in the DB
def test_chat_answers_match_database(seeded):
    pid = tasks.create("ATLAS", "Complete audit", "", "High", "", kind="project"); drain()
    df = energy.load(); s = energy.summary(df)
    a, _ = chat.answer("What is our estimated carbon footprint?")
    assert f"{energy.carbon_kg(df):,.1f}" in a
    a, _ = chat.answer("What are our potential energy savings?")
    tot = sum(r["est_kwh_saving"] for r in db.q("SELECT est_kwh_saving FROM recommendations"))
    assert f"{tot:,.1f}" in a
    a, src = chat.answer("How many tasks are currently running?"); assert "**0**" in a
    a, _ = chat.answer("Which employee completed the most tasks this week?"); assert "completed the most" in a


def test_chat_blocked_tasks_report_real_reason(fresh):
    tid = tasks.create("PULSE", "a", "", "High", ""); drain()
    a, src = chat.answer("Which tasks are blocked and why?")
    assert tid in a and "No energy data" in a and tid in src


def test_chat_does_not_fabricate_without_data(fresh):
    for q in ("How much electricity was consumed today?", "What is our estimated carbon footprint?", "What are our potential energy savings?", "What energy anomalies were detected today?"):
        a, _ = chat.answer(q)
        assert any(w in a.lower() for w in ("no energy", "not produced", "no readings", "not have produced", "no anomaly", "has not")), a
        assert not any(ch.isdigit() for ch in a.replace("T-", "")), a


def test_chat_creates_tasks(fresh):
    a, tid = chat.answer("Assign ORACLE a seven-day energy demand forecast due tomorrow")
    t = tasks.get(tid); assert t["agent"] == "ORACLE" and t["status"] == "Queued"
    assert t["deadline"] == (dt.date.fromisoformat(db.today()) + dt.timedelta(days=1)).isoformat()
    a, tid = chat.answer("Ask SENTINEL to analyze the uploaded electricity consumption dataset"); assert tasks.get(tid)["agent"] == "SENTINEL"
    a, tid = chat.answer("Assign ATLAS a complete monthly energy efficiency audit"); assert tasks.get(tid)["kind"] == "project"
    a, tid = chat.answer("Assign the Content Writer to write posts urgent")  # not an energy employee -> default to ATLAS chat agent
    n = len(tasks.all_tasks()); chat.answer("Tell me which tasks are blocked?"); assert len(tasks.all_tasks()) == n


def test_chat_history_persists(fresh):
    chat.ask(1, "ATLAS", "How many tasks are currently running?")
    h = chat.history("ATLAS"); assert [x["role"] for x in h] == ["user", "assistant"]


# ---------------- auth
def test_auth_hash_lockout(fresh, monkeypatch):
    monkeypatch.setenv("BOSS_USER", "boss"); monkeypatch.setenv("BOSS_PASSWORD", "S3cret-pass!")
    auth.bootstrap_boss()
    row = db.q1("SELECT * FROM users"); assert "S3cret" not in row["password_hash"] and row["password_hash"].startswith("scrypt$")
    assert auth.login("boss", "S3cret-pass!")[0]
    for _ in range(5): assert auth.login("boss", "bad")[0] is None
    u, msg = auth.login("boss", "S3cret-pass!"); assert u is None and "locked" in msg


# ---------------- Sheets / email (no network)
def test_ledger_has_required_columns_and_one_row_per_task(seeded):
    tasks.create("PULSE", "a", "", "High", "2026-12-31"); tasks.create("ATLAS", "b", "", "Low", "", kind="project")
    rows = sheets.ledger_rows()
    for col in ["Task ID", "Timestamp", "Assigned By", "Agent Name", "Task Description", "Priority", "Status", "Output / Result Link", "Completion Time"]:
        assert col in rows[0]
    ids = [r[0] for r in rows[1:]]; assert len(ids) == len(set(ids)) == 2
    drain(); rows2 = sheets.ledger_rows(); assert {r[6] for r in rows2[1:]} <= {"Queued", "In Progress", "Blocked", "Completed"}
    assert sheets.sync()[0] is False  # not configured: reported honestly


def test_email_sent_once_per_day_and_retry(seeded, monkeypatch):
    monkeypatch.setenv("SMTP_USER", "a@b.c"); monkeypatch.setenv("SMTP_PASSWORD", "x"); monkeypatch.setenv("BOSS_EMAIL", "boss@b.c")
    sent = []
    monkeypatch.setattr(mailer, "_smtp_send", lambda s, m, to: sent.append((s, to, m)))
    assert mailer.send_daily("2026-12-01") == "sent"
    assert mailer.send_daily("2026-12-01") == "sent" and len(sent) == 1   # duplicate prevented
    # failure then backoff
    def boom(*a): raise OSError("smtp down")
    monkeypatch.setattr(mailer, "_smtp_send", boom)
    assert mailer.send_daily("2026-12-02") == "failed"
    assert mailer.send_daily("2026-12-02") == "waiting_retry"
    db.ex("UPDATE email_logs SET next_attempt_at='' WHERE report_date='2026-12-02'")
    monkeypatch.setattr(mailer, "_smtp_send", lambda s, m, to: sent.append((s, to, m)))
    assert mailer.send_daily("2026-12-02") == "sent"
    body = sent[0][2]
    for must in ("Task summary", "Employee KPIs", "Energy", "anomalies", "Estimated savings", "recommendations"):
        assert must.lower() in body.lower()


def test_daily_report_task_scheduled_once(seeded, monkeypatch):
    monkeypatch.setenv("DAILY_EMAIL_TIME", "00:00")
    a = engine.schedule_reports(); b = engine.schedule_reports(); assert a == b
    drain(); assert tasks.get(a)["status"] == "Completed"
    r = db.q1("SELECT body_md FROM reports WHERE kind='daily'"); assert "Employee KPIs" in r["body_md"]
    for ag in config.ROLES: assert ag in r["body_md"]


def test_reports_download(seeded):
    tasks.create("ATLAS", "audit", "", "High", "", kind="project"); drain()
    assert reports.report_pdf("management")[:4] == b"%PDF"
    assert "employee" in reports.report_csv("employees").splitlines()[0]
    assert reports.report_csv("recommendations").count("\n") >= 2
