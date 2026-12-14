"""Daily email. Logged, retried, duplicate-proof, plus manual test email.

Two transports:
  1. Brevo HTTPS API (BREVO_API_KEY): needed on hosts that block SMTP ports, e.g. Railway Free/Trial/Hobby plans.
  2. SMTP (Gmail app password, or any provider): port 465 uses SSL, any other port (e.g. 587) uses STARTTLS.
SMTP_FROM sets the visible sender (defaults to SMTP_USER). The API key wins when both are set."""
import re, json, smtplib, urllib.request, urllib.error, datetime as dt
from email.message import EmailMessage
from html import escape
from . import db, config, reports

MAX_ATTEMPTS = 5


def transport():
    if config.env("BREVO_API_KEY") and config.env("SMTP_FROM"): return "brevo_api"
    if config.env("SMTP_USER") and config.env("SMTP_PASSWORD"): return "smtp"
    return ""


def configured():
    return bool(transport() and config.env("BOSS_EMAIL"))


def md_to_html(md):
    out = []
    for l in md.splitlines():
        e = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(l))
        if l.startswith("# "): out.append(f"<h1 style='color:#0b3d2e'>{e[2:]}</h1>")
        elif l.startswith("## "): out.append(f"<h2 style='color:#0f6b4f;border-bottom:1px solid #ddd'>{e[3:]}</h2>")
        elif l.startswith("### "): out.append(f"<h3>{e[4:]}</h3>")
        elif l.startswith("- "): out.append(f"<li>{e[2:]}</li>")
        elif l.strip(): out.append(f"<p>{e}</p>")
    return "<div style='font-family:Arial,sans-serif;max-width:760px'>" + "\n".join(out) + "</div>"


def _api_send(subject, md, to):
    body = {"sender": {"email": config.env("SMTP_FROM"), "name": config.env("MAIL_FROM_NAME", "EcoGrid AI")},
            "to": [{"email": to}], "subject": subject, "htmlContent": md_to_html(md)}
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(body).encode(), method="POST",
                                 headers={"api-key": config.env("BREVO_API_KEY"), "content-type": "application/json", "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Brevo API {e.code}: {e.read().decode(errors='replace')[:200]}")


def _smtp_send(subject, md, to):
    if transport() == "brevo_api":
        return _api_send(subject, md, to)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, config.env("SMTP_FROM") or config.env("SMTP_USER"), to
    msg.set_content(md)
    msg.add_alternative(md_to_html(md), subtype="html")
    host, port = config.env("SMTP_HOST", "smtp.gmail.com"), int(config.env("SMTP_PORT", "465"))
    if port == 465:
        s = smtplib.SMTP_SSL(host, port, timeout=30)
    else:
        s = smtplib.SMTP(host, port, timeout=30)
        s.ehlo(); s.starttls(); s.ehlo()
    with s:
        s.login(config.env("SMTP_USER"), config.env("SMTP_PASSWORD"))
        s.send_message(msg)


def send_daily(report_date=None):
    """Send today's ATLAS daily report once. Safe to call repeatedly / from multiple processes."""
    report_date = report_date or db.today()
    if not configured():
        return "not_configured"
    now = db.now()
    with db.tx() as c:
        row = c.execute("SELECT * FROM email_logs WHERE kind='daily' AND report_date=?", (report_date,)).fetchone()
        if row and row["status"] in ("sent", "sending"):
            return row["status"]
        if row and row["next_attempt_at"] and row["next_attempt_at"] > now:
            return "waiting_retry"
        if row and row["attempts"] >= MAX_ATTEMPTS:
            return "gave_up"
        if row:
            c.execute("UPDATE email_logs SET status='sending', attempts=attempts+1 WHERE id=?", (row["id"],)); eid = row["id"]
        else:
            eid = c.execute("INSERT INTO email_logs(kind,report_date,recipient,subject,status,attempts,created_at) VALUES('daily',?,?,?,'sending',1,?)",
                            (report_date, config.env("BOSS_EMAIL"), f"EcoGrid AI daily agency report {report_date}", now)).lastrowid
    rep = db.q1("SELECT body_md FROM reports WHERE kind='daily' AND period_key=? ORDER BY id DESC LIMIT 1", (report_date,))
    md = rep["body_md"] if rep else reports.render_markdown(reports.agency_data("daily", report_date))
    try:
        _smtp_send(f"EcoGrid AI daily agency report {report_date}", md, config.env("BOSS_EMAIL"))
        db.ex("UPDATE email_logs SET status='sent', sent_at=?, error='' WHERE id=?", (db.now(), eid))
        return "sent"
    except Exception as e:
        nxt = (db.now_dt() + dt.timedelta(minutes=10)).isoformat(timespec="seconds")
        db.ex("UPDATE email_logs SET status='failed', error=?, next_attempt_at=? WHERE id=?", (f"{type(e).__name__}: {str(e)[:300]}", nxt, eid))
        return "failed"


def send_test():
    """Manual test email (not deduplicated). Returns (ok, message)."""
    if not configured():
        return False, "Email not configured: set BREVO_API_KEY + SMTP_FROM (or SMTP_USER + SMTP_PASSWORD) and BOSS_EMAIL"
    to = config.env("BOSS_EMAIL"); subj = f"EcoGrid AI test email {db.now()}"
    eid = db.q1("SELECT 1")  # noqa
    log = db.ex("INSERT INTO email_logs(kind,report_date,recipient,subject,status,attempts,created_at) VALUES('test',?,?,?,'sending',1,?)", (db.today(), to, subj, db.now()))
    last = db.q1("SELECT id FROM email_logs ORDER BY id DESC LIMIT 1")["id"]
    try:
        _smtp_send(subj, reports.render_markdown(reports.agency_data("daily")), to)
        db.ex("UPDATE email_logs SET status='sent', sent_at=? WHERE id=?", (db.now(), last))
        return True, f"Test email sent to {to}"
    except Exception as e:
        db.ex("UPDATE email_logs SET status='failed', error=? WHERE id=?", (f"{type(e).__name__}: {str(e)[:300]}", last))
        return False, f"{type(e).__name__}: {str(e)[:300]}"
