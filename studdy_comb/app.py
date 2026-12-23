"""Shared StudyBuddy entry point with login and teammate pages."""

import sqlite3

import streamlit as st

from modules.member1.login import show_login
from modules.member1.view import show_dashboard_page, show_profile_page
from modules.member2 import repository
from modules.member2.view import render as render_notes
from modules.member3.retriever import KnowledgeBaseError, validated_notes
from modules.member3.view import render as render_study
from modules.member4.view import render_quiz_module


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
    st.caption("Revision & Quiz Coach")
    st.divider()
    for page in ("Dashboard", "Notes Library", "Study View", "Quiz", "Results", "Profile"):
        if st.button(page, key=f"nav_{page}", use_container_width=True,
                     type="primary" if st.session_state.page == page else "secondary"):
            st.session_state.page = page
            st.rerun()
    st.divider()
    if st.button("Logout", use_container_width=True):
        st.session_state.student = None
        st.session_state.page = "Dashboard"
        st.rerun()

if st.session_state.page == "Dashboard":
    show_dashboard_page(notes=None, attempts=None, database_configured=True)
elif st.session_state.page == "Profile":
    show_profile_page()
elif st.session_state.page == "Notes Library":
    render_notes(user_id)
elif st.session_state.page == "Study View":
    try:
        repository.seed(user_id)
        rows = repository.list_notes(user_id)
        render_study(validated_notes(rows) if rows else [])
    except KnowledgeBaseError as error:
        st.error(str(error))
    except (sqlite3.Error, OSError, ValueError):
        st.error("Unable to load study notes. Check the local library data.")
elif st.session_state.page in ("Quiz", "Results"):
    render_quiz_module(user_id=user_id)
