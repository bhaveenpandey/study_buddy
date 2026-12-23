"""Streamlit login form; passwords are never placed in session state."""

import streamlit as st

from modules.member1.auth import AuthenticationDatabaseError, authenticate


def show_login():
    st.markdown("<div class='hero'><h1>StudyBuddy</h1><p>Welcome back to your revision space.</p></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.header("Log in")
        with st.form("student_login", clear_on_submit=True):
            email = st.text_input("Email", placeholder="you@example.com")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in", type="primary", use_container_width=True)
        if submitted:
            if not email.strip() or not password:
                st.warning("Enter your email and password.")
                return
            try:
                student = authenticate(email, password)
            except AuthenticationDatabaseError as error:
                st.error(str(error))
                return
            if student is None:
                st.error("Incorrect email or password.")
                return
            st.session_state.student = student
            st.session_state.page = "Dashboard"
            st.rerun()
        st.caption("Your login session is temporary and may reset after a full browser refresh.")
