"""Shubham's dashboard and optional demo profile UI."""

from html import escape

import streamlit as st

from modules.member1.dashboard import sorted_attempts, summarize


def show_profile_page():
    st.title("Student profile")
    st.caption("Optional demo name only. This is not authentication and may reset on refresh.")
    st.text_input("Your name", key="student_name", placeholder="e.g. Shubham")


def show_dashboard_page(notes=None, attempts=None, database_configured=False):
    name = st.session_state.get("student_name", "").strip()
    greeting = f"Welcome back, {escape(name)}!" if name else "Welcome to your dashboard!"
    st.markdown(f"<div class='hero'><h1>{greeting}</h1><p>Keep your revision moving, one step at a time.</p></div>", unsafe_allow_html=True)

    if notes is None or attempts is None:
        if not database_configured:
            st.warning("DATABASE_URL is missing. Add it to the local .env file when the team is ready to connect Neon.")
        st.info("Saved progress is not connected yet. The team needs to agree on the Neon table schema and quiz-result format first; no sample scores are shown.")
        notes, attempts = [], []
        connected = False
    else:
        connected = True

    try:
        progress = summarize(notes, attempts)
    except (KeyError, TypeError, ValueError) as error:
        st.error(f"Saved quiz data is inconsistent: {error}")
        return

    total_notes, completed, average = st.columns(3)
    total_notes.metric("Total notes", progress["total_notes"] if connected else "—")
    completed.metric("Quizzes completed", progress["completed_quizzes"] if connected else "—")
    average.metric("Average quiz score", f"{progress['average_score']:.1f}%" if progress["average_score"] is not None else "—")

    recent, trend = st.columns(2)
    with recent:
        st.subheader("Recent quiz attempts")
        if attempts:
            for attempt in sorted_attempts(attempts)[:5]:
                score = attempt["correct"] / attempt["total"] * 100
                st.write(f"{attempt.get('completed_at', 'Date unavailable')} · {score:.1f}%")
        else:
            st.markdown("<div class='empty'>No quiz attempts yet. Complete a quiz to see your history.</div>", unsafe_allow_html=True)
    with trend:
        st.subheader("Score trend")
        if progress["scores"]:
            st.line_chart(progress["scores"], x_label="Attempt", y_label="Score (%)")
        else:
            st.markdown("<div class='empty'>No scores yet. Your trend will appear after a quiz.</div>", unsafe_allow_html=True)

    st.subheader("Weak topics")
    if progress["weak_topics"]:
        for topic, score in sorted(progress["weak_topics"].items(), key=lambda item: item[1]):
            st.write(f"{topic}: {score:.1f}%")
    else:
        st.markdown("<div class='empty'>No weak topics identified yet.</div>", unsafe_allow_html=True)
