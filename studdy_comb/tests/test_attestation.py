from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from modules.member4 import (
    generate_validated_quiz,
    load_attempts_with_fallback,
    save_attempt_with_fallback,
)
from modules.member4.retriever import (
    UnwiredVectorReader,
    build_anti_repeat_hint,
    fetch_verified_quiz_context,
)


@dataclass
class _FakeVectorReader:
    payload: dict

    def query_verified_vectors(
        self,
        *,
        user_id: str,
        query_text: str,
        top_k: int = 8,
        subject: str | None = None,
        note_ids: list[str] | None = None,
    ) -> dict:
        return self.payload


class _FakeLLMClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls = 0

    def generate_json(self, *, system_prompt: str, user_prompt: str, timeout_sec: float = 25.0) -> str:
        idx = min(self.calls, len(self.responses) - 1)
        self.calls += 1
        return self.responses[idx]


def test_unwired_reader_blocks_quiz_generation():
    res = fetch_verified_quiz_context(
        reader=UnwiredVectorReader(),
        user_id="u1",
        mode="subject",
        question_count=5,
        subject="Computer Networks",
    )
    assert res.ok is False
    assert res.error_code == "unverified_index"
    assert res.signature_valid is False


def test_invalid_hmac_signature_is_rejected():
    reader = _FakeVectorReader(
        {
            "ok": True,
            "signature_valid": False,
            "index_id": "idx_tampered",
            "message": "HMAC mismatch",
            "chunks": [
                {
                    "chunk_id": "c1",
                    "note_id": "n1",
                    "subject": "DBMS",
                    "topic": "Normalization",
                    "text": "3NF removes transitive dependencies.",
                }
            ],
        }
    )
    outcome = generate_validated_quiz(
        llm_client=_FakeLLMClient([]),
        vector_reader=reader,
        user_id="u1",
        mode="subject",
        count=5,
        difficulty="medium",
        question_type="mcq",
        subject="DBMS",
    )
    assert outcome.ok is False
    assert outcome.error_code == "unverified_index"


def test_one_shot_repair_recovers_malformed_output():
    reader = _FakeVectorReader(
        {
            "ok": True,
            "signature_valid": True,
            "index_id": "idx_valid_01",
            "content_hash": "sha256_abc",
            "chunks": [
                {
                    "chunk_id": "c1",
                    "note_id": "n1",
                    "subject": "OS",
                    "topic": "Deadlocks",
                    "text": "Coffman conditions are mutual exclusion, hold and wait, no preemption, and circular wait.",
                }
            ]
            * 4,
        }
    )
    valid_payload = json.dumps(
        {
            "questions": [
                {
                    "id": i,
                    "type": "mcq",
                    "topic": "Deadlocks",
                    "question": f"Which statement about deadlock condition {i} is accurate?",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "answer": "Option A",
                    "explanation": "Grounded in retrieved OS chunks.",
                    "source_chunk_ids": ["c1"],
                }
                for i in range(1, 6)
            ]
        }
    )
    llm = _FakeLLMClient(["not valid json", valid_payload])

    outcome = generate_validated_quiz(
        llm_client=llm,
        vector_reader=reader,
        user_id="u1",
        mode="random",
        count=5,
        difficulty="medium",
        question_type="mcq",
    )
    assert outcome.ok is True
    assert outcome.repaired_once is True
    assert llm.calls == 2
    assert len(outcome.questions or []) == 5


def test_anti_repeat_hint_and_fallback_persistence(tmp_path: Path):
    hint = build_anti_repeat_hint(
        recent_hashes=["h1", "h2"],
        recent_stems=["What is TCP?", "Define 3NF."],
    )
    assert "What is TCP?" in hint
    assert "h1" in hint

    fallback_file = tmp_path / "attempts.json"
    attempt = {"attempt_id": "att_1", "user_id": "u1", "score": 4, "total": 5}
    ok, _ = save_attempt_with_fallback(attempt, fallback_path=fallback_file)
    assert ok is True
    loaded = load_attempts_with_fallback("u1", fallback_path=fallback_file)
    assert len(loaded) == 1
    assert loaded[0]["attempt_id"] == "att_1"