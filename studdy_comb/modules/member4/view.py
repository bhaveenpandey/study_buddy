from __future__ import annotations

import time
import uuid
from typing import Any, Callable

import streamlit as st

from modules.member4 import (
    LLMQuizClient,
    aggregate_history_focus_areas,
    generate_validated_quiz,
    grade_quiz,
    load_attempts_with_fallback,
    save_attempt_with_fallback,
)
from modules.member4.retriever import Member2NotesReader, Member2VectorReader
from modules.member4.validator import QuizQuestion, fingerprint_question, simulate_malformed_output


def _seen_state_keys(user_id: str) -> tuple[str, str]:
    safe_user = "".join(ch if ch.isalnum() else "_" for ch in user_id)
    return f"m4_seen_hashes_{safe_user}", f"m4_seen_stems_{safe_user}"


def _render_question_body(question: QuizQuestion, session_key: str, disabled: bool = False) -> None:
    st.caption(f"Q{question.id} · Topic: **{question.topic}** · Type: `{question.type}`")
    st.markdown(f"### {question.question}")

    if question.source_chunk_ids:
        st.caption(f"Grounded chunks: {', '.join(question.source_chunk_ids)}")

    draft_answers: dict[int, str] = st.session_state.get(f"{session_key}_answers", {})
    idx = int(st.session_state.get(f"{session_key}_idx", 0))
    current_val = draft_answers.get(idx)

    options = ["True", "False"] if question.type == "true_false" else question.options
    default_index = options.index(current_val) if current_val in options else None

    picked = st.radio(
        "Select your answer",
        options=options,
        index=default_index,
        key=f"{session_key}_radio_{idx}",
        disabled=disabled,
    )
    if picked is not None:
        draft_answers[idx] = picked
        st.session_state[f"{session_key}_answers"] = draft_answers


def _render_runner_controls(
    questions: list[QuizQuestion],
    session_key: str,
    on_submit: Callable[[], None],
) -> None:
    idx = int(st.session_state.get(f"{session_key}_idx", 0))
    total = len(questions)

    col_prev, col_next, col_submit = st.columns([1, 1, 1.4])
    with col_prev:
        if st.button("Previous", key=f"{session_key}_prev", disabled=idx <= 0, width="stretch"):
            st.session_state[f"{session_key}_idx"] = idx - 1
            st.rerun()
    with col_next:
        if st.button("Next", key=f"{session_key}_next", disabled=idx >= total - 1, width="stretch"):
            st.session_state[f"{session_key}_idx"] = idx + 1
            st.rerun()
    with col_submit:
        if st.button("Submit Quiz", type="primary", key=f"{session_key}_submit", width="stretch"):
            on_submit()


