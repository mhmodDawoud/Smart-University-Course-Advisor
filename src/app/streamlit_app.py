"""Multipage Streamlit entry point for the Smart University Course Advisor."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src.app.recommender import load_model_bundle, load_tables


st.set_page_config(
    page_title="Smart University Advisor",
    page_icon=":material/school:",
    layout="wide",
    initial_sidebar_state="expanded",
)

with st.sidebar:
    st.markdown("## :material/school: UniAdvisor")
    st.caption("Student success, planned smarter")

try:
    st.session_state["advisor_tables"] = load_tables()
    st.session_state["advisor_bundle"] = load_model_bundle()
except Exception as exc:
    st.error("The advisor could not load its data or trained model.")
    st.exception(exc)
    st.stop()

pages = {
    "Workspace": [
        st.Page(str(APP_DIR / "pages" / "dashboard.py"), title="Overview", icon=":material/dashboard:", default=True),
        st.Page(str(APP_DIR / "pages" / "recommendations.py"), title="Course Planner", icon=":material/calendar_month:"),
        st.Page(str(APP_DIR / "pages" / "new_student.py"), title="New Student", icon=":material/person_add:"),
    ],
    "Insights": [
        st.Page(str(APP_DIR / "pages" / "statistics.py"), title="Statistics & Trends", icon=":material/monitoring:"),
    ],
}
navigation = st.navigation(pages, position="sidebar", expanded=True)
with st.sidebar:
    st.divider()
    st.caption(f"Model: {st.session_state['advisor_bundle']['model_kind']}")
    st.caption("Local, private workspace")
navigation.run()
