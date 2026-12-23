import json
from datetime import date
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from defusedxml.common import DefusedXmlException
from lxml.etree import XMLSyntaxError
from openpyxl.utils.exceptions import InvalidFileException
from pypdf.errors import PyPdfError

import streamlit as st

import sqlite3
from . import repository as db
from .parser import FORMATS
from . import vector_store


@st.dialog("Add note", width="large")
def add(user_id):
    upload = st.segmented_control("Source", ["Upload file", "Paste text"],
                                  default="Upload file", selection_mode="single")
    if not upload:
        return
    file = None
    if upload == "Upload file":
        file = st.file_uploader("Choose a document", type=FORMATS)
        st.caption("Text-based PDFs, Word (.docx), PowerPoint, Excel, JSON, Markdown and more.")
    else:
        body = st.text_area("Note content", height=180)
    title = st.text_input("Title", Path(file.name).stem if file else "")
    topic = st.text_input("Topic (optional)", placeholder="Uses the title if left blank")
    left, right = st.columns(2)
    subject = left.text_input("Subject")
    day = right.date_input("Note date", date.today())
    if st.button("Save note", type="primary"):
        if upload == "Upload file" and file is None:
            st.warning("Choose a file first.")
            return
        try:
            if file:
                db.create_note(file.name, file.getvalue(), title, subject, day, user_id=user_id, topic=topic)
            else:
                db.create_note("pasted.txt", body.encode(), title, subject, day, "paste", user_id=user_id, topic=topic)
        except (UnicodeError, json.JSONDecodeError):
            st.error("Check the text encoding or JSON syntax and try again.")
        except ValueError as exc:
            st.error(str(exc))
        except (OSError, sqlite3.Error):
            st.error("Save failed. Check write access to the database and knowledge_base.json.")
        except (BadZipFile, KeyError, ParseError, XMLSyntaxError, DefusedXmlException,
                InvalidFileException, PyPdfError, RuntimeError):
            st.error("Could not save this document. Check the format, password protection and storage.")
        else:
            st.session_state["saved_profile"] = user_id
            st.rerun()


@st.dialog("Delete note?")
def confirm(note, user_id):
    st.write("This permanently removes the original and extracted JSON from this library.")
    st.text(note["title"])
    if st.button("Delete permanently", type="primary"):
        try:
            db.delete_note(note["id"], user_id)
        except (OSError, sqlite3.Error):
            st.error("Could not remove all files. Check folder permissions.")
            return
        st.rerun()
    if st.button("Cancel"):
        st.rerun()


@st.dialog("View note", width="large")
def view(note, user_id):
    name = note["filename"]
    raw = db.original(note["id"], user_id)
    if raw is None:
        st.warning("This note is no longer available.")
        return
    st.subheader(note["title"])
    st.caption(f'{note["subject"]} · {note["date"]} · {name}')
    st.download_button("Download original", raw, name, icon=":material/download:")
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        st.pdf(raw, height=550)
        with st.expander("Extracted text"):
            st.text(note["content"])
    elif ext == ".json":
        st.json(note["content"])
    elif ext in {".md", ".markdown"}:
        st.code(note["content"], language="markdown", wrap_lines=True)
    else:
        st.caption("Extracted text")
        st.text(note["content"])


def render(user_id):
    st.markdown("### :material/menu_book: StudyBuddy")
    st.divider()
    heading, action = st.columns([4, 1], vertical_alignment="center")
    heading.title("Notes library")
    if action.button("Add note", icon=":material/add:", type="primary", width="stretch"):
        add(user_id)
    try:
        db.seed(user_id)
    except (FileNotFoundError, UnicodeError):
        st.warning("Sample notes unavailable. Check data/seed and refresh.")
    except (OSError, ValueError):
        st.error("Could not synchronize the library. Check the sample files and runtime folder.")
        return
    rows = db.list_notes(user_id)
    if st.session_state.pop("saved_profile", None) == user_id:
        if user_id == db.DEFAULT:
            st.success(f"Saved to SQLite and knowledge_base.json. Library total: {len(rows)} notes.")
        else:
            st.success("Saved to your library.")
    grouped = db.knowledge_base(rows)
    subject = st.selectbox("Study subject", [None, *sorted(grouped)],
                           format_func=lambda name: name or "All subjects",
                           key=f"study_subject_{user_id}")
    st.session_state.active_subject = subject
    visible = rows if not subject else [n for n in rows if n["subject"].casefold() == subject.casefold()]
    options = {n["id"]: n for n in visible}
    if options:
        selected = st.session_state.get("active_note_id")
        ids = list(options)
        active = st.selectbox("Active study note", ids, index=ids.index(selected) if selected in options else 0,
                              format_func=lambda i: options[i]["title"] + " - " + options[i]["subject"],
                              key=f"study_selection_{user_id}")
        st.session_state.active_note_id = active
        if len(options[active]["content"].split()) < 40:
            st.info("This note may be too short for 8 flashcards or 10 questions.")
    else:
        st.session_state.pop("active_note_id", None)
    search, export = st.columns([3, 1])
    query = search.text_input("Search notes", placeholder="Search by title, topic, subject or content",
                              label_visibility="collapsed", icon=":material/search:").strip().casefold()
    export.download_button("Export JSON", json.dumps(grouped, ensure_ascii=False, indent=2),
                           "knowledge_base.json", "application/json", width="stretch",
                           disabled=not rows, icon=":material/download:")
    matches = [n for n in visible if any(query in n[k].casefold() for k in ("title", "topic", "subject", "content"))]
    st.caption(f"{len(matches)} notes")
    if not matches:
        st.info("No matches. Try another search." if rows else "Add a note to start your library.")
    for note in matches:
        uid = note["id"]
        with st.container(border=True):
            detail, open_col, trash = st.columns([5, 1.3, .8], vertical_alignment="center")
            detail.text(note["title"])
            if note["topic"] != note["title"]:
                detail.caption(note["topic"])
            if note.get("warning"):
                detail.warning(note["warning"])
            fmt = Path(note["filename"]).suffix[1:].upper()
            detail.caption(f'{note["subject"]}  ·  {note["date"]}  ·  {fmt}')
            if open_col.button("View", key="view"+uid, width="stretch"):
                view(note, user_id)
            if trash.button(":material/delete:", key="del"+uid, help="Delete note"):
                confirm(note, user_id)

    with st.expander("Quiz index"):
        rebuild = st.button("Rebuild and verify index")
        status = (vector_store.rebuild_index(user_id) if rebuild else
                  vector_store.query_verified_vectors(user_id=user_id, query_text="", top_k=0))
        if status["signature_valid"]:
            st.caption("Index verified against the current notes.")
        else:
            st.warning(status["message"])
