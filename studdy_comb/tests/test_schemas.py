import json
from pathlib import Path

from modules.member4.validator import simulate_malformed_output, validate_quiz_output


def test_sample_quiz_format_matches_schema():
    sample_path = Path("data/seed/sample_quiz_format.json")
    if not sample_path.exists():
        return
    data = json.loads(sample_path.read_text(encoding="utf-8"))
    outcome = validate_quiz_output(data, expected_count=len(data["questions"]))
    assert outcome.ok is True
    assert outcome.payload is not None
    assert outcome.payload.questions[1].options == ["True", "False"]


def test_rejects_duplicate_mcq_options_and_bad_answer():
    bad = {
        "questions": [
            {
                "id": 1,
                "type": "mcq",
                "topic": "TCP vs UDP",
                "question": "Which protocol is connectionless?",
                "options": ["UDP", "udp", "TCP", "IP"],
                "answer": "UDP",
                "explanation": "UDP does not establish a connection.",
            }
        ]
    }
    outcome = validate_quiz_output(bad, expected_count=1)
    assert outcome.ok is False


def test_simulated_malformed_outputs_fail_validation():
    for mode in ("bad_json", "wrong_count", "bad_answer"):
        outcome = validate_quiz_output(simulate_malformed_output(mode), expected_count=5)
        assert outcome.ok is False