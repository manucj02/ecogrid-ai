"""Google Sheets ledger mirror. The database is the source of truth.

Two modes (no card needed for the first): (1) Apps Script web app on the Sheet: set SHEET_WEBHOOK_URL + SHEET_WEBHOOK_TOKEN;
(2) Google service account: set SHEET_ID + GOOGLE_SERVICE_ACCOUNT_JSON.

Idempotent: the full ledger is rewritten from the DB (keyed by Task ID), so duplicate rows are impossible and
status changes appear on the next sync. A content hash skips writes when nothing changed. Retries with back-off.
"""
import hashlib, json, time
from . import db, config, tasks

WS_TITLE = "Ledger"
COLUMNS = ["Task ID", "Timestamp", "Assigned By", "Agent Name", "Task Description", "Priority", "Status", "Output / Result Link", "Completion Time",
           "Task Title", "Deadline", "Start Time", "Parent Task ID", "Blocked Reason", "Last Updated", "KPI Summary"]


def mode():
    if config.env("SHEET_WEBHOOK_URL") and config.env("SHEET_WEBHOOK_TOKEN"): return "webhook"
    if config.env("SHEET_ID") and config.env("GOOGLE_SERVICE_ACCOUNT_JSON"): return "service_account"
    return ""


def configured():
    return bool(mode())


def _post(payload):
    """POST JSON to the Apps Script web app (it answers via a redirect, which urllib follows)."""
    import urllib.request
    body = json.dumps({**payload, "token": config.env("SHEET_WEBHOOK_TOKEN")}).encode()
    req = urllib.request.Request(config.env("SHEET_WEBHOOK_URL"), data=body, headers={"Content-Type": "text/plain;charset=utf-8"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode())
    if not d.get("ok"):
        raise RuntimeError(d.get("error", "webhook refused the request"))
    return d


def ledger_rows():
    out = [COLUMNS]
    base = config.public_url()
    for t in sorted(tasks.all_tasks(), key=lambda x: x["id"]):
        o = db.q1("SELECT summary,payload FROM outputs WHERE task_id=? ORDER BY id DESC LIMIT 1", (t["id"],))
        kpi = ""
        if o:
            try: kpi = json.dumps(json.loads(o["payload"]).get("kpis", {}))[:500]
            except Exception: pass
        link = f"{base}/?task={t['id']}" if base and o else (f"task {t['id']} output stored in database" if o else "")
        out.append([t["id"], t["created_at"], t["assigned_by"], t["agent"], (t["description"] or t["title"])[:2000], t["priority"], t["status"], link,
                    t["completed_at"], t["title"], t["deadline"], t["started_at"], t["parent_id"], t["blocked_reason"], t["updated_at"], kpi])
    return out


def _client():
    import gspread
    info = json.loads(config.env("GOOGLE_SERVICE_ACCOUNT_JSON"))
    return gspread.service_account_from_dict(info)


def sync(force=False, retries=3):
    """Returns (ok, message). Writes a sync_logs row either way."""
    if not configured():
        return False, "Not configured (set SHEET_WEBHOOK_URL + SHEET_WEBHOOK_TOKEN, or SHEET_ID + GOOGLE_SERVICE_ACCOUNT_JSON)"
    rows = ledger_rows()
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if not force and db.setting("sheet_hash") == digest:
        return True, "No changes"
    err = None
    for attempt in range(1, retries + 1):
        try:
            if mode() == "webhook":
                _post({"action": "write", "rows": rows})
            else:
                sh = _client().open_by_key(config.env("SHEET_ID"))
                try: ws = sh.worksheet(WS_TITLE)
                except Exception: ws = sh.add_worksheet(WS_TITLE, rows=max(1000, len(rows) + 100), cols=len(COLUMNS))
                if ws.row_count < len(rows) + 50: ws.resize(rows=len(rows) + 200)
                ws.clear()
                ws.update(range_name="A1", values=rows, value_input_option="RAW")
                ws.freeze(rows=1)
            db.setting("sheet_hash", value=digest)
            db.ex("INSERT INTO sync_logs(target,ts,status,rows_written,detail) VALUES('google_sheets',?,?,?,?)", (db.now(), "ok", len(rows) - 1, f"attempt {attempt}"))
            return True, f"Synced {len(rows) - 1} tasks at {db.now()}"
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:300]}"
            time.sleep(min(2 ** attempt, 10))
    db.ex("INSERT INTO sync_logs(target,ts,status,rows_written,detail) VALUES('google_sheets',?,?,?,?)", (db.now(), "error", 0, err))
    return False, err


def verify():
    """Read back the ledger and compare Task IDs with the DB (used by the System page / acceptance test)."""
    if not configured(): return False, "Not configured"
    try:
        if mode() == "webhook":
            sheet_ids = _post({"action": "read"}).get("ids", [])
        else:
            ws = _client().open_by_key(config.env("SHEET_ID")).worksheet(WS_TITLE)
            sheet_ids = [r[0] for r in ws.get_all_values()[1:] if r and r[0]]
        db_ids = [t["id"] for t in tasks.all_tasks()]
        return sorted(sheet_ids) == sorted(db_ids), f"sheet rows={len(sheet_ids)}, database tasks={len(db_ids)}, duplicates={len(sheet_ids) - len(set(sheet_ids))}"
    except Exception as e:
        return False, str(e)[:300]
