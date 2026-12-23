"""Per-profile sparse term vectors for grounded study and quiz retrieval."""
from collections import Counter
import json
from math import sqrt
import re
from uuid import uuid4

from . import attestation, repository as db


def _vector(text):
    terms = Counter(re.findall(r"\w+", text.casefold()))
    norm = sqrt(sum(v*v for v in terms.values())) or 1
    return {k: v/norm for k, v in terms.items()}


def build(conn, user_id, notes):
    vectors = {}
    for note in notes:
        for chunk in db.split_note(note):
            text = " ".join([note["topic"], chunk["heading"], chunk["text"]])
            vectors[chunk["chunk_id"]] = _vector(text)
    payload = attestation.encode(dict(owner=user_id, index_id=uuid4().hex,
                                      content_hash=attestation.content_hash(notes), vectors=vectors))
    signature = attestation.sign(db.DB.parent, payload)
    conn.execute("INSERT OR REPLACE INTO library_index VALUES (?, ?, ?)",
                 (user_id, payload, signature))


def rebuild_index(user_id=db.DEFAULT):
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        build(conn, user_id, db._live_notes(conn, user_id))
    return query_verified_vectors(user_id=user_id, query_text="", top_k=1)


def query_verified_vectors(*, user_id, query_text, top_k=8, subject=None, note_ids=None):
    failure = dict(ok=False, signature_valid=False, chunks=[], error_code="unverified_index",
                   message="Index missing, stale or invalid. Rebuild and verify in Notes Library.")
    with db.connect() as conn:
        conn.execute("BEGIN")
        row = conn.execute("SELECT payload, signature FROM library_index WHERE owner=?", (user_id,)).fetchone()
        if not row or not attestation.verify(db.DB.parent, *row):
            return failure
        index = json.loads(row[0])
        notes = db._live_notes(conn, user_id)
    if index["owner"] != user_id or index["content_hash"] != attestation.content_hash(notes):
        return failure

    query = _vector(query_text)
    allowed = set(note_ids) if note_ids is not None else None
    ranked = []
    for note in notes:
        if allowed is not None and note["id"] not in allowed:
            continue
        if subject and db.canonical_subject(subject).casefold() != note["subject"].casefold():
            continue
        for chunk in db.split_note(note):
            vector = index["vectors"].get(chunk["chunk_id"])
            if vector is None:
                return failure
            score = sum(weight * vector.get(term, 0) for term, weight in query.items())
            ranked.append(dict(chunk, subject=note["subject"], topic=note["topic"], score=score))
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return dict(ok=True, signature_valid=True, index_id=index["index_id"],
                content_hash=index["content_hash"], chunks=ranked[:max(0, top_k)])
