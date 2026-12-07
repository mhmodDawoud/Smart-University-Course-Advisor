from __future__ import annotations

import pandas as pd
import streamlit as st

from src.app.recommender import recommend
from src.app.ui_common import page_context, render_hero, show_recommendation

tables, bundle = page_context()
render_hero("New student prediction", "Enter a profile and real previous grades. The model predicts outcomes for the selected upcoming term.", "PERSONALIZED COURSE ADVICE")
terms = sorted(tables["sections"].semester.dropna().astype(str).unique(), key=lambda term: (int(term.split("-")[1]), 0 if term.startswith("Spring") else 1))
_, right = st.columns(2)
target_semester = right.selectbox("Target semester", terms, index=len(terms) - 1, key="new_student_term")

with st.container(border=True):
    st.subheader("Student profile")
    profile_cols = st.columns(3)
    admission_year = profile_cols[0].number_input("Admission year", min_value=2000, max_value=2100, value=2026, step=1)
    high_school_score = profile_cols[1].number_input("High school score", min_value=0.0, max_value=100.0, value=80.0, step=0.1)
    study_hours = profile_cols[2].number_input("Study hours per week", min_value=0.0, max_value=80.0, value=10.0, step=0.5)

with st.container(border=True):
    st.subheader("Previous course grades")
    st.caption("Enter observed grades only. Attempts after the target semester are excluded automatically.")
    empty_history = pd.DataFrame({
        "course_id": pd.Series([None] * 3, dtype="object"),
        "semester": pd.Series([None] * 3, dtype="object"),
        "attempt": pd.Series([1] * 3, dtype="int64"),
        "grade_points": pd.Series([None] * 3, dtype="float64"),
    })
    manual_attempts = st.data_editor(
        empty_history, key="manual_course_history", width="stretch", hide_index=True, num_rows="dynamic",
        column_config={
            "course_id": st.column_config.SelectboxColumn("Course", options=sorted(tables["courses"].course_id.astype(str).unique())),
            "semester": st.column_config.SelectboxColumn("Semester", options=terms),
            "attempt": st.column_config.NumberColumn("Attempt", min_value=1, step=1),
            "grade_points": st.column_config.NumberColumn("Grade points", min_value=0.0, max_value=4.0, step=0.1),
        },
    )

with st.container(border=True):
    st.subheader("Schedule preferences")
    all_days = sorted({day.strip() for value in tables["sections"].days.dropna() for day in str(value).split(";") if day.strip()})
    preferred_days = st.multiselect("Preferred days", all_days)
    prefs_cols = st.columns(3)
    min_credits = prefs_cols[0].number_input("Minimum credits", min_value=1, max_value=30, value=12, step=1)
    max_credits = prefs_cols[1].number_input("Maximum credits", min_value=1, max_value=30, value=18, step=1)
    avoid_early = prefs_cols[2].checkbox("Avoid classes before 9 AM")
    avoid_late = st.checkbox("Avoid classes ending at or after 6 PM")

if st.button("Predict and build schedule", type="primary", icon=":material/auto_awesome:"):
    try:
        history = manual_attempts.dropna(subset=["course_id", "semester", "grade_points"]).copy()
        profile = {"admission_year": admission_year, "high_school_score": high_school_score, "study_hours_per_week": study_hours}
        preferences = {
            "preferred_days": ";".join(preferred_days), "min_credit_hours": min_credits,
            "max_credit_hours": max(max_credits, min_credits), "avoid_early_morning": avoid_early,
            "avoid_late_evening": avoid_late,
        }
        with st.spinner("Preparing the student's history and predicting course outcomes…"):
            candidates, schedule, summary = recommend(
                "MANUAL_STUDENT", target_semester, bundle, tables,
                student_profile=profile, past_attempts=history, preference_profile=preferences,
            )
        show_recommendation(candidates, schedule, summary, bundle["model_kind"])
    except Exception as exc:
        st.error("The prediction could not be generated. Check the previous course rows and try again.")
        st.exception(exc)
