"""SQLite persistence layer (WAL mode, parameterized queries only).

SQLite on a persistent volume is used for the small deployment the assignment
describes. All access goes through this module so a PostgreSQL port only has to
replace `connect()` and the few `INSERT OR` statements.
"""
import json
import sqlite3
import datetime as dt
import threading
from contextlib import contextmanager
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'boss', created_at TEXT NOT NULL, failed_logins INTEGER DEFAULT 0, locked_until TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS employees(
  name TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, reports_to TEXT, kit_path TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS datasets(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, uploaded_at TEXT NOT NULL, rows_total INTEGER, rows_valid INTEGER,
  rows_rejected INTEGER, is_synthetic INTEGER DEFAULT 0, active INTEGER DEFAULT 1, notes TEXT DEFAULT '', sha256 TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS readings(
  id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
  ts TEXT NOT NULL, site TEXT NOT NULL, meter_id TEXT NOT NULL, kwh REAL NOT NULL,
  tariff REAL, emission_factor REAL, factor_source TEXT DEFAULT '', UNIQUE(dataset_id, ts, site, meter_id));
CREATE INDEX IF NOT EXISTS ix_readings_ds ON readings(dataset_id, ts);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL,
  priority TEXT NOT NULL, status TEXT NOT NULL, assigned_by TEXT NOT NULL, created_at TEXT NOT NULL,
  deadline TEXT DEFAULT '', started_at TEXT DEFAULT '', completed_at TEXT DEFAULT '', parent_id TEXT DEFAULT '',
  blocked_reason TEXT DEFAULT '', attempts INTEGER DEFAULT 0, max_attempts INTEGER DEFAULT 3, locked_by TEXT DEFAULT '',
  locked_at TEXT DEFAULT '', next_run_at TEXT DEFAULT '', dataset_id INTEGER, kind TEXT DEFAULT 'analysis',
  dedupe_key TEXT, updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tasks_dedupe ON tasks(dedupe_key) WHERE dedupe_key IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_tasks_child ON tasks(parent_id, agent) WHERE parent_id<>'';
CREATE TABLE IF NOT EXISTS task_deps(task_id TEXT NOT NULL, depends_on TEXT NOT NULL, PRIMARY KEY(task_id, depends_on));
CREATE TABLE IF NOT EXISTS task_events(
  id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, ts TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, detail TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_events_task ON task_events(task_id);
CREATE TABLE IF NOT EXISTS outputs(
  id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, agent TEXT NOT NULL, kind TEXT NOT NULL, summary TEXT NOT NULL,
  payload TEXT NOT NULL, created_at TEXT NOT NULL, dataset_id INTEGER);
CREATE INDEX IF NOT EXISTS ix_outputs_task ON outputs(task_id);
CREATE TABLE IF NOT EXISTS energy_forecasts(
  id INTEGER PRIMARY KEY, task_id TEXT, dataset_id INTEGER, site TEXT, horizon_days INTEGER, target_date TEXT,
  predicted_kwh REAL, model TEXT, mae REAL, rmse REAL, validated INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS energy_anomalies(
  id INTEGER PRIMARY KEY, task_id TEXT, dataset_id INTEGER, site TEXT, ts TEXT, kind TEXT, severity TEXT,
  observed_kwh REAL, expected_kwh REAL, wasted_kwh REAL, score REAL, detail TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS recommendations(
  id INTEGER PRIMARY KEY, task_id TEXT, dataset_id INTEGER, title TEXT, category TEXT, detail TEXT,
  est_kwh_saving REAL, est_eur_saving REAL, assumptions TEXT, priority_rank INTEGER,
  approval_status TEXT DEFAULT 'Pending human approval', created_at TEXT);
CREATE TABLE IF NOT EXISTS carbon_calcs(
  id INTEGER PRIMARY KEY, task_id TEXT, dataset_id INTEGER, site TEXT, period TEXT, kwh REAL, kg_co2e REAL,
  factor_kg_per_kwh REAL, factor_source TEXT, factor_units TEXT DEFAULT 'kg CO2e/kWh', created_at TEXT);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY, task_id TEXT, kind TEXT NOT NULL, period_key TEXT, title TEXT, body_md TEXT,
  data_json TEXT, created_at TEXT, dataset_id INTEGER);
CREATE TABLE IF NOT EXISTS chat_history(
  id INTEGER PRIMARY KEY, user_id INTEGER, agent TEXT NOT NULL, role TEXT NOT NULL, message TEXT NOT NULL,
  sources TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS email_logs(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, report_date TEXT, recipient TEXT, subject TEXT, status TEXT NOT NULL,
  attempts INTEGER DEFAULT 0, error TEXT DEFAULT '', created_at TEXT NOT NULL, sent_at TEXT DEFAULT '', next_attempt_at TEXT DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS ux_email_daily ON email_logs(kind, report_date) WHERE kind='daily';
CREATE TABLE IF NOT EXISTS sync_logs(
  id INTEGER PRIMARY KEY, target TEXT NOT NULL, ts TEXT NOT NULL, status TEXT NOT NULL, rows_written INTEGER DEFAULT 0, detail TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

_init_lock = threading.Lock()
_inited = set()


def now_dt():
    return dt.datetime.now(config.TZ)


def now():
    return now_dt().isoformat(timespec="seconds")


def today():
    return now()[:10]


def connect():
    path = config.db_path()
    key = str(Path(path).resolve())
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=30000")
    with _init_lock:
        if key not in _inited:
            c.executescript(SCHEMA)
            _inited.add(key)
    return c


@contextmanager
def tx(immediate=True):
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield c
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    finally:
        c.close()


def q(sql, args=()):
    c = connect()
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def q1(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def ex(sql, args=()):
    with tx() as c:
        return c.execute(sql, args).rowcount


def setting(key, default="", value=None):
    if value is not None:
        ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
        return str(value)
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def bump_dirty():
    """Signal the sync loop that the ledger changed."""
    with tx() as c:
        c.execute("INSERT INTO settings(key,value) VALUES('ledger_version','1') ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1")


def j(o):
    return json.dumps(o, default=str, ensure_ascii=False)
