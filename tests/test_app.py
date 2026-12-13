"""Headless UI smoke tests with Streamlit AppTest: login gate and every page renders without exceptions."""
import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "ui.db")); monkeypatch.setenv("BOSS_USER", "boss"); monkeypatch.setenv("BOSS_PASSWORD", "UiTest-pass-1")
    from ecogrid import db, energy, synthetic, tasks, engine
    import streamlit as st
    st.cache_resource.clear()
    db.connect()
    clean, rep = energy.validate(synthetic.generate(days=45, end="2026-11-30")); energy.save_dataset("s", clean, rep, synthetic=True)
    tasks.create("ATLAS", "audit", "", "High", "", kind="project")
    for _ in range(30):
        if not engine.tick("t"): break
    at = AppTest.from_file(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
    return at


def test_login_required_and_wrong_password(app):
    assert not app.exception and any("Sign in" in b.label for b in app.button)
    app.text_input[0].set_value("boss"); app.text_input[1].set_value("wrong"); app.button[0].click().run()
    assert any("Invalid" in e.value for e in app.error)


def test_all_pages_render_after_login(app):
    app.text_input[0].set_value("boss"); app.text_input[1].set_value("UiTest-pass-1"); app.button[0].click().run()
    assert not app.exception
    for page in ["Overview", "Assign Task", "Task Board", "Reports", "AI Chat", "Employees", "Energy Data", "System"]:
        app.session_state["nav"] = page; app.run()
        assert not app.exception, (page, [e.value for e in app.exception])
