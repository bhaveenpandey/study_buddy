"""One attempt per owner and attempt ID, in the same store as the library."""
import json

from modules.member2 import repository
from modules.member4 import DEFAULT_FALLBACK_HISTORY_PATH


def _initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS quiz_attempts (
        owner TEXT NOT NULL, attempt_id TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY (owner, attempt_id))""")


def save(user_id, attempt):
    if user_id != attempt["user_id"]:
        raise ValueError("Quiz owner mismatch.")
    with repository.connect() as conn:
        _initialize(conn)
        conn.execute("""INSERT INTO quiz_attempts (owner, attempt_id, payload) VALUES (?, ?, ?)
                        ON CONFLICT(owner, attempt_id) DO NOTHING""",
                     (user_id, attempt["attempt_id"], json.dumps(attempt)))


class HistoryError(ValueError):
    """History cannot be read without losing saved data."""


def load(user_id):
    try:
        return _load(user_id)
    except (ValueError, KeyError, TypeError) as exc:
        raise HistoryError("Saved quiz history is malformed. Check the runtime data before retrying.") from exc


def _load(user_id):
    with repository.connect() as conn:
        _initialize(conn)
        rows = conn.execute("SELECT payload FROM quiz_attempts WHERE owner=?", (user_id,))
        records = [json.loads(row[0]) for row in rows]
    # Read historical JSON without copying it or writing a second history.
    path = repository.DATA / "runtime" / DEFAULT_FALLBACK_HISTORY_PATH.name
    if path.exists():
        legacy = json.loads(path.read_text(encoding="utf-8"))
        seen = {r["attempt_id"] for r in records}
        for item in legacy:
            if item["user_id"] == user_id and item["attempt_id"] not in seen:
                records.append(item)
                seen.add(item["attempt_id"])
    return sorted(records, key=lambda item: item["submitted_at"])


def dashboard_record(attempt):
    return {
        "completed_at": attempt["submitted_at"],
        "correct": attempt["score"],
        "total": attempt["total"],
        "topic_results": [
            {"topic": topic, "correct": attempt["topic_scores"].get(topic, 0), "total": total}
            for topic, total in attempt["topic_totals"].items()
        ],
    }
