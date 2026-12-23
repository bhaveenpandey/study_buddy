import json
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from streamlit.testing.v1 import AppTest

from core import activity, llm_client
from modules.member1 import auth
from modules.member2 import repository
from modules.member4 import history
from modules.member3.generator import source_hash
from modules.member3.retriever import validated_notes

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "test-passphrase"
TEXT = "Orchard field observations. " + " ".join(
    f"Plot {i} records apple tree growth and rainfall for orchard sector{i}." for i in range(24)
)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(repository, "DATA", tmp_path)
    monkeypatch.setattr(repository, "DB", tmp_path / "runtime/library.sqlite3")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_MODEL", "test")
    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    sdk = MagicMock()
    monkeypatch.setattr(llm_client, "OpenAI", sdk)
    create = sdk.return_value.__enter__.return_value.chat.completions.create

    def respond(**kwargs):
        prompt = kwargs["messages"][-1]["content"]
        assert "Orchard field observations" in prompt
        if kwargs["response_format"]["json_schema"]["name"] == "quiz":
            result = {"questions": [
                dict(id=i, type="mcq", topic="Orchard", question=f"What grows on plot {i}?",
                     options=["Apples", "Pears", "Corn", "Rye"], answer="Apples",
                     explanation="Apple trees grow there.") for i in range(1, 6)]}
        else:
            result = dict(summary="Apple tree growth", key_concepts=["rainfall"],
                          flashcards=[dict(front=f"Plot {i}?", back="Apple tree", topic="Orchard")
                                      for i in range(8)])
        return Mock(choices=[Mock(message=Mock(content=json.dumps(result)))])

    create.side_effect = respond
    return create


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception, app.exception
    assert not app.error, app.error


def fill(app, label, value):
    next(w for w in app.text_input if w.label == label).set_value(value)


def test_identity_and_history_isolation(isolated):
    first = auth.register("Ada", "Ada@example.com", PASSWORD, local=True)
    assert auth.authenticate("ada@example.com", "wrong", local=True) is None
    assert auth.authenticate("ADA@example.com", PASSWORD, local=True) == first
    with pytest.raises(ValueError):
        auth.register("Other", "ADA@example.com", PASSWORD, local=True)
    second = auth.register("Sam", "sam@example.com", PASSWORD, local=True)
    row = dict(attempt_id="a1", user_id=first["id"], submitted_at="2026-01-10")
    history.save(first["id"], row)
    history.save(first["id"], row)
    assert history.load(first["id"]) == [row]
    assert history.load(second["id"]) == []
    with pytest.raises(ValueError):
        history.save(second["id"], row)


def test_complete_journey(isolated):
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.radio[0].set_value("Sign up").run()
    fill(app, "Name", "Ada")
    fill(app, "Email", "ada@example.com")
    fill(app, "Password", PASSWORD)
    click(app, "Sign up")
    uid = app.session_state["student"]["id"]
    assert app.metric[0].value == "0"
    click(app, "Notes Library")
    click(app, "Add note")
    app.file_uploader[0].set_value(("orchard.txt", TEXT.encode(), "text/plain")).run()
    fill(app, "Title", "Field log")
    fill(app, "Subject", "Botany")
    click(app, "Save note")
    row, = repository.list_notes(uid, subject="Botany")
    assert repository.get_note(row["id"], "other") is None
    app.selectbox[0].select("Botany").run()
    click(app, "Study AI")
    assert app.selectbox[0].value == "Botany"
    click(app, "Generate Study Pack")
    pack_key = "study:" + source_hash(validated_notes([row])[0])
    assert pack_key in app.session_state
    click(app, "Reveal answer")
    assert "Apple tree" in [t.value for t in app.text]
    assert activity.recent(uid)[0][0] == row["id"]
    assert activity.recent("other") == []
    click(app, "Quiz & Practice")
    app.selectbox[0].select("Botany").run()
    app.selectbox[1].select_index(1).run()
    click(app, "Start Quiz")
    for i in range(5):
        app.radio[0].set_value("Apples").run()
        click(app, "Next" if i < 4 else "Submit Quiz")
    assert isolated.call_count == 2
    assert history.load(uid)[0]["score"] == 5
    click(app, "Results")
    assert app.metric[0].value == "5 / 5"
    click(app, "Dashboard")
    assert [m.value for m in app.metric[:3]] == ["1", "1", "100.0%"]
    click(app, "Profile")
    click(app, "Logout")
    assert app.session_state["student"] is None and "m4_last_result" not in app.session_state
    assert pack_key not in app.session_state
    fill(app, "Email", "ada@example.com")
    fill(app, "Password", PASSWORD)
    click(app, "Log in")
    assert app.metric[1].value == "1"
    assert activity.recent(uid)[0][0] == row["id"]
    assert activity.recent("other") == []
    click(app, "Quiz & Practice")
    app.selectbox[0].select("Botany").run()
    click(app, "Start Quiz")
    app.session_state["m4_active_quiz"]["started_at"] -= 5000
    app.run()
    assert not app.radio
    click(app, "Submit Quiz")
    assert all(q["timed_out"] for q in history.load(uid)[-1]["per_question"])
