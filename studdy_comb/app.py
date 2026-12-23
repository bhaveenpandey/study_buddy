"""Shared StudyBuddy entry point with login and teammate pages."""

import sqlite3

import streamlit as st

from core import activity
from modules.member1.login import show_login
from modules.member1.view import show_dashboard_page, show_profile_page
from modules import member2
from modules.member2 import repository
from modules.member4 import history
from modules.member4.client import QuizClient
from modules.member2.view import render as render_notes
from modules.member3.retriever import KnowledgeBaseError, validated_notes
from modules.member3.view import render as render_study
from modules.member4.view import render_quiz_module, render_results


st.set_page_config(page_title="StudyBuddy", page_icon="📚", layout="wide")
st.markdown("""
<style>
.stApp { background: #f6f8fc; color: #18243a; }
.block-container { max-width: 1200px; padding-top: 2rem; }
div[data-testid="stSidebar"] { background: #edf2ff; }
div[data-testid="stMetric"] { background: white; border: 1px solid #e0e7f2;
  border-radius: 18px; padding: 20px; box-shadow: 0 6px 20px #24375b0b; }
div[data-testid="stMetric"] *, div[data-testid="stMetric"] label,
div[data-testid="stMetric"] [data-testid="stMetricValue"] { color: #18243a !important; }
.hero { background: linear-gradient(115deg,#3049af,#7768d1); color: white;
  padding: 28px 32px; border-radius: 20px; margin-bottom: 22px; }
.hero h1 { color: white; margin: 0; }
.hero p { color: #f0efff; margin: 8px 0 0; }
.empty { background: white; border: 1px solid #e0e7f2; border-radius: 18px;
  padding: 24px; color: #52637d; margin-bottom: 16px; }
</style>
""", unsafe_allow_html=True)

st.session_state.setdefault("page", "Dashboard")
st.session_state.setdefault("student", None)
if st.session_state.student is None:
    show_login()
    st.stop()

user_id = str(st.session_state.student["id"])
with st.sidebar:
    st.title("📚 StudyBuddy")
    st.text(st.session_state.student["email"])
    st.divider()
    for page in ("Dashboard", "Notes Library", "Study AI", "Quiz & Practice", "Results", "Profile"):
        if st.button(page, key=f"nav_{page}", width="stretch",
                     type="primary" if st.session_state.page == page else "secondary"):
            st.session_state.page = page
            st.rerun()
    st.divider()
    if st.button("Logout", width="stretch"):
        st.session_state.clear()
        st.rerun()

def render_page(page):
    if page == "Profile":
        show_profile_page()
        return
    if page == "Results":
        render_results(user_id, history.load)
        return
    if page == "Notes Library":
        render_notes(user_id)
        return

    try:
        repository.seed(user_id)
    except (ValueError, UnicodeError):
        st.error("Could not initialize the notes index. Check the seed documents and runtime signing key.")
        return
    rows = repository.list_notes(user_id)
    if page == "Dashboard":
        attempts = [history.dashboard_record(item) for item in history.load(user_id)]
        show_dashboard_page(notes=rows, attempts=attempts, database_configured=True,
                            activity=activity.recent(user_id))
    elif page == "Study AI":
        render_study(validated_notes(rows) if rows else [],
                     on_study=lambda note: activity.record(user_id, note.note_id))
    elif page == "Quiz & Practice":
        render_quiz_module(
            user_id=user_id,
            available_subjects=sorted({row["subject"] for row in rows}),
            available_notes=rows,
            notes_reader=member2,
            vector_reader=member2,
            llm_client=QuizClient(),
            save_attempt_cb=lambda attempt: history.save(user_id, attempt),
            load_attempts_cb=history.load,
        )


try:
    render_page(st.session_state.page)
except (KnowledgeBaseError, history.HistoryError) as error:
    st.error(str(error))
except (sqlite3.Error, OSError):
    st.error("Could not access saved data. Check the data folder permissions and disk space.")
