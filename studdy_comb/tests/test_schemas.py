import json
from pathlib import Path

from modules.member4.validator import (
    fingerprint_question,
    simulate_malformed_output,
    validate_quiz_output,
)


def _mcq_item(qid: int = 1, **overrides):
    base = {
        "id": qid,
        "type": "mcq",
        "topic": "TCP vs UDP",
        "question": "Which protocol guarantees in-order delivery?",
        "options": ["UDP", "TCP", "DNS", "IP"],
        "answer": "TCP",
        "explanation": "TCP uses sequence numbers, ACKs, and retransmissions.",
    }
    base.update(overrides)
    return base


def test_sample_quiz_format_matches_schema():
    sample_path = Path("data/seed/sample_quiz_format.json")
    if not sample_path.exists():
        return
    data = json.loads(sample_path.read_text(encoding="utf-8"))
    outcome = validate_quiz_output(data, expected_count=len(data["questions"]))
    assert outcome.ok is True
    assert outcome.payload is not None
    assert outcome.payload.questions[1].options == ["True", "False"]


def test_accepts_fenced_json_and_canonicalizes_answer_case():
    payload = {
        "questions": [
            _mcq_item(i, id=i, answer="tcp" if i % 2 else "TCP", question=f"Question {i} about TCP?")
            for i in range(1, 6)
        ]
    }
    fenced = "```json\n" + json.dumps(payload) + "\n```"
    outcome = validate_quiz_output(fenced, expected_count=5)
    assert outcome.ok is True
    assert outcome.payload is not None
    assert outcome.payload.questions[0].answer == "TCP"


def test_rejects_duplicate_mcq_options_wrong_count_and_bad_answer():
    dup = validate_quiz_output(
        {"questions": [_mcq_item(1, options=["UDP", "udp", "TCP", "IP"])]},
        expected_count=1,
    )
    assert dup.ok is False

    bad_tf = validate_quiz_output(
        {
            "questions": [
                {
                    "id": 1,
                    "type": "true_false",
                    "topic": "DNS",
                    "question": "DNS resolves domain names to IP addresses.",
                    "options": ["Yes", "No"],
                    "answer": "Yes",
                    "explanation": "True/False must use True and False.",
                }
            ]
        },
        expected_count=1,
    )
    assert bad_tf.ok is False

    mismatch = validate_quiz_output({"questions": [_mcq_item(1, answer="ICMP")]}, expected_count=1)
    assert mismatch.ok is False

    dup_id = validate_quiz_output(
        {"questions": [_mcq_item(1), _mcq_item(1, question="Different question?")]},
        expected_count=2,
    )
    assert dup_id.ok is False

    out_of_range = validate_quiz_output({"questions": [_mcq_item(i) for i in range(1, 5)]}, expected_count=4)
    assert out_of_range.ok is False


def test_simulated_malformed_outputs_and_fingerprint():
    for mode in ("bad_json", "wrong_count", "bad_answer"):
        outcome = validate_quiz_output(simulate_malformed_output(mode), expected_count=5)
        assert outcome.ok is False

    assert fingerprint_question("  What is   TCP? ") == fingerprint_question("what is tcp?")