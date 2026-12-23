"""Demo-only login screen."""

import streamlit as st


def show_login():
    st.markdown("<div class='hero'><h1>StudyBuddy 📚</h1><p>Your space to revise, practice, and grow.</p></div>", unsafe_allow_html=True)
    left, middle, right = st.columns([1, 2, 1])
    with middle:
        st.header("Welcome back")
        st.write("Open the demo dashboard to explore your future study space.")
        st.caption("UI demo only — no account is checked and no password is saved.")
        with st.form("login_form", clear_on_submit=True):
            st.text_input("Email", placeholder="you@example.com")
            st.text_input("Password", type="password", placeholder="Enter any password")
            submitted = st.form_submit_button("Log in · Open demo", use_container_width=True, type="primary")
        if submitted:
            # Form values are deliberately ignored: this is navigation, not authentication.
            st.session_state.demo_open = True
            st.session_state.page = "Dashboard"
            st.rerun()
        st.caption("A full browser refresh may reset this temporary demo session.")
