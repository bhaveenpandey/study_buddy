from __future__ import annotations

import json
import os
import sqlite3

from core.llm_client import StudyError
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from modules.member4.grader import aggregate_history_focus_areas, grade_quiz
from modules.member4.retriever import (
    Member2NotesReader,
    Member2VectorReader,
    build_anti_repeat_hint,
    fetch_verified_quiz_context,
)
from modules.member4.validator import (
    QuizQuestion,
    fingerprint_question,
    validate_quiz_output,
)

DEFAULT_FALLBACK_HISTORY_PATH = Path("data/runtime/member4_attempts_fallback.json")


class LLMQuizClient(Protocol):
    def generate_json(self, *, system_prompt: str, user_prompt: str, timeout_sec: float = 25.0) -> str: ...


@dataclass
class QuizGenerationOutcome:
    ok: bool
    error_code: str | None = None
    message: str = ""
    questions: list[QuizQuestion] | None = None
    index_id: str | None = None
    run_nonce: str = ""
    repaired_once: bool = False
    validation_errors: list[str] | None = None


def build_quiz_prompts(
    *,
    mode: str,
    subject: str | None,
    topic_filter: str | None,
    count: int,
    difficulty: str,
    question_type: str,
    context_text: str,
    run_nonce: str = "",
    avoid_block: str = "",
) -> tuple[str, str]:
    system_prompt = (
        "You are a strict exam-quiz generator. Every question MUST be answerable strictly from the "
        "provided notes/chunks from the student's library. Generate fresh, non-repetitive questions "
        "each run (vary angles, scenarios, and subtopics). Return ONLY valid JSON matching "
        '{"questions":[{"id":1,"type":"mcq|true_false","topic":"...","question":"...",'
        '"options":["..."],"answer":"...","explanation":"...","source_chunk_ids":["..."]}]}. '
        'For mcq, provide 4 distinct options. For true_false, use options ["True", "False"].'
    )
    scope_line = (
        f"Mode: Subject-wise ({subject or 'Selected Note'}, topic filter: {topic_filter or 'all'})."
        if mode == "subject"
        else f"Mode: Random cross-note revision (topic filter: {topic_filter or 'all'})."
    )
    user_prompt = (
        f"{scope_line}\n"
        f"Run seed: {run_nonce or 'default'}\n"
        f"Generate {count} questions, difficulty={difficulty}, type={question_type}.\n"
        f"{avoid_block}\n\n"
        f"NOTES LIBRARY CONTEXT:\n{context_text}"
    )
    return system_prompt, user_prompt


def _dedupe_questions_by_fingerprint(
    questions: list[QuizQuestion],
    seen_hashes: set[str] | None = None,
) -> list[QuizQuestion]:
    blocked = set(seen_hashes or set())
    unique: list[QuizQuestion] = []
    for q in questions:
        fp = fingerprint_question(q.question)
        if fp in blocked:
            continue
        blocked.add(fp)
        unique.append(q)
    return unique


