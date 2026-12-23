from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
import json
from zipfile import ZipFile

import pytest
from modules import member2
from modules.member2 import repository as db
from modules.member4.retriever import fetch_verified_quiz_context


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "runtime" / "library.sqlite3")


def query(user="student", **filters):
    return member2.query_verified_vectors(user_id=user, query_text="transactions", **filters)


def test_real_quiz_reader():
    db.seed()
    result = fetch_verified_quiz_context(reader=member2, notes_reader=member2,
        user_id="student", mode="subject", question_count=5, subject="DBMS")
    assert result.ok and result.signature_valid and result.index_id and result.content_hash
    assert {c.subject for c in result.chunks} == {"DBMS"}
    assert len({c.chunk_id for c in result.chunks}) == len(result.chunks)
    assert query(subject="DBMS", top_k=1)["chunks"][0]["score"] > 0
    assert query(note_ids=[])["chunks"] == []


def test_profile_isolation_and_deletion():
    db.seed()
    db.seed("other")
    n = db.create_note("a.txt", b"private transactions", "My note", "DBMS", date.today())
    selected = query(note_ids=[n["id"]])
    assert selected["chunks"][0]["text"] == "private transactions"
    assert not query("other", note_ids=[n["id"]])["chunks"]
    db.delete_note(n["id"])
    after = query(note_ids=[n["id"]])
    assert after["signature_valid"] and not after["chunks"]
    assert after["index_id"] != selected["index_id"]
    assert "private transactions" not in (db.DATA / "knowledge_base.json").read_text("utf8")


def test_bad_signature_and_stale_index():
    db.seed()
    with db.connect() as conn:
        conn.execute("UPDATE library_index SET signature=zeroblob(32)")
    assert not query()["signature_valid"]
    assert member2.rebuild_index()["signature_valid"]
    with db.connect() as conn:
        conn.execute("UPDATE library_notes SET metadata=json_set(metadata,'$.title','Changed')")
    assert not query()["ok"]
    assert member2.rebuild_index()["ok"]


def test_concurrent_duplicate():
    def submit(i):
        try:
            return db.create_note("a.txt", b"Concurrent save", str(i), "DBMS", date.today())
        except ValueError as exc:
            assert "already" in str(exc)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert len([n for n in results if n]) == 1
    assert len(db.list_notes()) == 1 and query()["ok"]


def test_bad_input_and_decoding():
    for raw in (b"\xff"*40, b"\0binary", b"x"*500001, b"x"*(20*1024**2+1)):
        with pytest.raises(ValueError):
            db.create_note("bad.txt", raw, "Title", "OS", date.today())
    n = db.create_note("a.txt", b"heading\r\ninvalid byte \xff", "Title", "OS", date.today())
    assert n["warning"] and "\r" not in n["content"]
    assert db.original(n["id"]).endswith(b"\xff")


def test_missing_seeds_retry(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(db, "SEEDS", db.DATA / "missing")
        with pytest.raises(FileNotFoundError):
            db.seed()
    assert not db.list_notes()
    db.seed()
    assert len(db.list_notes()) == 3


def test_office_and_text_formats():
    from openpyxl import Workbook
    from pptx import Presentation
    book = Workbook()
    book.active["A1"] = "Memory"
    slides = Presentation()
    slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text = "Memory"
    for ext, doc in (("pptx", slides), ("xlsx", book)):
        buf = BytesIO()
        doc.save(buf)
        assert "Memory" in db.extract("file."+ext, buf.getvalue())
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("content.xml", '<doc xmlns:t="urn:t"><t:p>Memory</t:p></doc>')
    assert "Memory" in db.extract("file.odt", buf.getvalue())
    assert "Memory" in db.extract("file.rtf", br"{\rtf1 Memory}")
    assert "Memory" in db.extract("file.html", b"<p>Memory</p>")
    assert json.loads(db.extract("file.json", b'{"a":1}')) == {"a":1}


def test_quiz_generation_with_local_response():
    from modules.member4 import generate_validated_quiz

    class LocalResponse:
        def generate_json(self, *, system_prompt, user_prompt, timeout_sec=25):
            assert "IPv6 addresses are 128 bits" in user_prompt
            assert "deadlock" not in user_prompt.lower()
            return (db.SEEDS / "sample_quiz_format.json").read_text("utf8")

    db.seed()
    result = generate_validated_quiz(llm_client=LocalResponse(), vector_reader=member2,
        notes_reader=member2, user_id="student", mode="subject", count=5,
        difficulty="medium", question_type="mixed", subject="Computer Networks")
    assert result.ok, result.message


def test_rebuild_control():
    from streamlit.testing.v1 import AppTest
    db.seed()
    with db.connect() as conn:
        conn.execute("UPDATE library_index SET signature=zeroblob(32)")
    app = AppTest.from_file("library_app.py", default_timeout=30).run()
    assert any("invalid" in w.value for w in app.warning)
    next(b for b in app.button if b.label == "Rebuild and verify index").click().run()
    assert not app.exception and query()["signature_valid"]
