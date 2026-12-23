import sqlite3

import streamlit as st

from modules.member2.view import render

st.set_page_config(page_title="Notes library | StudyBuddy", page_icon=":books:")
try:
    render(st.session_state.get("user_id", "student"))
except (sqlite3.Error, OSError):
    st.error("Library unavailable. Check database access and disk space, then refresh.")
