import json
import os
from pathlib import Path

from pydantic import ValidationError

from core.schemas import Note

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXPORT = ROOT / "data/runtime/knowledge_base.json"


class KnowledgeBaseError(ValueError):
    """Safe to display without exposing private note contents."""


def _records(data):
    if isinstance(data, list):
        for record in data:
            yield record, {}
        return
    if not isinstance(data, dict):
        raise KnowledgeBaseError("Expected a list of notes or a subject dictionary.")
    for subject, dates in data.items():
        if not isinstance(dates, dict):
            raise KnowledgeBaseError("Expected dates grouped under each subject.")
        for date, titles in dates.items():
            if not isinstance(titles, dict):
                raise KnowledgeBaseError("Expected note titles grouped under each date.")
            for title, records in titles.items():
                if not isinstance(records, list):
                    raise KnowledgeBaseError("Expected a list of records under each note title.")
                for record in records:
                    yield record, {"subject": subject, "date": date, "title": title}


def load_notes(path: Path | None = None) -> list[Note]:
    path = path or Path(os.getenv("KNOWLEDGE_BASE_PATH") or DEFAULT_EXPORT)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        raise KnowledgeBaseError(
            "Cannot open knowledge_base.json. Check KNOWLEDGE_BASE_PATH or data/runtime/knowledge_base.json."
        ) from None
    except (ValueError, RecursionError):
        raise KnowledgeBaseError("The knowledge base is empty or contains invalid UTF-8 JSON.") from None

    return validated_notes(data)


def validated_notes(data) -> list[Note]:
    notes = []
    for index, (record, group) in enumerate(_records(data), 1):
        if not isinstance(record, dict):
            raise KnowledgeBaseError(f"Note record {index} must be a JSON object.")
        fields = group | record
        try:
            note = Note.model_validate({**fields, "note_id": record.get("id"),
                                        "subject": fields.get("subject")})
        except ValidationError as exc:
            field = exc.errors(include_input=False)[0]["loc"][0]
            raise KnowledgeBaseError(f"Note record {index} has missing or invalid {field}.") from None
        if not note.content.strip():
            raise KnowledgeBaseError(f"Note record {index} has empty content.")
        notes.append(note)
    if not notes:
        raise KnowledgeBaseError("The knowledge base contains no notes. Export notes from the library first.")
    return notes


def seed_notes() -> list[Note]:
    """Compatibility entry point for the standalone library."""
    return load_notes()
