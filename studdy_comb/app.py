import os
import sqlite3
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from modules.member2 import repository
from modules.member3.retriever import KnowledgeBaseError, validated_notes
from modules.member3.view import render

root = Path(__file__).resolve().parent
for folder in (root, root.parent, root.parent.parent):
    load_dotenv(folder / ".env", override=False)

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
except KnowledgeBaseError as exc:
    st.error(str(exc))
except (sqlite3.Error, OSError, ValueError):
    st.error("Unable to load study notes. Check the data files and runtime folder.")
