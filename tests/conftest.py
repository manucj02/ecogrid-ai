import os, sys, pathlib, pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "SHEET_ID", "GOOGLE_SERVICE_ACCOUNT_JSON", "BREVO_API_KEY", "SHEET_WEBHOOK_URL", "SHEET_WEBHOOK_TOKEN", "SMTP_USER", "SMTP_PASSWORD", "BOSS_EMAIL"):
    os.environ.pop(k, None)
os.environ["LLM_PROVIDER"] = "none"


@pytest.fixture()
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from ecogrid import db, agency
    db.connect(); agency.register()
    return db


@pytest.fixture()
def seeded(fresh):
    from ecogrid import energy, synthetic
    clean, rep = energy.validate(synthetic.generate(days=60, end="2026-11-30"))
    energy.save_dataset("synthetic", clean, rep, synthetic=True)
    return fresh
