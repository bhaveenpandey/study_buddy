"""Progress overview. Pass real notes and attempt records here later."""

from statistics import mean

import streamlit as st


def show_dashboard(notes, quiz_attempts):
    st.markdown("<div class='hero'><h1>Welcome to your dashboard 👋</h1><p>Your revision journey starts here. This is a demo with no connected data.</p></div>", unsafe_allow_html=True)

    scores = [attempt["score"] for attempt in quiz_attempts if attempt.get("score") is not None]
    columns = st.columns(3)
    columns[0].metric("Total notes", len(notes))
    columns[1].metric("Quizzes completed", len(quiz_attempts))
    columns[2].metric("Average quiz score", f"{mean(scores):.0f}%" if scores else "—")

    st.write("")
    recent, trend = st.columns(2)
    with recent:
        st.subheader("Recent quiz attempts")
        if quiz_attempts:
            for attempt in reversed(quiz_attempts[-5:]):
                st.write(f"{attempt.get('topic', 'Untitled quiz')} · {attempt.get('score', '—')}%")
        else:
            st.markdown("<div class='empty'>No quiz attempts yet. Completed quizzes will appear here.</div>", unsafe_allow_html=True)
    with trend:
        st.subheader("Score trend")
        if scores:
            st.line_chart(scores)
        else:
            st.markdown("<div class='empty'>No score trend yet. Take a quiz to start tracking progress.</div>", unsafe_allow_html=True)

    st.subheader("Weak topics")
    weak_topics = sorted({attempt.get("topic", "Untitled quiz") for attempt in quiz_attempts if attempt.get("score") is not None and attempt["score"] < 60})
    if weak_topics:
        st.write(", ".join(weak_topics))
    else:
        st.markdown("<div class='empty'>No weak topics identified yet. Quiz results will help highlight areas to revisit.</div>", unsafe_allow_html=True)
