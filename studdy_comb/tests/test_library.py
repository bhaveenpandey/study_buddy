import json
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from modules.member2 import repository as db


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(db, "DB", Path(tmp.name) / "test.db"))

        self.enterContext(patch.object(db, "DATA", Path(tmp.name)))

    def test_live_export(self):
        db.seed()
        target = db.DATA / "knowledge_base.json"
        def exported():
            return json.loads(target.read_text(encoding="utf8"))

        self.assertEqual(exported(), db.knowledge_base(db.list_notes()))
        note = db.create_note("new.txt", b"new material", "New", "OS", date.today())
        self.assertIn(note, exported()["Operating Systems"][note["date"]]["New"])
        db.create_note("other.txt", b"private", "Other", "OS", date.today(), user_id="other")
        self.assertEqual(exported(), db.knowledge_base(db.list_notes()))
        db.delete_note(note["id"])
        self.assertNotIn("New", exported()["Operating Systems"][note["date"]])
        target.unlink()
        db.seed()
        self.assertEqual(exported(), db.knowledge_base(db.list_notes()))

    def test_subject_date_topic(self):
        day = date(2026, 12, 23)
        for title in ("First", "Second"):
            db.create_note("a.txt", title.encode(), title, "OS", day, topic="Scheduling")
        db.create_note("b.txt", b"Other date", "Other", "OS", date(2026, 12, 22))
        db.create_note("c.txt", b"Other subject", "Third", "DBMS", day)
        tree = json.loads((db.DATA / "knowledge_base.json").read_text("utf8"))
        entries = tree["Operating Systems"]["2026-12-23"]["Scheduling"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries, db.list_notes(subject="os", day=day, topic="scheduling"))
        self.assertEqual(len(db.list_notes(subject="Operating Systems")), 3)
        self.assertEqual(tree["DBMS"]["2026-12-23"]["Third"][0]["content"], "Other subject")

    def test_samples(self):
        db.seed()
        self.assertEqual(len(db.list_notes()), 3)
        item = db.list_notes()[0]
        db.delete_note(item["id"])
        db.seed()
        self.assertEqual(len(db.list_notes()), 2)
        self.assertIsNone(db.original(item["id"]))

    def test_duplicates(self):
        raw = b'{"chapter": "Memory"}'
        a = db.create_note("a.json", raw, "A", "OS", date.today())
        with self.assertRaises(ValueError):
            db.create_note("b.json", raw, "B", "CN", date.today())
        b = db.create_note("a.json", raw, "A", "OS", date.today(), user_id="other")
        self.assertIsNone(db.get_note(a["id"], "other"))
        self.assertFalse(db.delete_note(a["id"], "other"))
        self.assertTrue(db.get_note_chunks(a["id"]))
        db.delete_note(a["id"])
        self.assertEqual(db.get_note_chunks(a["id"]), [])
        self.assertTrue(db.get_note(a["id"])["deleted"])
        self.assertEqual(db.list_notes("other"), [b])
        self.assertEqual(db.original(b["id"], "other"), raw)
        self.assertEqual(json.loads(b["content"]), json.loads(raw))

    def test_invalid(self):
        for name, body in [("a.txt", b" "), ("a.json", b"{"), ("a.exe", b"bad")]:
            with self.assertRaises(ValueError):
                db.create_note(name, body, "A", "OS", date.today())
        self.assertFalse(db.list_notes())

    def test_word(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph("CPU")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "RAM"
        buf = BytesIO()
        doc.save(buf)
        self.assertEqual(db.extract("a.docx", buf.getvalue()), "CPU\nRAM")

    def test_pdf(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject
        writer = PdfWriter()
        page = writer.add_blank_page(300, 300)
        from pypdf.generic import DictionaryObject
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 20 20 Td (Memory) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        buf = BytesIO()
        writer.write(buf)
        self.assertIn("Memory", db.extract("test.pdf", buf.getvalue()))

    def test_upload_updates_both_stores(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file("library_app.py", default_timeout=30).run()
        app.button[0].click().run()
        app.file_uploader[0].set_value(("upload.txt", b"Uploaded text", "text/plain")).run()
        next(w for w in app.text_input if w.label == "Title").set_value("Upload")
        next(w for w in app.text_input if w.label == "Subject").set_value("OS")
        next(b for b in app.button if b.label == "Save note").click().run()
        self.assertFalse(app.exception)
        self.assertIn("knowledge_base.json", app.success[0].value)
        rows = db.list_notes()
        self.assertIn("Uploaded text", [n["content"] for n in rows])
        self.assertEqual(db.knowledge_base(rows), json.loads((db.DATA / "knowledge_base.json").read_text("utf8")))

    def test_failed_export_rolls_back_save(self):
        db.seed()
        before = db.list_notes()
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                db.create_note("blocked.txt", b"blocked", "Blocked", "OS", date.today())
        self.assertEqual(before, db.list_notes())
        self.assertEqual(db.knowledge_base(before), json.loads((db.DATA / "knowledge_base.json").read_text("utf8")))

    def test_paste(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file("library_app.py", default_timeout=30).run()
        app.button[0].click().run()
        app.segmented_control[0].set_value("Paste text").run()
        app.text_area[0].set_value("Revision notes")
        next(w for w in app.text_input if w.label == "Title").set_value("Memory")
        next(w for w in app.text_input if w.label == "Subject").set_value("OS")
        next(b for b in app.button if b.label == "Save note").click().run()
        self.assertFalse(app.exception)
        self.assertIn("Revision notes", [n["content"] for n in db.list_notes()])

    def test_subject_selector(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file("library_app.py", default_timeout=30).run()
        app.selectbox[0].select("DBMS").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["active_subject"], "DBMS")
        self.assertEqual(db.get_note(app.session_state["active_note_id"])["subject"], "DBMS")
        self.assertEqual(len(app.selectbox[1].options), 1)

    def test_streamlit(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file("library_app.py", default_timeout=30).run()
        self.assertFalse(app.exception)
        app.button[1].click().run()
        self.assertFalse(app.exception)
        app.button[2].click().run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Delete permanently").click().run()
        self.assertEqual(len(db.list_notes()), 2)


if __name__ == "__main__":
    unittest.main()
