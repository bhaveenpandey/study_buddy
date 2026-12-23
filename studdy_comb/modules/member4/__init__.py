from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from modules.member4.grader import aggregate_history_focus_areas, grade_quiz
from modules.member4.retriever import Member2VectorReader, fetch_verified_quiz_context
from modules.member4.validator import (
    QuizQuestion,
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
) -> tuple[str, str]:
    system_prompt = (
        "You are a strict exam-quiz generator. Every question MUST be answerable strictly from the "
        "provided verified study chunks. Return ONLY valid JSON matching "
        '{"questions":[{"id":1,"type":"mcq|true_false","topic":"...","question":"...",'
        '"options":["..."],"answer":"...","explanation":"...","source_chunk_ids":["..."]}]}. '
        "For mcq, provide exactly 4 distinct options. For true_false, use options [\"True\", \"False\"]."
    )
    scope_line = (
        f"Mode: Subject-wise ({subject or 'Selected Note'}, topic filter: {topic_filter or 'all'})."
        if mode == "subject"
        else f"Mode: Random cross-note revision (topic filter: {topic_filter or 'all'})."
    )
    user_prompt = (
        f"{scope_line}\n"
        f"Generate exactly {count} questions, difficulty={difficulty}, type={question_type}.\n\n"
        f"VERIFIED NOTES CONTEXT:\n{context_text}"
    )
    return system_prompt, user_prompt


def generate_validated_quiz(
    *,
    llm_client: LLMQuizClient | None,
    vector_reader: Member2VectorReader | None,
    user_id: str,
    mode: str,
    count: int,
    difficulty: str,
    question_type: str,
    subject: str | None = None,
    note_ids: list[str] | None = None,
    topic_filter: str | None = None,
    simulated_bad_output: str | None = None,
) -> QuizGenerationOutcome:
    retrieval = fetch_verified_quiz_context(
        reader=vector_reader,
        user_id=user_id,
        mode=mode,
        question_count=count,
        subject=subject,
        note_ids=note_ids,
        topic_filter=topic_filter,
    )
    if not retrieval.ok:
        return QuizGenerationOutcome(
            ok=False,
            error_code=retrieval.error_code or "unverified_index",
            message=retrieval.message,
            index_id=retrieval.index_id,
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
            )
        context_block = "\n\n".join(
            f"[{c.chunk_id} | {c.subject} | {c.topic}] {c.text}" for c in retrieval.chunks
        )
        sys_prompt, usr_prompt = build_quiz_prompts(
            mode=mode,
            subject=subject,
            topic_filter=topic_filter,
            count=count,
            difficulty=difficulty,
            question_type=question_type,
            context_text=context_block,
        )
        try:
            raw_response = llm_client.generate_json(system_prompt=sys_prompt, user_prompt=usr_prompt)
        except TimeoutError:
            return QuizGenerationOutcome(
                ok=False,
                error_code="timeout",
                message="Quiz generation timed out. Please retry.",
                index_id=retrieval.index_id,
            )
        except Exception as exc:
            err_str = str(exc).lower()
            code = "rate_limit" if ("429" in err_str or "rate" in err_str or "quota" in err_str) else "schema_invalid"
            return QuizGenerationOutcome(
                ok=False,
                error_code=code,
                message=f"LLM request failed ({code}): {exc}",
                index_id=retrieval.index_id,
            )

    first_check = validate_quiz_output(raw_response, expected_count=count)
    if first_check.ok and first_check.payload is not None:
        return QuizGenerationOutcome(
            ok=True,
            questions=first_check.payload.questions,
            index_id=retrieval.index_id,
            repaired_once=False,
        )

    # Bounded ONE-SHOT repair retry (max_repairs = 1)
    if llm_client is None:
        return QuizGenerationOutcome(
            ok=False,
            error_code="schema_invalid",
            message="Malformed quiz output and no LLM client available for one-shot repair.",
            index_id=retrieval.index_id,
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
            repaired_once=True,
            validation_errors=first_check.errors,
        )
    except Exception as exc:
        err_str = str(exc).lower()
        code = "rate_limit" if ("429" in err_str or "rate" in err_str or "quota" in err_str) else "schema_invalid"
        return QuizGenerationOutcome(
            ok=False,
            error_code=code,
            message=f"One-shot repair failed ({code}): {exc}",
            index_id=retrieval.index_id,
            repaired_once=True,
            validation_errors=first_check.errors,
        )

    second_check = validate_quiz_output(repaired_raw, expected_count=count)
    if second_check.ok and second_check.payload is not None:
        return QuizGenerationOutcome(
            ok=True,
            questions=second_check.payload.questions,
            index_id=retrieval.index_id,
            repaired_once=True,
        )

    return QuizGenerationOutcome(
        ok=False,
        error_code="schema_invalid",
        message="Quiz output failed schema validation even after one repair attempt. Adjust settings or retry.",
        index_id=retrieval.index_id,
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
        except Exception as exc:
            return False, f"Shared save failed ({exc}); fell back to local runtime store."

    fallback_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = fallback_path.with_suffix(".tmp")
    existing: list[dict[str, Any]] = []
    if fallback_path.exists():
        try:
            existing = json.loads(fallback_path.read_text(encoding="utf-8"))
        except Exception:
            existing = []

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
        try:
            return list(load_callback(user_id))
        except Exception:
            pass

    if not fallback_path.exists():
        return []
    try:
        records = json.loads(fallback_path.read_text(encoding="utf-8"))
    except Exception:
        return []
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