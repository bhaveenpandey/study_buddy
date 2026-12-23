from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class VerifiedChunk:
    chunk_id: str
    note_id: str
    subject: str
    topic: str
    text: str
    score: float = 0.0


@dataclass
class RetrievalResult:
    ok: bool
    error_code: str | None = None
    message: str = ""
    index_id: str | None = None
    content_hash: str | None = None
    signature_valid: bool = False
    chunks: list[VerifiedChunk] = field(default_factory=list)
    thin_context_warning: str | None = None


class Member2VectorReader(Protocol):
    def query_verified_vectors(
        self,
        *,
        user_id: str,
        query_text: str,
        top_k: int = 8,
        subject: str | None = None,
        note_ids: list[str] | None = None,
    ) -> dict[str, Any]: ...


class UnwiredVectorReader:
    """Safe read-only stub used before Member 2 merges vector_store/attestation."""

    def query_verified_vectors(
        self,
        *,
        user_id: str,
        query_text: str,
        top_k: int = 8,
        subject: str | None = None,
        note_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "error_code": "unverified_index",
            "message": "No verified vector index found yet. Rebuild & verify index in Notes Library.",
            "signature_valid": False,
            "chunks": [],
        }


def fetch_verified_quiz_context(
    *,
    reader: Member2VectorReader | None,
    user_id: str,
    mode: str,
    question_count: int,
    subject: str | None = None,
    note_ids: list[str] | None = None,
    topic_filter: str | None = None,
) -> RetrievalResult:
    active_reader = reader or UnwiredVectorReader()
    top_k = max(question_count * 2, 8)
    query_text = (
        f"Subject: {subject}. Topic: {topic_filter or 'all'}. Generate revision quiz concepts."
        if mode == "subject"
        else f"Cross-subject revision topics: {topic_filter or 'networks, dbms, operating systems'}."
    )

    try:
        raw = active_reader.query_verified_vectors(
            user_id=user_id,
            query_text=query_text,
            top_k=top_k,
            subject=subject if mode == "subject" else None,
            note_ids=note_ids if mode == "subject" else None,
        )
    except Exception as exc:
        return RetrievalResult(
            ok=False,
            error_code="unverified_index",
            message=f"Could not verify vector index: {exc}. Rebuild & verify index in Notes Library.",
            signature_valid=False,
        )

    signature_valid = bool(raw.get("signature_valid", False))
    index_id = raw.get("index_id")
    content_hash = raw.get("content_hash")

    if not raw.get("ok", False) or not signature_valid:
        return RetrievalResult(
            ok=False,
            error_code="unverified_index",
            message=raw.get("message")
            or "Vector index is missing, stale, or failed HMAC verification. Rebuild & verify index in Notes Library.",
            index_id=index_id,
            content_hash=content_hash,
            signature_valid=signature_valid,
        )

    chunks: list[VerifiedChunk] = []
    for item in raw.get("chunks", []):
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        chunks.append(
            VerifiedChunk(
                chunk_id=str(item.get("chunk_id", f"chk_{len(chunks)+1}")),
                note_id=str(item.get("note_id", "unknown")),
                subject=str(item.get("subject", subject or "General")),
                topic=str(item.get("topic", "Uncategorized")),
                text=text,
                score=float(item.get("score", 0.0)),
            )
        )

    if not chunks:
        return RetrievalResult(
            ok=False,
            error_code="unverified_index",
            message="Verified index returned no chunks for this selection. Rebuild & verify index in Notes Library.",
            index_id=index_id,
            content_hash=content_hash,
            signature_valid=signature_valid,
        )

    thin_warning = None
    total_chars = sum(len(c.text) for c in chunks)
    if len(chunks) < max(2, question_count // 2) or total_chars < 250:
        thin_warning = (
            f"Retrieved context is brief ({len(chunks)} chunks). "
            "Questions will stay strictly grounded in these chunks without inventing off-note facts."
        )

    return RetrievalResult(
        ok=True,
        index_id=index_id,
        content_hash=content_hash,
        signature_valid=True,
        chunks=chunks,
        thin_context_warning=thin_warning,
    )