def generate_validated_quiz(
    *,
    llm_client: LLMQuizClient | None,
    vector_reader: Member2VectorReader | None,
    notes_reader: Member2NotesReader | None = None,
    user_id: str,
    mode: str,
    count: int,
    difficulty: str,
    question_type: str,
    subject: str | None = None,
    note_ids: list[str] | None = None,
    topic_filter: str | None = None,
    recent_question_hashes: list[str] | None = None,
    recent_question_stems: list[str] | None = None,
    simulated_bad_output: str | None = None,
) -> QuizGenerationOutcome:
    run_nonce = uuid.uuid4().hex[:8]
    retrieval = fetch_verified_quiz_context(
        reader=vector_reader,
        notes_reader=notes_reader,
        user_id=user_id,
        mode=mode,
        question_count=count,
        subject=subject,
        note_ids=note_ids,
        topic_filter=topic_filter,
        run_nonce=run_nonce,
    )
    if not retrieval.ok:
        return QuizGenerationOutcome(
            ok=False,
            error_code=retrieval.error_code or "unverified_index",
            message=retrieval.message,
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
        )

    if simulated_bad_output is not None:
        raw_response = simulated_bad_output
    else:
        if llm_client is None:
            return QuizGenerationOutcome(
                ok=False,
                error_code="schema_invalid",
                message="LLM client is not configured yet. Check runtime secrets/env settings.",
                index_id=retrieval.index_id,
                run_nonce=run_nonce,
            )
        context_block = "\n\n".join(
            f"[{c.chunk_id} | {c.subject} | {c.topic}] {c.text}" for c in retrieval.chunks
        )
        avoid_block = build_anti_repeat_hint(
            recent_hashes=recent_question_hashes,
            recent_stems=recent_question_stems,
        )
        sys_prompt, usr_prompt = build_quiz_prompts(
            mode=mode,
            subject=subject,
            topic_filter=topic_filter,
            count=count,
            difficulty=difficulty,
            question_type=question_type,
            context_text=context_block,
            run_nonce=run_nonce,
            avoid_block=avoid_block,
        )
        try:
            raw_response = llm_client.generate_json(system_prompt=sys_prompt, user_prompt=usr_prompt)
        except TimeoutError:
            return QuizGenerationOutcome(
                ok=False,
                error_code="timeout",
                message="Quiz generation timed out. Please retry.",
                index_id=retrieval.index_id,
                run_nonce=run_nonce,
            )
        except StudyError as exc:
            err_str = str(exc).lower()
            code = (
                "rate_limit"
                if ("429" in err_str or "rate" in err_str or "quota" in err_str)
                else "schema_invalid"
            )
            return QuizGenerationOutcome(
                ok=False,
                error_code=code,
                message=f"LLM request failed ({code}): {exc}",
                index_id=retrieval.index_id,
                run_nonce=run_nonce,
            )

    first_check = validate_quiz_output(raw_response, expected_count=count)
    if first_check.ok and first_check.payload is not None:
        questions = _dedupe_questions_by_fingerprint(
            first_check.payload.questions,
            seen_hashes=set(recent_question_hashes or []),
        )
        if len(questions) != count:
            questions = first_check.payload.questions
        return QuizGenerationOutcome(
            ok=True,
            questions=questions,
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
            repaired_once=False,
        )

    # Bounded ONE-SHOT repair retry (max_repairs = 1)
    if llm_client is None:
        return QuizGenerationOutcome(
            ok=False,
            error_code="schema_invalid",
            message="Malformed quiz output and no LLM client available for one-shot repair.",
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
            validation_errors=first_check.errors,
        )

    repair_system = (
        "You fix malformed quiz JSON so it strictly matches "
        '{"questions":[{"id":1,"type":"mcq|true_false","topic":"...","question":"...",'
        '"options":["..."],"answer":"...","explanation":"..."}]}. Return ONLY valid JSON.'
    )
    repair_user = (
        f"Expected {count} questions, type={question_type}, difficulty={difficulty}.\n"
        f"Validation errors: {first_check.errors}\n"
        f"Use only this verified context: {retrieval.chunks}\n"
        f"Previous output: {first_check.normalized_raw_text or ''}"
    )
    try:
        repaired_raw = llm_client.generate_json(system_prompt=repair_system, user_prompt=repair_user)
    except TimeoutError:
        return QuizGenerationOutcome(
            ok=False,
            error_code="timeout",
            message="One-shot repair timed out after malformed quiz output.",
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
            repaired_once=True,
            validation_errors=first_check.errors,
        )
    except StudyError as exc:
        err_str = str(exc).lower()
        code = (
            "rate_limit"
            if ("429" in err_str or "rate" in err_str or "quota" in err_str)
            else "schema_invalid"
        )
        return QuizGenerationOutcome(
            ok=False,
            error_code=code,
            message=f"One-shot repair failed ({code}): {exc}",
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
            repaired_once=True,
            validation_errors=first_check.errors,
        )

    second_check = validate_quiz_output(repaired_raw, expected_count=count)
    if second_check.ok and second_check.payload is not None:
        questions = _dedupe_questions_by_fingerprint(
            second_check.payload.questions,
            seen_hashes=set(recent_question_hashes or []),
        )
        if len(questions) != count:
            questions = second_check.payload.questions
        return QuizGenerationOutcome(
            ok=True,
            questions=questions,
            index_id=retrieval.index_id,
            run_nonce=run_nonce,
            repaired_once=True,
        )

    return QuizGenerationOutcome(
        ok=False,
        error_code="schema_invalid",
        message="Quiz output failed schema validation even after one repair attempt. Adjust settings or retry.",
        index_id=retrieval.index_id,
        run_nonce=run_nonce,
        repaired_once=True,
        validation_errors=second_check.errors or first_check.errors,
    )


def save_attempt_with_fallback(
    attempt: dict[str, Any],
    save_callback: Callable[[dict[str, Any]], None] | None = None,
    fallback_path: Path = DEFAULT_FALLBACK_HISTORY_PATH,
) -> tuple[bool, str]:
    if save_callback is not None:
        try:
            save_callback(attempt)
            return True, "Saved to shared persistence layer"
        except (OSError, sqlite3.Error):
            return False, "Could not save this attempt. Check storage and retry."

    fallback_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = fallback_path.with_suffix(".tmp")
    existing: list[dict[str, Any]] = []
    if fallback_path.exists():
        existing = json.loads(fallback_path.read_text(encoding="utf-8"))

    if not any(item.get("attempt_id") == attempt.get("attempt_id") for item in existing):
        existing.append(attempt)
        tmp_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        os.replace(tmp_path, fallback_path)
    return True, "Saved to local fallback store (persistence survives refresh)"


def load_attempts_with_fallback(
    user_id: str,
    load_callback: Callable[[str], list[dict[str, Any]]] | None = None,
    fallback_path: Path = DEFAULT_FALLBACK_HISTORY_PATH,
) -> list[dict[str, Any]]:
    if load_callback is not None:
        return list(load_callback(user_id))

    if not fallback_path.exists():
        return []
    records = json.loads(fallback_path.read_text(encoding="utf-8"))
    return [r for r in records if r.get("user_id") == user_id]


__all__ = [
    "QuizGenerationOutcome",
    "aggregate_history_focus_areas",
    "generate_validated_quiz",
    "grade_quiz",
    "load_attempts_with_fallback",
    "save_attempt_with_fallback",
    "time",
]
