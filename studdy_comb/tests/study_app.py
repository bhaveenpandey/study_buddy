"""Standalone Study View harness retained for its existing UI tests."""

import os
import sqlite3

import streamlit as st

from modules.member2 import repository
from modules.member3.retriever import KnowledgeBaseError, validated_notes
from modules.member3.view import render


st.set_page_config(page_title="Study View | StudyBuddy", page_icon=":material/school:")
user = st.session_state.get("user_id", repository.DEFAULT)
local_export = user == repository.DEFAULT and bool(os.getenv("KNOWLEDGE_BASE_PATH"))
try:
    if local_export:
        render()
    else:
        repository.seed(user)
        rows = repository.list_notes(user)
        render(validated_notes(rows) if rows else [])
except KnowledgeBaseError as error:
    st.error(str(error))
except (sqlite3.Error, OSError, ValueError):
    st.error("Unable to load study notes. Check the data files and runtime folder.")
