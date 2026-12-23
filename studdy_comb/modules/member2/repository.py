import hashlib
import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from uuid import uuid4

from .parser import extract

DATA = Path(__file__).resolve().parents[2] / "data"
DB = DATA / "runtime" / "library.sqlite3"
SEEDS = DATA / "seed"
DEFAULT = "student"


@contextmanager
def connect():
    DB.parent.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(DB, timeout=10)
    try:
        with conn:
            conn.execute("PRAGMA secure_delete = ON")
            conn.execute("""CREATE TABLE IF NOT EXISTS library_notes (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, digest TEXT,
                metadata TEXT, original BLOB, UNIQUE(owner, digest))""")
            conn.execute("CREATE TABLE IF NOT EXISTS library_seeded (owner TEXT PRIMARY KEY)")
            conn.execute("""CREATE TABLE IF NOT EXISTS library_index (
                owner TEXT PRIMARY KEY, payload BLOB NOT NULL, signature BLOB NOT NULL)""")
            yield conn
    finally:
        conn.close()


def canonical_subject(subject):
    subject = " ".join(subject.split())
    aliases = {"os": "Operating Systems", "operating systems": "Operating Systems",
               "cn": "Computer Networks", "computer networks": "Computer Networks",
               "dbms": "DBMS", "database management systems": "DBMS"}
    return aliases.get(subject.casefold(), subject)


def prepare(name, raw, title, subject, day, source, uid=None):
    if not title.strip() or not subject.strip() or not day:
        raise ValueError("Enter a title, subject and date.")
    if len(raw) > 20 * 1024**2:
        raise ValueError("File exceeds 20 MB.")
    warning = ""
    try:
        text = extract(name, raw)
    except UnicodeDecodeError:
        if Path(name).suffix.lower() not in {".txt", ".md", ".markdown"} or b"\0" in raw:
            raise
        text = raw.decode("utf8", errors="replace")
        if text.count("\ufffd") * 4 > len(text):
            raise ValueError("Unreadable document. Use a UTF-8 text file.")
        warning = "Some characters could not be decoded. Check the extracted text."
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text or len(text) > 500_000 or re.search(r"[\x00-\x08\x0e-\x1f]", text):
        raise ValueError("Provide readable text up to 500,000 characters. Scans require OCR.")
    normalized = " ".join(unicodedata.normalize("NFC", text).split())
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    return dict(id=uid or uuid4().hex, title=title.strip(), date=day.isoformat(),
                subject=canonical_subject(subject), topic=title.strip(), source=source,
                filename=Path(name).name, content=text, content_hash=digest, warning=warning)


def insert(conn, user_id, note, raw):
    try:
        conn.execute("INSERT INTO library_notes VALUES (?, ?, ?, ?, ?)",
                     (note["id"], user_id, note["content_hash"], json.dumps(note, ensure_ascii=False), raw))
    except sqlite3.IntegrityError as exc:
        raise ValueError("This note is already in your library.") from exc


def create_note(name, raw, title, subject, day, source="upload", *, user_id=DEFAULT, topic=""):
    note = prepare(name, raw, title, subject, day, source)
    note["topic"] = " ".join(topic.split()) or note["title"]
    with connect() as conn:
        insert(conn, user_id, note, raw)
        _sync_stores(conn, user_id)
    return note


def seed(user_id=DEFAULT):
    with connect() as conn:
        # Backfill older records without touching their IDs, content or originals.
        conn.execute("""UPDATE library_notes
            SET metadata=json_set(metadata, '$.topic', json_extract(metadata, '$.title'))
            WHERE owner=? AND metadata IS NOT NULL AND json_extract(metadata, '$.topic') IS NULL""",
            (user_id,))
        if not conn.execute("INSERT OR IGNORE INTO library_seeded VALUES (?)", (user_id,)).rowcount:
            _sync_stores(conn, user_id, changed=False)
            return
        for suffix in ("computer_networks", "dbms", "operating_systems"):
            path = SEEDS / f"notes_{suffix}.md"
            raw = path.read_bytes()
            subject, title = raw.decode("utf8").partition("\n")[0].lstrip("# ").split(" - ", 1)
            note = prepare(path.name, raw, title, subject, date.today(), "sample")
            if not conn.execute("SELECT 1 FROM library_notes WHERE owner=? AND digest=?",
                                (user_id, note["content_hash"])).fetchone():
                insert(conn, user_id, note, raw)
        _sync_stores(conn, user_id)


