from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from modules.member4.validator import QuizQuestion


def canonicalize_topic(topic: str | None) -> str:
    if not topic:
        return "Uncategorized"
    cleaned = re.sub(r"\s+", " ", topic).strip()
    if not cleaned:
        return "Uncategorized"
    return cleaned.title() if cleaned.islower() or cleaned.isupper() else cleaned


def normalize_answer(value: str | None, q_type: str) -> str:
    cleaned = re.sub(r"\s+", " ", (value or "")).strip()
    if q_type == "true_false":
        lowered = cleaned.lower()
        if lowered in {"true", "t", "yes", "1"}:
            return "True"
        if lowered in {"false", "f", "no", "0"}:
            return "False"
    return cleaned.lower()


def compute_attempt_id(
    user_id: str,
    quiz_session_id: str,
    answers: dict[int, str],
) -> str:
    canonical_answers = "|".join(f"{k}:{(answers.get(k) or '').strip().lower()}" for k in sorted(answers))
    digest = hashlib.sha256(f"{user_id}:{quiz_session_id}:{canonical_answers}".encode("utf-8")).hexdigest()
    return f"att_{digest[:16]}"


def compute_areas_to_focus(
    topic_scores: dict[str, int],
    topic_totals: dict[str, int],
    threshold: float = 0.70,
) -> list[dict[str, Any]]:
    areas: list[dict[str, Any]] = []
    for topic, total in topic_totals.items():
        if total <= 0:
            continue
        earned = topic_scores.get(topic, 0)
        accuracy = earned / total
        if accuracy < threshold:
            areas.append(
                {
                    "topic": topic,
                    "score": earned,
                    "total": total,
                    "accuracy": round(accuracy * 100, 1),
                    "recommendation": f"Re-read {topic} notes & flashcards, then retry a focused quiz.",
                }
            )
    areas.sort(key=lambda item: (item["accuracy"], -item["total"], item["topic"]))
    return areas


def grade_quiz(
    *,
    user_id: str,
    quiz_session_id: str,
    mode: str,
    difficulty: str,
    question_type: str,
    questions: list[QuizQuestion],
    user_answers: dict[int, str],
    timed_out_indices: set[int] | None = None,
    elapsed_sec: int = 0,
    index_id: str | None = None,
    subject: str | None = None,
) -> dict[str, Any]:
    timed_out = timed_out_indices or set()
    per_question: list[dict[str, Any]] = []
    topic_scores: dict[str, int] = defaultdict(int)
    topic_totals: dict[str, int] = defaultdict(int)
    total_score = 0

    for idx, q in enumerate(questions):
        topic = canonicalize_topic(q.topic)
        raw_user_answer = (user_answers.get(idx) or "").strip()
        is_timed_out = idx in timed_out and not raw_user_answer

        norm_user = normalize_answer(raw_user_answer, q.type)
        norm_correct = normalize_answer(q.answer, q.type)
        is_correct = bool(norm_user) and (norm_user == norm_correct)

        points = 1 if is_correct else 0
        total_score += points
        topic_scores[topic] += points
        topic_totals[topic] += 1

        per_question.append(
            {
                "index": idx,
                "question_id": q.id,
                "type": q.type,
                "topic": topic,
                "question": q.question,
                "options": q.options,
                "user_answer": "Timed out" if is_timed_out else (raw_user_answer or "Unanswered"),
                "correct_answer": q.answer,
                "is_correct": is_correct,
                "timed_out": is_timed_out,
                "explanation": q.explanation,
                "source_chunk_ids": q.source_chunk_ids,
            }
        )

    topic_scores_dict = dict(topic_scores)
    topic_totals_dict = dict(topic_totals)
    summed_topics = sum(topic_scores_dict.values())
    if summed_topics != total_score:
        raise ValueError(f"Topic score invariant failed: sum({summed_topics}) != score({total_score})")

    areas_to_focus = compute_areas_to_focus(topic_scores_dict, topic_totals_dict)
    attempt_id = compute_attempt_id(user_id, quiz_session_id, user_answers)

    return {
        "attempt_id": attempt_id,
        "user_id": user_id,
        "mode": mode,
        "subject": subject if mode == "subject" else "Mixed / Random",
        "difficulty": difficulty,
        "question_type": question_type,
        "index_id": index_id,
        "score": total_score,
        "total": len(questions),
        "accuracy_pct": round((total_score / len(questions)) * 100, 1) if questions else 0.0,
        "topic_scores": topic_scores_dict,
        "topic_totals": topic_totals_dict,
        "areas_to_focus": areas_to_focus,
        "per_question": per_question,
        "elapsed_sec": max(0, int(elapsed_sec)),
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }


def aggregate_history_focus_areas(attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recency-weighted topic accuracy across persisted student attempts."""
    if not attempts:
        return []

    weighted_correct: dict[str, float] = defaultdict(float)
    weighted_total: dict[str, float] = defaultdict(float)
    raw_correct: dict[str, int] = defaultdict(int)
    raw_total: dict[str, int] = defaultdict(int)

    for rank, att in enumerate(attempts, start=1):
        weight = 1.0 + (rank / len(attempts)) * 0.5
        t_scores = att.get("topic_scores") or {}
        t_totals = att.get("topic_totals") or {}
        for topic, total in t_totals.items():
            canon = canonicalize_topic(topic)
            earned = int(t_scores.get(topic, 0))
            weighted_correct[canon] += earned * weight
            weighted_total[canon] += int(total) * weight
            raw_correct[canon] += earned
            raw_total[canon] += int(total)

    results: list[dict[str, Any]] = []
    for topic, w_tot in weighted_total.items():
        if w_tot <= 0:
            continue
        w_acc = weighted_correct[topic] / w_tot
        raw_acc = (raw_correct[topic] / raw_total[topic]) if raw_total[topic] else 0.0
        if w_acc < 0.75 or raw_acc < 0.75:
            results.append(
                {
                    "topic": topic,
                    "raw_score": f"{raw_correct[topic]}/{raw_total[topic]}",
                    "weighted_accuracy": round(w_acc * 100, 1),
                    "recommendation": f"Prioritize {topic} in your next revision & quiz session.",
                }
            )
    results.sort(key=lambda item: (item["weighted_accuracy"], item["topic"]))
    return results