"""Record only the last study time. Keep note titles and text in the library."""
from modules.member2 import repository


def _initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS study_activity (
        owner TEXT NOT NULL, note_id TEXT NOT NULL, studied_at TEXT NOT NULL,
        PRIMARY KEY(owner, note_id))""")


def record(user_id, note_id):
    with repository.connect() as conn:
        _initialize(conn)
        conn.execute("""
            INSERT INTO study_activity (owner, note_id, studied_at)
            SELECT owner, id, CURRENT_TIMESTAMP FROM library_notes
            WHERE owner=? AND id=? AND metadata IS NOT NULL
            ON CONFLICT(owner, note_id) DO UPDATE SET studied_at=excluded.studied_at
        """, (user_id, note_id))


def recent(user_id):
    with repository.connect() as conn:
        _initialize(conn)
        return conn.execute("""
            SELECT a.note_id, a.studied_at FROM study_activity a
            JOIN library_notes n ON n.owner=a.owner AND n.id=a.note_id
            WHERE a.owner=? AND n.metadata IS NOT NULL
            ORDER BY a.studied_at DESC LIMIT 5
        """, (user_id,)).fetchall()
