from __future__ import annotations

import streamlit as st

from src.app.recommender import recommend
from src.app.ui_common import page_context, render_hero, show_recommendation

tables, bundle = page_context()
render_hero("Course planner", "Choose a student and term to compare eligible classes and build a balanced timetable.")
students = tables["students"].sort_values("student_id")
terms = sorted(tables["sections"].semester.dropna().astype(str).unique(), key=lambda term: (int(term.split("-")[1]), 0 if term.startswith("Spring") else 1))
left, right = st.columns(2)
student_id = left.selectbox("Student", students.student_id.astype(str).tolist())
target_semester = right.selectbox("Target semester", terms, index=len(terms) - 1)

if st.button("Generate schedule", type="primary", icon=":material/auto_awesome:"):
    try:
        with st.spinner("Checking prerequisites, sections, and schedule conflicts…"):
            candidates, schedule, summary = recommend(student_id, target_semester, bundle, tables)
        show_recommendation(candidates, schedule, summary, bundle["model_kind"])
    except Exception as exc:
        st.error("The recommendation could not be generated.")
        st.exception(exc)
