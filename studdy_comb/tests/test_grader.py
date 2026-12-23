from modules.member4.grader import (
    aggregate_history_focus_areas,
    compute_attempt_id,
    grade_quiz,
)
from modules.member4.validator import QuizQuestion


def _sample_questions() -> list[QuizQuestion]:
    return [
        QuizQuestion(
            id=1,
            type="mcq",
            topic="tcp vs udp",
            question="Which protocol guarantees in-order delivery?",
            options=["UDP", "TCP", "DNS", "IP"],
            answer="TCP",
            explanation="TCP uses sequence numbers and ACKs.",
        ),
        QuizQuestion(
            id=2,
            type="true_false",
            topic="Deadlocks",
            question="Circular wait is one of Coffman's conditions.",
            options=["True", "False"],
            answer="True",
            explanation="Mutual exclusion, hold-and-wait, no preemption, circular wait.",
        ),
    ]


def test_grader_topic_sum_invariant_and_focus_areas():
    qs = _sample_questions()
    graded = grade_quiz(
        user_id="u1",
        quiz_session_id="s1",
        mode="random",
        difficulty="medium",
        question_type="mcq",
        questions=qs,
        user_answers={0: " tcp "},
        timed_out_indices={1},
        elapsed_sec=45,
    )
    assert graded["score"] == 1
    assert graded["total"] == 2
    assert sum(graded["topic_scores"].values()) == graded["score"]
    assert graded["per_question"][1]["user_answer"] == "Timed out"
    assert [a["topic"] for a in graded["areas_to_focus"]] == ["Deadlocks"]


def test_attempt_id_idempotency_and_history_focus():
    assert compute_attempt_id("u1", "s1", {0: "TCP "}) == compute_attempt_id("u1", "s1", {0: "tcp"})

    attempts = [
        {"topic_scores": {"Deadlocks": 0, "Normalization": 2}, "topic_totals": {"Deadlocks": 2, "Normalization": 2}},
        {"topic_scores": {"Deadlocks": 1, "Normalization": 2}, "topic_totals": {"Deadlocks": 2, "Normalization": 2}},
    ]
    focus = aggregate_history_focus_areas(attempts)
    assert [item["topic"] for item in focus] == ["Deadlocks"]