"""Streamlit login form; passwords are never placed in session state."""

import os

import streamlit as st

from modules.member1.auth import AuthenticationDatabaseError, authenticate, register


def show_login():
    st.markdown("<div class='hero'><h1>StudyBuddy</h1><p>Welcome back to your revision space.</p></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([1, 2, 1])
    with center:
        local = not os.getenv("DATABASE_URL")
        if local:
            st.caption("Local accounts on this device. Study packs stay in this session.")
        action = st.radio("Account", ["Log in", "Sign up"], horizontal=True)
        signup = action == "Sign up"
        with st.form("student_login", clear_on_submit=True):
            if signup:
                name = st.text_input("Name")
            email = st.text_input("Email", placeholder="you@example.com")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button(action, type="primary", width="stretch")
        if submitted:
            if not email.strip() or not password:
                st.warning("Enter your email and password.")
                return
            try:
                if signup:
                    student = register(name, email, password, local=local)
                else:
                    student = authenticate(email, password, local=local)
            except ValueError as error:
                st.warning(str(error))
                return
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
