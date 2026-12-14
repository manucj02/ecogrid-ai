"""Apps Script (free, no Google Cloud) ledger mode. The web call is mocked; the real script is docs/apps_script_ledger.gs."""
from ecogrid import sheets, tasks


def test_webhook_sync_and_verify(seeded, monkeypatch):
    monkeypatch.setenv("SHEET_WEBHOOK_URL", "https://script.google.com/macros/s/FAKE/exec")
    monkeypatch.setenv("SHEET_WEBHOOK_TOKEN", "secret")
    assert sheets.mode() == "webhook" and sheets.configured()
    tasks.create("PULSE", "Webhook test task")
    sent = []

    def fake_post(payload):
        sent.append(payload)
        if payload["action"] == "read":
            return {"ok": True, "ids": [r[0] for r in sheets.ledger_rows()[1:]]}
        return {"ok": True}

    monkeypatch.setattr(sheets, "_post", fake_post)
    ok, msg = sheets.sync(force=True)
    assert ok, msg
    assert sent[0]["action"] == "write" and sent[0]["rows"][0][0] == "Task ID" and len(sent[0]["rows"]) >= 2
    ok, msg = sheets.verify()
    assert ok and "duplicates=0" in msg
    assert sheets.sync()[1] == "No changes"          # hash skip


def test_webhook_error_is_reported(seeded, monkeypatch):
    monkeypatch.setenv("SHEET_WEBHOOK_URL", "https://script.google.com/macros/s/FAKE/exec")
    monkeypatch.setenv("SHEET_WEBHOOK_TOKEN", "secret")
    monkeypatch.setattr(sheets.time, "sleep", lambda s: None)
    monkeypatch.setattr(sheets, "_post", lambda p: (_ for _ in ()).throw(RuntimeError("bad token")))
    ok, msg = sheets.sync(force=True, retries=2)
    assert not ok and "bad token" in msg
