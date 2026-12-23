"""Dashboard calculations independent of Streamlit and database details.

Attempt format to agree with the quiz teammate:
{"topic_results": [{"topic": "Algebra", "correct": 3, "total": 5}],
 "correct": 3, "total": 5, "completed_at": "2026-12-23T10:00:00"}
The topic totals must add up to the quiz totals.
"""

from collections import defaultdict
from datetime import datetime


def summarize(notes, attempts):
    """Return real progress or raise ValueError for inconsistent saved results."""
    topic_totals = defaultdict(lambda: [0, 0])
    scores = []
    for attempt in attempts:
        correct, total = attempt["correct"], attempt["total"]
        if type(correct) is not int or type(total) is not int or total <= 0 or not 0 <= correct <= total:
            raise ValueError("A quiz attempt has invalid correct/total counts.")
        topics = attempt["topic_results"]
        if not topics:
            raise ValueError("A quiz attempt has no topic results.")
        topic_correct = topic_total = 0
        for result in topics:
            name, right, count = result["topic"], result["correct"], result["total"]
            if not isinstance(name, str) or not name.strip() or type(right) is not int or type(count) is not int or count <= 0 or not 0 <= right <= count:
                raise ValueError("A quiz attempt has invalid topic results.")
            topic_correct += right
            topic_total += count
            topic_totals[name][0] += right
            topic_totals[name][1] += count
        if (topic_correct, topic_total) != (correct, total):
            raise ValueError("Topic scores do not match the quiz total.")
        scores.append(correct / total * 100)
    weak_topics = {name: right / count * 100 for name, (right, count) in topic_totals.items()
                   if right / count < 0.6}
    return {
        "total_notes": len(notes), "completed_quizzes": len(attempts),
        "average_score": sum(scores) / len(scores) if scores else None,
        "scores": scores, "weak_topics": weak_topics, "topics": dict(topic_totals),
    }


def sorted_attempts(attempts):
    """Newest first; invalid timestamps are shown last."""
    def date(attempt):
        try:
            return datetime.fromisoformat(attempt.get("completed_at", "")).timestamp()
        except (TypeError, ValueError):
            return float("-inf")
    return sorted(attempts, key=date, reverse=True)