def _render_attempt_result(attempt: dict[str, Any]) -> None:
    score = int(attempt.get("score", 0))
    total = int(attempt.get("total", 0))
    pct = attempt.get("accuracy_pct", 0.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Score", f"{score} / {total}")
    c2.metric("Accuracy", f"{pct}%")
    c3.metric("Mode", "Subject-wise" if attempt.get("mode") == "subject" else "Random")
    c4.metric("Time Taken", f"{attempt.get('elapsed_sec', 0)}s")

    st.subheader("Score by Topic")
    t_scores = attempt.get("topic_scores", {})
    t_totals = attempt.get("topic_totals", {})
    if sum(t_scores.values()) != score:
        st.warning("Topic score reconciliation mismatch detected; verify grading invariants.")

    rows = [
        {
            "Topic": topic,
            "Score": f"{t_scores.get(topic, 0)} / {t_totals.get(topic, 0)}",
            "Accuracy %": round((t_scores.get(topic, 0) / max(1, t_totals.get(topic, 1))) * 100, 1),
        }
        for topic in sorted(t_totals.keys())
    ]
    if rows:
        st.dataframe(rows, width="stretch", hide_index=True)

    st.subheader("Areas to Focus On")
    focus_areas = attempt.get("areas_to_focus", [])
    if not focus_areas:
        st.success("All topics are at or above 70% accuracy for this attempt.")
    else:
        for area in focus_areas:
            st.warning(
                f"**{area['topic']}** ({area['accuracy']}% — {area['score']}/{area['total']}): "
                f"{area['recommendation']}"
            )

    st.subheader("Question-by-Question Review")
    for item in attempt.get("per_question", []):
        badge = "Correct" if item["is_correct"] else ("Timed Out" if item.get("timed_out") else "Incorrect")
        with st.expander(f"Q{item['question_id']} [{badge}] — {item['topic']}: {item['question']}"):
            st.write(f"**Your answer:** {item['user_answer']}")
            st.write(f"**Correct answer:** {item['correct_answer']}")
            st.write(f"**Explanation:** {item['explanation']}")


def render_quiz_module(
    *,
    user_id: str,
    available_notes: list[dict] | None = None,
    available_subjects: list[str] | None = None,
    vector_reader: Member2VectorReader | None = None,
    notes_reader: Member2NotesReader | None = None,
    llm_client: LLMQuizClient | None = None,
    save_attempt_cb: Callable[[dict[str, Any]], None] | None = None,
    load_attempts_cb: Callable[[str], list[dict[str, Any]]] | None = None,
) -> None:
    st.header("Quiz & Practice")
    subjects = available_subjects or []
    active = st.session_state.get("m4_active_quiz")
    if active and not active["submitted"]:
        _run_quiz(user_id, active, save_attempt_cb)
        return
    if not subjects:
        st.info("Add a note in Notes Library before starting a quiz.")
        return
    hashes_key, stems_key = _seen_state_keys(user_id)
    st.session_state.setdefault(hashes_key, [])
    st.session_state.setdefault(stems_key, [])

    mode_label = st.radio(
        "Choose Quiz Mode",
        options=["Subject-wise Quiz", "Random Quiz"],
        horizontal=True,
        key="m4_quiz_mode_radio",
    )
    mode = "subject" if mode_label == "Subject-wise Quiz" else "random"

    document_id = None
    col_a, col_b = st.columns(2)
    with col_a:
        selected_subject = subjects[0]
        if mode == "subject":
            selected_subject = st.selectbox("Subject", options=subjects, key="m4_subject")
            documents = {n["id"]: n for n in available_notes or [] if n["subject"] == selected_subject}
            if documents:
                document_id = st.selectbox(
                    "Document", [None, *documents],
                    format_func=lambda i: "All documents" if i is None else
                    f"{documents[i]['title']} · {documents[i]['date']} · {i[:8]}",
                )
        else:
            st.info("Random mode pulls across all verified subjects/notes in the library.")
    with col_b:
        topic_filter = st.text_input(
            "Optional Topic Filter",
            placeholder="e.g., TCP vs UDP, Normalization, Deadlocks",
            key="m4_topic",
        )

    if mode == "random":
        c1, c2, c3, c4 = st.columns(4)
        question_count = c1.slider("Questions", min_value=5, max_value=10, value=5, key="m4_rand_count")
        difficulty = c2.selectbox("Difficulty", options=["easy", "medium", "hard"], index=1, key="m4_rand_diff")
        question_type = c3.selectbox("Type", options=["mcq", "true_false"], index=0, key="m4_rand_type")
        time_limit_sec = c4.number_input(
            "Timer (sec)", min_value=30, max_value=1800, value=180, step=15, key="m4_rand_timer"
        )
    else:
        c1, c2, c3, c4 = st.columns(4)
        question_count = c1.selectbox("Questions", options=[5, 6, 7, 8, 9, 10], index=0, key="m4_sub_count")
        difficulty = c2.selectbox("Difficulty", options=["easy", "medium", "hard"], index=1, key="m4_sub_diff")
        question_type = c3.selectbox("Type", options=["mcq", "true_false"], index=0, key="m4_sub_type")
        time_limit_sec = c4.number_input(
            "Timer (sec)", min_value=30, max_value=1800, value=180, step=15, key="m4_sub_timer"
        )

    with st.expander("Developer / Demo Controls"):
        sim_bad = st.checkbox("Simulate malformed LLM output (demo only)", value=False, key="m4_sim_bad")
        sim_mode = st.selectbox(
            "Simulated failure mode",
            options=["bad_json", "wrong_count", "bad_answer"],
            disabled=not sim_bad,
            key="m4_sim_mode",
        )
        if st.button("Reset Seen-Question Anti-Repeat Memory", key="m4_reset_seen"):
            st.session_state[hashes_key] = []
            st.session_state[stems_key] = []
            st.success("Cleared recent question history for fresh generation.")

    popup = st.checkbox("Open questions in a pop-up", value=False)
    if st.button("Start Quiz", type="primary", key="m4_start_btn"):
        bad_payload = simulate_malformed_output(sim_mode) if sim_bad else None
        outcome = generate_validated_quiz(
            llm_client=llm_client,
            vector_reader=vector_reader,
            notes_reader=notes_reader,
            user_id=user_id,
            mode=mode,
            count=int(question_count),
            difficulty=str(difficulty),
            question_type=str(question_type),
            subject=selected_subject if mode == "subject" else None,
            note_ids=[document_id] if document_id else None,
            topic_filter=topic_filter.strip() or None,
            recent_question_hashes=list(st.session_state.get(hashes_key, [])),
            recent_question_stems=list(st.session_state.get(stems_key, [])),
            simulated_bad_output=bad_payload,
        )
        if not outcome.ok or not outcome.questions:
            st.error(f"[{outcome.error_code or 'error'}] {outcome.message}")
            if outcome.validation_errors:
                st.caption("Validation details: " + " | ".join(outcome.validation_errors))
        else:
            new_hashes = [fingerprint_question(q.question) for q in outcome.questions]
            new_stems = [q.question for q in outcome.questions]
            st.session_state[hashes_key] = (list(st.session_state.get(hashes_key, [])) + new_hashes)[-80:]
            st.session_state[stems_key] = (list(st.session_state.get(stems_key, [])) + new_stems)[-40:]

            session_id = f"quiz_{uuid.uuid4().hex[:10]}"
            st.session_state["m4_active_quiz"] = {
                "session_id": session_id,
                "mode": mode,
                "subject": selected_subject if mode == "subject" else None,
                "difficulty": difficulty,
                "question_type": question_type,
                "index_id": outcome.index_id,
                "run_nonce": outcome.run_nonce,
                "questions": outcome.questions,
                "started_at": time.monotonic(),
                "duration_sec": int(time_limit_sec),
                "submitted": False,
                "popup_open": popup,
            }
            st.session_state[f"{session_id}_idx"] = 0
            st.session_state[f"{session_id}_answers"] = {}
            st.session_state[f"{session_id}_timed_out"] = []
            if outcome.repaired_once:
                st.info("Recovered via one-shot schema repair before starting.")
            st.rerun()


    last_result = st.session_state.get("m4_last_result")
    if last_result:
        st.divider()
        saved, status_msg = st.session_state.get("m4_last_save_status", (True, ""))
        if saved:
            st.caption(status_msg)
        else:
            st.warning(status_msg)
        _render_attempt_result(last_result)



@st.fragment(run_every=1)
def _clock(active):
    remaining = active["duration_sec"] - int(time.monotonic() - active["started_at"])
    if remaining <= 0:
        st.rerun()
    st.progress(remaining / active["duration_sec"], text=f"Time left: {remaining}s")


def _run_quiz(user_id, active, save_attempt_cb):
    session_id = active["session_id"]
    questions: list[QuizQuestion] = active["questions"]
    elapsed = int(time.monotonic() - active["started_at"])
    remaining = max(0, int(active["duration_sec"]) - elapsed)
    q_idx = int(st.session_state.get(f"{session_id}_idx", 0))

    st.divider()
    st.subheader(f"Question {q_idx + 1} of {len(questions)}")

    def _finalize_submission() -> None:
        answers = st.session_state.get(f"{session_id}_answers", {})
        elapsed = min(active["duration_sec"], int(time.monotonic() - active["started_at"]))
        timed_out_set = set(range(len(questions))) - answers.keys() if elapsed >= active["duration_sec"] else set()
        graded = grade_quiz(
            user_id=user_id,
            quiz_session_id=session_id,
            mode=active["mode"],
            difficulty=active["difficulty"],
            question_type=active["question_type"],
            questions=questions,
            user_answers=answers,
            timed_out_indices=timed_out_set,
            elapsed_sec=elapsed,
            index_id=active.get("index_id"),
            subject=active.get("subject"),
        )
        saved, status_msg = save_attempt_with_fallback(graded, save_callback=save_attempt_cb)
        if not saved:
            st.error(status_msg)
            return
        active["submitted"] = True
        active["popup_open"] = False
        st.session_state["m4_active_quiz"] = active
        st.session_state["m4_last_result"] = graded
        st.session_state["m4_last_save_status"] = (saved, status_msg)
        st.rerun()

    if remaining == 0:
        st.warning("Time expired. Submit your recorded answers.")
        if st.button("Submit Quiz", type="primary"):
            _finalize_submission()
        return
    _clock(active)
    use_dialog = hasattr(st, "dialog") and bool(active.get("popup_open", True))
    if use_dialog:
        @st.dialog(f"Question {q_idx + 1} of {len(questions)}")
        def _question_popup() -> None:
            if time.monotonic() - active["started_at"] >= active["duration_sec"]:
                st.rerun()
            cur_idx = int(st.session_state.get(f"{session_id}_idx", 0))
            _render_question_body(questions[cur_idx], session_id, disabled=False)
            _render_runner_controls(questions, session_id, _finalize_submission)

        _question_popup()
        if st.button("Re-open Question Pop-Up", key=f"{session_id}_reopen"):
            active["popup_open"] = True
            st.session_state["m4_active_quiz"] = active
            st.rerun()
    else:
        with st.container(border=True):
            _render_question_body(questions[q_idx], session_id, disabled=False)
            _render_runner_controls(questions, session_id, _finalize_submission)



def render_results(user_id, load_attempts_cb):
    st.header("Results & Performance")
    history = load_attempts_with_fallback(user_id=user_id, load_callback=load_attempts_cb)
    if not history:
        st.info("No saved quiz attempts yet for this profile. Complete a quiz to build your history.")
        return

    st.subheader("Overall Areas to Focus On (Across History)")
    overall_focus = aggregate_history_focus_areas(history)
    if not overall_focus:
        st.success("No weak topics below 75% weighted accuracy across your saved attempts.")
    else:
        for item in overall_focus:
            st.warning(
                f"**{item['topic']}** — Weighted accuracy: {item['weighted_accuracy']}% "
                f"(Raw: {item['raw_score']}) · {item['recommendation']}"
            )

    st.subheader("Attempt History")
    summary_rows = [
        {
            "Attempt ID": r.get("attempt_id"),
            "Date (UTC)": str(r.get("submitted_at", ""))[:19],
            "Mode": r.get("mode"),
            "Subject": r.get("subject"),
            "Score": f"{r.get('score', 0)}/{r.get('total', 0)}",
            "Accuracy %": r.get("accuracy_pct", 0.0),
        }
        for r in reversed(history)
    ]
    st.dataframe(summary_rows, width="stretch", hide_index=True)

    options_map = {
        f"{r.get('attempt_id')} ({r.get('score')}/{r.get('total')})": r for r in reversed(history)
    }
    picked_label = st.selectbox("Inspect Past Attempt", options=list(options_map.keys()), key="m4_history_pick")
    if picked_label:
        _render_attempt_result(options_map[picked_label])
