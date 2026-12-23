import sqlite3
from collections import Counter

import streamlit as st

from core.llm_client import StudyError
from core.schemas import Note
from .generator import check_source, get_or_generate_study_pack, source_hash
from .retriever import KnowledgeBaseError, load_notes


STYLE = """
<style>
.st-key-source_panel, .st-key-summary_panel, .st-key-concept_panel, .st-key-deck_panel {
    background: white;
    box-shadow: 0 5px 18px #24366709;
    border-radius: 1rem;
    padding: clamp(1rem, 3vw, 1.6rem);
    border: 1px solid #dfe4f0;
    overflow-wrap: anywhere;
}
.st-key-study_intro {
    padding: clamp(1rem, 4vw, 1.8rem);
    border-radius: 1rem;
    background: #e9edff;
    border-left: 5px solid #5146dc;
}
.st-key-study_face {
    background: #f5f6ff;
    border-radius: .85rem;
    padding: 1.3rem;
    min-height: 9rem;
}
.st-key-study_face p { font-size: 1.15rem; line-height: 1.6; }
.st-key-summary_panel p { line-height: 1.75; }
</style>
"""


def select_note(library):
    active = next((n for n in library if n.note_id == st.session_state.get("active_note_id")), library[0])
    subjects = sorted({n.subject for n in library})
    left, right = st.columns([2, 3])
    subject = left.selectbox("Subject", subjects, index=subjects.index(active.subject))
    choices = [n for n in library if n.subject == subject]
    counts = Counter(n.title for n in choices)

    def label_for(index):
        item = choices[index]
        if counts[item.title] == 1:
            return item.title
        return f"{item.title} | {item.date or 'Undated'} | {item.note_id} | #{index + 1}"

    initial = choices.index(active) if active in choices else 0
    selected = right.selectbox("Note title", range(len(choices)), format_func=label_for,
                               index=initial, key=f"study:title:{subject}")
    note = choices[selected]
    # Both selectors keep the current subject and title visible.
    details = [note.date, note.source, f"{len(note.content.split()):,} words"]
    st.text("   /   ".join(filter(None, details)))
    if note.warning:
        st.warning("Note quality warning")
        st.text(note.warning)
    return note


def generate_action(note, key, on_study):
    state = st.session_state
    pack = state.get(key)
    if pack:
        st.caption("Regenerate requests a fresh pack and bypasses the cache.")
    else:
        st.caption("Includes summary, key concepts and 8+ flashcards.")
    label = "Regenerate Study Pack" if pack else "Generate Study Pack"
    icon = ":material/refresh:" if pack else ":material/auto_awesome:"
    action = st.empty()
    # Rotate the widget key after each request so queued clicks target a retired button.
    revision = key + ":request"
    if action.button(label, type="primary", icon=icon, key=f"{revision}:{state.get(revision, 0)}", width="stretch"):
        state[revision] = state.get(revision, 0) + 1
        action.button("Preparing study pack...", disabled=True, key=key + ":busy", width="stretch")
        try:
            with st.spinner("Preparing study pack..."):
                state[key] = get_or_generate_study_pack(note, force_refresh=pack is not None)
        except StudyError as exc:
            state[key + ":error"] = str(exc)
        except (TimeoutError, ConnectionError):
            state[key + ":error"] = "Study pack unavailable. Check your settings and retry."
        else:
            state.pop(key + ":error", None)
            if on_study:
                try:
                    on_study(note)
                except (sqlite3.Error, OSError):
                    state[key].warnings.append("Could not record study activity on the dashboard.")
        st.rerun()

    if error := state.get(key + ":error"):
        st.error(error + (" Showing the previous pack." if pack else ""))
    return pack


@st.fragment
def practice(cards, key):
    with st.container(key="deck_panel"):
        st.subheader(":material/style: Flashcards")
        if not cards or len(cards) < 8:
            st.warning("This set needs at least eight cards. Regenerate to try again.")
            return
        state = st.session_state
        position, reveal = key + ":position", key + ":reveal"
        index = state.get(position, 0)
        card = cards[index]
        shown = state.get(reveal, False)

        def move(step):
            state[position] = index + step
            state[reveal] = False

        def flip():
            state[reveal] = not shown

        st.progress((index + 1) / len(cards), text=f"Card {index + 1} of {len(cards)}")
        with st.container(key="study_face"):
            st.badge("Answer" if shown else "Question", color="blue" if shown else "violet")
            st.text(card.topic)
            st.text(card.back if shown else card.front)
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.button("Previous", disabled=index == 0, on_click=move, args=(-1,),
                      icon=":material/arrow_back:")
            st.button("Show question" if shown else "Reveal answer", type="primary", on_click=flip)
            st.button("Next", disabled=index == len(cards) - 1, on_click=move, args=(1,),
                      icon=":material/arrow_forward:", icon_position="right")


def render(notes: list[Note] | None = None, *, on_study=None):
    st.html(STYLE)
    with st.container(key="study_intro"):
        st.badge("StudyBuddy", icon=":material/school:", color="violet")
        st.title("Study View")
        st.write("Review your notes and test your recall with flashcards.")
    try:
        library = load_notes() if notes is None else notes
    except KnowledgeBaseError as exc:
        st.error(str(exc))
        return
    if not library:
        st.info("No study notes are available for this profile yet.")
        return
    with st.container(key="source_panel"):
        st.subheader(":material/menu_book: Choose your note")
        note = select_note(library)
        try:
            check_source(note)
        except StudyError as exc:
            st.warning(str(exc))
            return
        key = "study:" + source_hash(note)
        pack = generate_action(note, key, on_study)
    if not pack:
        return
    origin = "Loaded from cache" if pack.cache_hit else "Generated"
    if pack.provider and pack.model:
        st.text(f"{pack.provider.capitalize()} / {pack.model}")
    st.caption(f"{origin}  /  {pack.generated_at:%d %b %Y, %H:%M %Z}  /  Check AI answers against the source.")
    for warning in pack.warnings:
        st.warning(warning)
    with st.container(key="summary_panel"):
        st.subheader(":material/subject: Summary")
        st.text(pack.summary)
    with st.container(key="concept_panel"):
        st.subheader(":material/hub: Key concepts")
        for number, concept in enumerate(pack.key_concepts, 1):
            st.text(f"{number:02}    {concept}")
    practice(pack.flashcards, f"{key}:{pack.generated_at}")
