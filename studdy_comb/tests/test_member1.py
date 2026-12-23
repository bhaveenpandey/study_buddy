"""Member 1 checks without contacting Neon or changing saved data."""

from unittest.mock import MagicMock, patch
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.db import get_connection
from modules.member1.auth import AuthenticationDatabaseError, authenticate, hash_password
from modules.member1.dashboard import summarize


def test_authenticate_valid_invalid_and_parameterized_lookup():
    cursor = MagicMock()
    cursor.fetchone.return_value = (7, "student@example.com", "Student", hash_password("123"))
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    with patch("modules.member1.auth.get_connection", return_value=connection):
        assert authenticate("student@example.com", "123")["id"] == 7
        assert authenticate("student@example.com", "wrong") is None
        cursor.fetchone.return_value = None
        assert authenticate("unknown@example.com", "123") is None
    assert cursor.execute.call_args.args[1] == ("unknown@example.com",)


def test_missing_configuration_and_database_error(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(RuntimeError, match="DATABASE_URL is missing"):
        get_connection()
    with patch("modules.member1.auth.get_connection", side_effect=RuntimeError("missing")):
        with pytest.raises(AuthenticationDatabaseError):
            authenticate("student@example.com", "123")


def test_dashboard_empty_and_inconsistent_results():
    assert summarize([], [])["average_score"] is None
    attempt = {"correct": 3, "total": 5, "topic_results": [{"topic": "Math", "correct": 3, "total": 5}]}
    assert summarize([1], [attempt])["average_score"] == 60
    bad = {**attempt, "topic_results": [{"topic": "Math", "correct": 2, "total": 5}]}
    with pytest.raises(ValueError, match="do not match"):
        summarize([], [bad])


def test_login_logout_and_page_protection(tmp_path, monkeypatch):
    from modules.member2 import repository
    monkeypatch.setattr(repository, "DATA", tmp_path)
    monkeypatch.setattr(repository, "DB", tmp_path / "runtime/library.sqlite3")
    with patch("modules.member1.login.authenticate", return_value={"id": 7, "email": "student@example.com", "name": "Student"}):
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
        assert [button.label for button in app.button] == ["Log in"]
        app.text_input[0].set_value("student@example.com")
        app.text_input[1].set_value("123")
        app.button[0].click().run()
        assert app.session_state["student"]["id"] == 7
        next(button for button in app.button if button.label == "Logout").click().run()
        assert app.session_state["student"] is None
        assert [button.label for button in app.button] == ["Log in"]
