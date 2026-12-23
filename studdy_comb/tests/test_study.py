import json
import os
from pathlib import Path
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from core import db, llm_client as client
from modules.member3 import generator as g
from modules.member3.retriever import KnowledgeBaseError, load_notes

STUDY_APP = Path(__file__).parent / "study_app.py"

note = g.Note(note_id="62cb5e68cbc946cfae39ba9cddd130b1", subject="Computer Networks",
              title="Transport Layer and IP Basics", date="2026-12-23",
              source="sample", filename="notes_computer_networks.md",
              warning="", content_hash="a" * 64,
              content="  TCP transport\r\n" + " ".join(f"packet{i}" for i in range(80)) + "\n ")
record = note.model_dump()
record["id"] = record.pop("note_id")


@pytest.fixture
def export(tmp_path, monkeypatch):
    path = tmp_path / "knowledge_base.json"
    path.write_text(json.dumps([record]), encoding="utf-8")
    monkeypatch.setenv("KNOWLEDGE_BASE_PATH", str(path))
    return path


data = dict(summary="TCP and UDP", key_concepts=["TCP"],
            flashcards=[dict(front=f"Question {i}?", back="TCP transport", topic="TCP")
                        for i in range(8)])
valid = json.dumps(data)


@pytest.fixture
def fake(monkeypatch, cache):
    monkeypatch.setattr(g, "request_content", Mock(return_value=valid))
    return g.request_content


@pytest.fixture(autouse=True)
def models(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "mock-model")
    monkeypatch.setenv("GROQ_MODEL", "mock-secondary")


@pytest.fixture
def cache(monkeypatch):
    cache = {}
    monkeypatch.setattr(db, "lookup", cache.get)
    monkeypatch.setattr(db, "save", lambda k, v, c, t: cache.update({k: (c, t)}))
    return cache


@pytest.mark.parametrize("raw", [
    "{", "{}", json.dumps(dict(data, summary=" ")),
    json.dumps(dict(data, flashcards=data["flashcards"][:-1])),
    json.dumps(dict(data, flashcards=[{"front": "a"}] * 8)),
    json.dumps(dict(data, flashcards=[data["flashcards"][0]] * 8)),
])
def test_invalid(fake, raw):
    fake.return_value = raw
    with pytest.raises(g.StudyError):
        g.get_or_generate_study_pack(note)
    assert fake.call_count == 3


def test_repair(fake):
    extra = dict(data["flashcards"][0], front="  QUESTION  0!")
    fake.side_effect = ["oops", json.dumps(dict(data, flashcards=data["flashcards"] + [extra]))]
    assert len(g.generate(note).flashcards) == 8


@pytest.mark.parametrize("text", ["", "short note", "abc !!! " * 100])
def test_short(fake, text):
    with pytest.raises(g.StudyError):
        g.get_or_generate_study_pack(note.model_copy(update={"content": text}))
    fake.assert_not_called()


def test_cache(fake):
    first = g.get_or_generate_study_pack(note)
    assert not first.cache_hit
    assert g.get_or_generate_study_pack(note).cache_hit
    fake.assert_called_once()
    edited = note.model_copy(update={"content": note.content + "!"})
    assert g.get_or_generate_study_pack(edited).source_hash != first.source_hash
    assert fake.call_count == 2
    assert g.weak_overlap(note, first.model_copy(update={"summary": "bananas oranges"}))


