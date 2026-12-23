"""Streamlit host for library UI tests independent of the standalone Study View."""
import streamlit as st

from modules.member2 import repository, view

view.render(st.session_state.get("user_id", repository.DEFAULT))
