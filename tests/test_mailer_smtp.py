"""SMTP transport selection: 465 = SSL, other ports = STARTTLS; SMTP_FROM overrides the sender."""
from ecogrid import mailer


class FakeSMTP:
    log = []
    def __init__(self, host, port, timeout=30): self.log.append(("connect", host, port, type(self).__name__))
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def ehlo(self): self.log.append(("ehlo",))
    def starttls(self): self.log.append(("starttls",))
    def login(self, u, p): self.log.append(("login", u))
    def send_message(self, m): self.log.append(("from", m["From"], "to", m["To"]))

class FakeSSL(FakeSMTP): pass


def _setup(monkeypatch, port):
    FakeSMTP.log = []
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP); monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSSL)
    monkeypatch.setenv("SMTP_HOST", "smtp-relay.brevo.com"); monkeypatch.setenv("SMTP_PORT", str(port))
    monkeypatch.setenv("SMTP_USER", "login@smtp-brevo.com"); monkeypatch.setenv("SMTP_PASSWORD", "x"); monkeypatch.setenv("BOSS_EMAIL", "boss@example.com")


def test_starttls_on_587_and_custom_from(monkeypatch):
    _setup(monkeypatch, 587); monkeypatch.setenv("SMTP_FROM", "me@example.com")
    mailer._smtp_send("s", "# hi", "boss@example.com")
    assert ("starttls",) in FakeSMTP.log and ("connect", "smtp-relay.brevo.com", 587, "FakeSMTP") in FakeSMTP.log
    assert ("from", "me@example.com", "to", "boss@example.com") in FakeSMTP.log


def test_ssl_on_465_default_from(monkeypatch):
    _setup(monkeypatch, 465); monkeypatch.delenv("SMTP_FROM", raising=False)
    mailer._smtp_send("s", "# hi", "boss@example.com")
    assert ("connect", "smtp-relay.brevo.com", 465, "FakeSSL") in FakeSMTP.log and ("starttls",) not in FakeSMTP.log
    assert ("from", "login@smtp-brevo.com", "to", "boss@example.com") in FakeSMTP.log


def test_brevo_api_used_when_key_set(monkeypatch):
    import json
    from ecogrid import mailer
    monkeypatch.setenv("BREVO_API_KEY", "k"); monkeypatch.setenv("SMTP_FROM", "a@b.com")
    seen = {}
    class R:
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def read(s): return b"{}"
    def fake(req, timeout=0):
        seen["url"], seen["key"], seen["body"] = req.full_url, req.headers.get("Api-key"), json.loads(req.data)
        return R()
    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake)
    monkeypatch.setattr(mailer.smtplib, "SMTP", lambda *a, **k: (_ for _ in ()).throw(AssertionError("SMTP must not be used")))
    mailer._smtp_send("Subj", "# Hi", "boss@x.com")
    assert seen["url"] == "https://api.brevo.com/v3/smtp/email" and seen["key"] == "k"
    assert seen["body"]["sender"]["email"] == "a@b.com" and seen["body"]["to"] == [{"email": "boss@x.com"}]
