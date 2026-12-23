"""StudyBuddy demo shell. No authentication or database is connected."""

import streamlit as st

from dashboard import show_dashboard
from login import show_login


st.set_page_config(page_title="StudyBuddy", page_icon="📚", layout="wide")

st.markdown(
    """
    <style>
    .stApp { background: #f6f8fc; color: #17243b; }
    .block-container { max-width: 1200px; padding-top: 2rem; }
    h1, h2, h3 { color: #17243b; }
    div[data-testid="stMetric"] {
        background: white; border: 1px solid #e5eaf3; border-radius: 18px;
        padding: 20px; box-shadow: 0 8px 24px rgba(36, 55, 91, .05);
    }
    div[data-testid="stSidebar"] { background: #eaf0ff; }
    .hero { background: linear-gradient(120deg, #344cba, #8073da);
        color: white; border-radius: 22px; padding: 28px 32px; margin-bottom: 24px; }
    .hero h1 { color: white; margin: 0; }
    .hero p { margin: 8px 0 0; color: #f0efff; }
    .empty { background: white; border: 1px solid #e5eaf3; border-radius: 18px;
        padding: 26px; color: #65738d; margin-bottom: 16px; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Session state is only temporary UI navigation; a full browser refresh may reset it.
if "demo_open" not in st.session_state:
    st.session_state.demo_open = False
if "page" not in st.session_state:
    st.session_state.page = "Dashboard"


def logout():
    st.session_state.demo_open = False
    st.session_state.page = "Dashboard"


if not st.session_state.demo_open:
    show_login()
else:
    with st.sidebar:
        st.title("📚 StudyBuddy")
        st.caption("Revision & Quiz Coach · Demo")
        st.divider()
        pages = ["Dashboard", "Notes Library", "Study View", "Quiz", "Results"]
        for page in pages:
            if st.button(page, key=f"nav_{page}", use_container_width=True,
                         type="primary" if st.session_state.page == page else "secondary"):
                st.session_state.page = page
                st.rerun()
        st.divider()
        st.button("Logout", on_click=logout, use_container_width=True)

    if st.session_state.page == "Dashboard":
        show_dashboard(notes=[], quiz_attempts=[])
    else:
        st.title(st.session_state.page)
        st.info("Coming soon — this page is a placeholder for a teammate's module.")
