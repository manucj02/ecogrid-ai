"""Continuously running agency worker: executes queued tasks, audits, syncs Sheets, sends the daily email.

Independent of the dashboard. Safe to restart: stale tasks are recovered and all actions are idempotent.
"""
import logging, os, time, signal
from ecogrid import db, engine, sheets, mailer, auth, agency, tasks, config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")
RUN = True


def stop(*_):
    global RUN
    RUN = False


def cycle():
    db.setting("worker_heartbeat", value=db.now())
    did = False
    while engine.tick():  # drain runnable tasks
        did = True
    daily_id = engine.schedule_reports()
    if daily_id:
        t = tasks.get(daily_id)
        late = db.now_dt().strftime("%H:%M") > _plus_minutes(config.daily_email_time(), 30)
        if t and (t["status"] == "Completed" or (late and t["status"] in ("Blocked", "Queued"))):
            res = mailer.send_daily()
            if res in ("sent", "failed", "gave_up"):
                db.setting("email_status", value=f"{res} at {db.now()}")
    ok, msg = sheets.sync() if sheets.configured() else (False, "Not configured")
    db.setting("sheet_status", value=("OK: " if ok else "ERROR/NOT SET: ") + msg)
    return did


def _plus_minutes(hhmm, n):
    h, m = map(int, hhmm.split(":")); tot = h * 60 + m + n
    return f"{(tot // 60) % 24:02d}:{tot % 60:02d}"


def main():
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    db.connect(); auth.bootstrap_boss(); agency.register()
    log.info("EcoGrid worker started as %s", engine.WORKER_ID)
    while RUN:
        try:
            cycle()
        except Exception:
            log.exception("worker cycle failed (continuing)")
        time.sleep(float(os.getenv("WORKER_POLL_SECONDS", "5")))
    log.info("worker stopped")


if __name__ == "__main__":
    main()