def test_pooler_compatible_timeout(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    connect = MagicMock()
    monkeypatch.setattr(db.psycopg, "connect", connect)
    with db.connection() as conn:
        assert "options" not in connect.call_args.kwargs
        assert conn.execute.call_args_list[0].args == ("SET LOCAL statement_timeout = '5s'",)


def test_database_down(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setattr(db.psycopg, "connect", Mock(side_effect=db.psycopg.OperationalError()))
    monkeypatch.setattr(g, "request_content", lambda prompt, **kwargs: valid)
    assert "session only" in " ".join(g.get_or_generate_study_pack(note).warnings)


def test_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_MODEL", "test")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(g.StudyError, match="GROQ_API_KEY"):
        client.request_content("prompt")
    monkeypatch.setenv("GROQ_API_KEY", "mock")
    sdk = Mock(side_effect=client.APITimeoutError(request=Mock(headers={})))
    monkeypatch.setattr(client, "OpenAI", sdk)
    with pytest.raises(g.StudyError, match="timed out"):
        client.request_content("prompt")
    sdk.side_effect = client.APIStatusError("limit", response=Mock(headers={}, request=Mock(headers={}), history=[], next_request=None, status_code=429), body=None)
    with pytest.raises(g.StudyError, match="Rate limit"):
        client.request_content("prompt")


def test_view(fake, export):
    app = AppTest.from_file(str(STUDY_APP), default_timeout=15).run()
    app.button[0].click().run()
    assert not app.exception and app.get("progress")[0].proto.text == "Card 1 of 8"
    assert "TCP transport" not in [item.value for item in app.text]
    next(b for b in app.button if b.label == "Reveal answer").click().run()
    assert "TCP transport" in [item.value for item in app.text]
    next(b for b in app.button if b.label == "Next").click().run()
    assert app.get("progress")[0].proto.text == "Card 2 of 8"
    assert "TCP transport" not in [item.value for item in app.text]
    next(b for b in app.button if b.label == "Previous").click().run()
    assert app.get("progress")[0].proto.text == "Card 1 of 8"
    fake.side_effect = g.StudyError("Timeout")
    app.button[0].click().run()
    assert app.error and app.get("progress") and not app.exception
    assert fake.call_count == 2


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Needs a test PostgreSQL database")
def test_postgres(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setattr(g, "request_content", Mock(return_value=valid))
    source = note.model_copy(update={"note_id": str(uuid4())})
    first = g.get_or_generate_study_pack(source)
    try:
        hit = g.get_or_generate_study_pack(source)
        assert hit.cache_hit and hit.generated_at == first.generated_at
        g.request_content.assert_called_once()
    finally:
        with db.connection() as conn:
            conn.execute("DELETE FROM study_view_packs WHERE source_hash = %s", (first.source_hash,))

def test_sdk_response(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "mock-model")
    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    sdk = MagicMock()
    monkeypatch.setattr(client, "OpenAI", sdk)
    create = sdk.return_value.__enter__.return_value.chat.completions.create
    create.return_value.choices = [Mock(message=Mock(content=valid))]
    assert len(g.generate(note).flashcards) == 8
    assert create.call_args.kwargs["response_format"]["type"] == "json_schema"
    assert sdk.call_args.kwargs["max_retries"] == 0


def test_export_edit(fake, export):
    original, = load_notes()
    assert original == note
    first = g.get_or_generate_study_pack(original)
    export.write_text(json.dumps([dict(record, content=note.content + "edit")]))
    edited, = load_notes()
    assert edited.content_hash == original.content_hash
    second = g.get_or_generate_study_pack(edited)
    assert second.source_hash != first.source_hash and not second.cache_hit
    assert fake.call_count == 2
    assert g.source_hash(note.model_copy(update={"content_hash": "b" * 64})) != first.source_hash


@pytest.mark.parametrize("raw", [None, "", "{", "[]", "{}", '{"DBMS": []}',
                                 '[{"id":"1","subject":"DBMS","title":"Keys"}]',
                                 json.dumps([dict(record, content="  ")])])
def test_bad_export(export, raw):
    if raw is None:
        export.unlink()
    else:
        export.write_text(raw)
    with pytest.raises(KnowledgeBaseError):
        load_notes()
    app = AppTest.from_file(str(STUDY_APP)).run()
    assert app.error and not app.exception and not app.button


def test_nested_selection(fake, export):
    content = note.content + "last paragraph"
    records = [dict(id="db1", content=note.content),
               dict(id="db2", content=content, warning="Check formatting")]
    library = {note.subject: {note.date: {note.title: [record]}},
               "DBMS": {note.date: {"Keys": records}}}
    export.write_text(json.dumps(library))
    assert [n.note_id for n in load_notes()] == [note.note_id, "db1", "db2"]
    app = AppTest.from_file(str(STUDY_APP)).run()
    app.selectbox[0].select("DBMS").run()
    assert len(set(app.selectbox[1].options)) == 2
    app.selectbox[1].select_index(1).run()
    assert not app.expander and all("last paragraph" not in item.value for item in app.text)
    app.button[0].click().run()
    assert fake.call_args.args[0].endswith(json.dumps(content))
    assert app.get("progress")
    records[1]["content"] += "changed"
    export.write_text(json.dumps(library))
    app.run()
    assert not app.get("progress") and not app.exception


def test_live_library_handoff(tmp_path, monkeypatch, fake):
    from modules.member2 import repository

    monkeypatch.setenv("KNOWLEDGE_BASE_PATH", "")
    monkeypatch.setattr(repository, "DATA", tmp_path)
    monkeypatch.setattr(repository, "DB", tmp_path / "runtime/library.sqlite3")
    repository.seed()
    selected = repository.list_notes(subject="Operating Systems")[0]
    app = AppTest.from_file(str(STUDY_APP))
    app.session_state["active_note_id"] = selected["id"]
    app.run()
    assert app.title[0].value == "Study View"
    assert not app.radio and not app.expander
    assert [button.label for button in app.button] == ["Generate Study Pack"]
    assert not app.exception and app.selectbox[0].value == "Operating Systems"
    app.button[0].click().run()
    assert fake.call_args.args[0].endswith(json.dumps(selected["content"], ensure_ascii=False))
    assert app.button[0].label == "Regenerate Study Pack"
    assert not app.expander and all(selected["content"] not in item.value for item in app.text)
    app.button[0].click().run()
    assert fake.call_count == 2 and not app.error and app.get("progress")
    for row in repository.list_notes():
        repository.delete_note(row["id"])
    app.run()
    assert app.info and not app.button and not app.exception


def test_cache_banner_and_failed_repair(fake, export):
    g.get_or_generate_study_pack(note)
    app = AppTest.from_file(str(STUDY_APP)).run()
    app.button[0].click().run()
    fake.assert_called_once()
    assert any("Loaded from cache" in label.value for label in app.caption)
    fake.return_value = "invalid"
    app.button[0].click().run()
    assert fake.call_count == 4 and app.error and app.get("progress")
    assert "TCP and UDP" in [item.value for item in app.text]


def status_error(status):
    response = Mock(headers={}, request=Mock(headers={}), history=[], next_request=None,
                    status_code=status)
    return client.APIStatusError("secret-value", response=response, body=None)


def completion(raw=valid):
    return Mock(choices=[Mock(message=Mock(content=raw))])


@pytest.fixture
def sdk(monkeypatch, cache):
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setenv(name, "secret-value")
    sdk = MagicMock()
    monkeypatch.setattr(client, "OpenAI", sdk)
    return sdk.return_value.__enter__.return_value.chat.completions.create


@pytest.mark.parametrize("failure", [
    status_error(429), status_error(503),
    client.APITimeoutError(request=Mock(headers={})),
    client.APIConnectionError(request=Mock(headers={})),
])
def test_fallback_and_cache(sdk, failure):
    sdk.side_effect = [failure, completion(), completion()]
    first = g.get_or_generate_study_pack(note)
    assert (first.provider, first.model) == ("groq", "mock-secondary")
    cached = g.get_or_generate_study_pack(note)
    assert cached.cache_hit and cached.provider == "groq"
    fresh = g.get_or_generate_study_pack(note, force_refresh=True)
    assert not fresh.cache_hit and fresh.provider == "gemini"
    assert [c.kwargs["model"] for c in sdk.call_args_list] == [
        "mock-model", "mock-secondary", "mock-model"]
    assert sdk.call_args_list[0].kwargs["response_format"] == sdk.call_args_list[1].kwargs["response_format"]


def test_malformed_then_fallback(sdk):
    sdk.side_effect = [completion("{"), completion("{}"), completion()]
    assert g.generate(note).provider == "groq"
    assert [c.kwargs["model"] for c in sdk.call_args_list] == [
        "mock-model", "mock-model", "mock-secondary"]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_error_stops(sdk, status):
    sdk.side_effect = status_error(status)
    with pytest.raises(g.StudyError, match="GEMINI_API_KEY") as error:
        g.get_or_generate_study_pack(note)
    assert "secret-value" not in str(error.value)
    sdk.assert_called_once()


def test_missing_model(sdk, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL")
    with pytest.raises(g.StudyError, match="GEMINI_MODEL"):
        g.generate(note)
    sdk.assert_not_called()


def test_both_failed_keep_pack(sdk, export):
    sdk.side_effect = [completion(), status_error(429), status_error(503)]
    app = AppTest.from_file(str(STUDY_APP)).run()
    app.button[0].click().run()
    app.button[0].click().run()
    assert not app.exception and app.get("progress")
    error = app.error[0].value
    assert "Gemini" in error and "Groq" in error and "secret-value" not in error
    assert "TCP and UDP" in [item.value for item in app.text]
    assert g.get_or_generate_study_pack(note).provider == "gemini"
    assert sdk.call_count == 3


def test_old_cache_payload():
    assert client.GeneratedStudyContent.model_validate(data)
    assert g.CachedStudyContent.model_validate(data).provider is None
