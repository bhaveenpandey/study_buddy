from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator


class QuizQuestion(BaseModel):
    id: int = Field(ge=1)
    type: Literal["mcq", "true_false"]
    topic: str = Field(min_length=2)
    question: str = Field(min_length=5)
    options: list[str]
    answer: str
    explanation: str = Field(min_length=5)
    source_chunk_ids: list[str] = Field(default_factory=list)
    evidence_quote: str | None = None

    @field_validator("topic", "question", "answer", "explanation")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        cleaned = re.sub(r"\s+", " ", value).strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("options")
    @classmethod
    def clean_options(cls, value: list[str]) -> list[str]:
        cleaned = [re.sub(r"\s+", " ", opt).strip() for opt in value if opt and opt.strip()]
        if len(cleaned) != len(value):
            raise ValueError("Options cannot contain empty strings")
        seen: set[str] = set()
        for opt in cleaned:
            lowered = opt.lower()
            if lowered in seen:
                raise ValueError("Duplicate options are not allowed")
            seen.add(lowered)
        return cleaned

    @model_validator(mode="after")
    def validate_format_and_answer(self) -> "QuizQuestion":
        if self.type == "mcq" and len(self.options) != 4:
            raise ValueError("MCQ must have exactly 4 options")
        if self.type == "true_false":
            if {opt.lower() for opt in self.options} != {"true", "false"}:
                raise ValueError("True/False options must be True and False")
            self.options = ["True", "False"]

        matched = next(
            (opt for opt in self.options if opt.lower() == self.answer.lower()),
            None,
        )
        if matched is None:
            raise ValueError("Answer must match one of the options")
        self.answer = matched
        return self


class QuizPayload(BaseModel):
    questions: list[QuizQuestion]


@dataclass
class ValidationOutcome:
    ok: bool
    payload: QuizPayload | None = None
    errors: list[str] | None = None
    normalized_raw_text: str | None = None


def fingerprint_question(question_text: str) -> str:
    """Deterministic fingerprint used to avoid repeating identical questions across runs."""
    normalized = re.sub(r"\s+", " ", question_text.strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def raw_text_truncate(text: str, limit: int = 1800) -> str:
    return text if len(text) <= limit else text[:limit] + "...[truncated]"


def extract_json_object(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Safely parse a JSON object from LLM output without eval/exec."""
    text = raw_text.strip()
    if not text:
        return None, "Empty LLM response"

    fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text, flags=re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None, f"JSON parse error: {exc.msg}"
        else:
            return None, f"JSON parse error: {exc.msg}"

    if not isinstance(parsed, dict):
        return None, "Top-level JSON value must be an object with a 'questions' list"
    return parsed, None


def validate_quiz_output(raw_payload: dict[str, Any] | str, expected_count: int) -> ValidationOutcome:
    if expected_count < 5 or expected_count > 10:
        return ValidationOutcome(
            ok=False,
            errors=[f"expected_count must be between 5 and 10, got {expected_count}"],
        )

    if isinstance(raw_payload, str):
        parsed_dict, parse_err = extract_json_object(raw_payload)
        if parse_err or parsed_dict is None:
            return ValidationOutcome(
                ok=False,
                errors=[parse_err or "Invalid JSON"],
                normalized_raw_text=raw_text_truncate(raw_payload),
            )
    else:
        parsed_dict = raw_payload

    serialized = json.dumps(parsed_dict)
    try:
        payload = QuizPayload.model_validate(parsed_dict)
    except ValidationError as exc:
        errs = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()]
        return ValidationOutcome(
            ok=False,
            errors=errs,
            normalized_raw_text=raw_text_truncate(serialized),
        )

    if len(payload.questions) != expected_count:
        return ValidationOutcome(
            ok=False,
            errors=[f"Expected {expected_count} questions, got {len(payload.questions)}"],
            normalized_raw_text=raw_text_truncate(serialized),
        )

    ids = [q.id for q in payload.questions]
    if len(ids) != len(set(ids)):
        return ValidationOutcome(
            ok=False,
            errors=["Question IDs must be unique"],
            normalized_raw_text=raw_text_truncate(serialized),
        )

    return ValidationOutcome(ok=True, payload=payload, errors=[], normalized_raw_text=serialized)


def simulate_malformed_output(mode: str = "bad_json") -> str:
    """Dev/demo-only malformed LLM payloads for demonstrating non-crashing recovery."""
    if mode == "wrong_count":
        return json.dumps(
            {
                "questions": [
                    {
                        "id": 1,
                        "type": "mcq",
                        "topic": "TCP vs UDP",
                        "question": "Which protocol guarantees in-order delivery?",
                        "options": ["UDP", "TCP", "DNS", "IP"],
                        "answer": "TCP",
                        "explanation": "TCP uses sequence numbers and ACKs.",
                    }
                ]
            }
        )
    if mode == "bad_answer":
        return json.dumps(
            {
                "questions": [
                    {
                        "id": 1,
                        "type": "mcq",
                        "topic": "Normalization",
                        "question": "Which normal form removes transitive dependencies?",
                        "options": ["1NF", "2NF", "3NF", "BCNF"],
                        "answer": "4NF",
                        "explanation": "3NF removes transitive dependencies.",
                    }
                ]
            }
        )
    return '{"questions": [ {"id": 1, "type": "mcq", "question": "Broken JSON'