def _live_notes(conn, user_id):
    rows = conn.execute("""SELECT metadata FROM library_notes
        WHERE owner=? AND metadata IS NOT NULL ORDER BY rowid DESC""", (user_id,))
    return sorted([json.loads(r[0]) for r in rows], key=lambda n: n["date"], reverse=True)


def list_notes(user_id=DEFAULT, *, subject=None, day=None, topic=None):
    """Return live notes for one profile, optionally filtered for a quiz."""
    with connect() as conn:
        rows = _live_notes(conn, user_id)
    if subject:
        key = canonical_subject(subject).casefold()
        rows = [n for n in rows if n["subject"].casefold() == key]
    if day:
        rows = [n for n in rows if n["date"] == str(day)]
    if topic:
        key = " ".join(topic.split()).casefold()
        rows = [n for n in rows if n.get("topic", n["title"]).casefold() == key]
    return rows


def knowledge_base(rows):
    """Group full records by subject, ISO date, then topic without losing siblings."""
    result = {}
    subjects = {}
    for note in rows:
        name = canonical_subject(note["subject"])
        subject = subjects.setdefault(name.casefold(), name)
        topics = result.setdefault(subject, {}).setdefault(note["date"], {})
        topics.setdefault(note.get("topic") or note["title"], []).append(note)
    return result


def list_notes_for_user(*, user_id, subject=None):
    return [{k: n[k] for k in ("id", "title", "subject", "date", "topic")}
            for n in list_notes(user_id, subject=subject)]


def _sync_stores(conn, user_id, changed=True):
    from . import vector_store

    notes = _live_notes(conn, user_id)
    if changed or not conn.execute("SELECT 1 FROM library_index WHERE owner=?", (user_id,)).fetchone():
        vector_store.build(conn, user_id, notes)
    # Hold the SQLite writer lock until replacement so concurrent saves stay ordered.
    # Only the local student profile belongs in this shared-path export.
    if user_id != DEFAULT:
        return
    target = DATA / "knowledge_base.json"
    payload = (json.dumps(knowledge_base(notes), ensure_ascii=False, indent=2) + "\n").encode()
    if target.exists() and target.read_bytes() == payload:
        return
    temp = DB.parent / f"{uuid4().hex}.tmp"
    try:
        temp.write_bytes(payload)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def get_note(note_id, user_id=DEFAULT):
    with connect() as conn:
        row = conn.execute("SELECT metadata FROM library_notes WHERE id=? AND owner=?",
                           (note_id, user_id)).fetchone()
    if not row:
        return None
    return json.loads(row[0]) if row[0] else dict(id=note_id, title="Deleted note", deleted=True)


def original(note_id, user_id=DEFAULT):
    with connect() as conn:
        row = conn.execute("SELECT original FROM library_notes WHERE id=? AND owner=?",
                           (note_id, user_id)).fetchone()
    return row[0] if row else None


def delete_note(note_id, user_id=DEFAULT):
    # Retain only the identifier and owner for historical quiz references.
    with connect() as conn:
        changed = bool(conn.execute("""UPDATE library_notes SET digest=NULL, metadata=NULL, original=NULL
            WHERE id=? AND owner=? AND metadata IS NOT NULL""", (note_id, user_id)).rowcount)
        if changed:
            _sync_stores(conn, user_id)
        return changed


def get_note_chunks(note_id, user_id=DEFAULT):
    note = get_note(note_id, user_id)
    if not note or note.get("deleted"):
        return []
    return split_note(note)


def split_note(note):
    note_id = note["id"]
    sections = re.split(r"(?m)(?=^#{1,6}[ \t]+)", note["content"])
    chunks = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        heading = section.partition("\n")[0].lstrip("# ") if section.startswith("#") else note["title"]
        for offset in range(0, len(section), 1600):
            chunks.append(dict(chunk_id=f"{note_id}:{len(chunks)}", note_id=note_id, index=len(chunks), heading=heading,
                               text=section[offset:offset+1600]))
    return chunks
