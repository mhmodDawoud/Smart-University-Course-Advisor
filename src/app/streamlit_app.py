"""Local Streamlit interface for the Smart University Course Advisor."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_DIR = Path(__file__).resolve().parents[2]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src.app.recommender import load_model_bundle, load_tables, recommend


st.set_page_config(page_title="Smart University Course Advisor", page_icon="🎓", layout="wide")
st.title("Smart University Course Advisor")
st.caption("Build a conflict-free course schedule, estimate course grades, and see term and cumulative GPA projections.")

try:
    tables = load_tables()
    bundle = load_model_bundle()
except Exception as exc:
    st.error(str(exc))
    st.info("Save the selected model from the notebook, then rerun this app.")
    st.stop()

students = tables["students"].sort_values("student_id")
student_ids = students.student_id.astype(str).tolist()
terms = sorted(tables["sections"].semester.dropna().astype(str).unique(), key=lambda term: (int(term.split("-")[1]), 0 if term.startswith("Spring") else 1))
if not terms:
    st.error("No semesters with available course sections were found.")
    st.stop()

mode = st.radio("Student data", ["Choose existing student", "Enter a new student"], horizontal=True)
manual_profile = None
manual_attempts = None
manual_preferences = None
left, right = st.columns(2)
target_semester = right.selectbox("Target semester", terms, index=len(terms) - 1)
if mode == "Choose existing student":
    student_id = left.selectbox("Student", student_ids)
else:
    left.markdown("**New student profile**")
    admission_year = left.number_input("Admission year", min_value=2000, max_value=2100, value=2026, step=1)
    high_school_score = left.number_input("High school score", min_value=0.0, max_value=100.0, value=80.0, step=0.1)
    study_hours = left.number_input("Study hours per week", min_value=0.0, max_value=80.0, value=10.0, step=0.5)
    st.subheader("Previous course grades")
    st.caption("Add past attempts only. Select a course, semester, and grade points from 0 to 4. Attempts after the target semester are ignored.")
    blank_attempts = pd.DataFrame({
        "course_id": pd.Series([None] * 4, dtype="object"),
        "semester": pd.Series([None] * 4, dtype="object"),
        "attempt": pd.Series([1] * 4, dtype="int64"),
        "grade_points": pd.Series([None] * 4, dtype="float64"),
    })
    manual_attempts = st.data_editor(
        blank_attempts, width="stretch", hide_index=True, num_rows="dynamic",
        column_config={
            "course_id": st.column_config.SelectboxColumn("Course", options=sorted(tables["courses"].course_id.astype(str).unique())),
            "semester": st.column_config.SelectboxColumn("Semester", options=terms),
            "attempt": st.column_config.NumberColumn("Attempt number", min_value=1, step=1),
            "grade_points": st.column_config.NumberColumn("Grade points", min_value=0.0, max_value=4.0, step=0.1),
        },
    )
    st.subheader("Schedule preferences")
    available_days = sorted({day.strip() for value in tables["sections"].days.dropna() for day in str(value).split(";") if day.strip()})
    preferred_days = st.multiselect("Preferred days", available_days)
    pref_left, pref_middle, pref_right = st.columns(3)
    min_credits = pref_left.number_input("Minimum credits", min_value=1, max_value=30, value=12, step=1)
    max_credits = pref_middle.number_input("Maximum credits", min_value=1, max_value=30, value=18, step=1)
    avoid_early = pref_right.checkbox("Avoid classes starting before 10:00")
    avoid_late = st.checkbox("Avoid classes ending after 16:00")
    manual_profile = {"admission_year": admission_year, "high_school_score": high_school_score, "study_hours_per_week": study_hours}
    manual_preferences = {
        "preferred_days": ";".join(preferred_days), "min_credit_hours": min_credits,
        "max_credit_hours": max(max_credits, min_credits), "avoid_early_morning": avoid_early,
        "avoid_late_evening": avoid_late,
    }
    student_id = "MANUAL_STUDENT"

if st.button("Generate recommendation", type="primary"):
    try:
        if mode == "Enter a new student":
            manual_attempts = manual_attempts.dropna(subset=["course_id", "semester", "grade_points"])
            candidates, schedule, summary = recommend(
                student_id, target_semester, bundle, tables, student_profile=manual_profile,
                past_attempts=manual_attempts, preference_profile=manual_preferences,
            )
        else:
            candidates, schedule, summary = recommend(student_id, target_semester, bundle, tables)
    except Exception as exc:
        st.exception(exc)
        st.stop()

    st.subheader("GPA outlook")
    metric_cols = st.columns(3)
    term_text = f"{summary['term_gpa']:.2f} / 4.00" if summary["term_gpa"] == summary["term_gpa"] else "Not available"
    current_text = f"{summary['current_cumulative_gpa']:.2f} / 4.00" if summary["current_cumulative_gpa"] == summary["current_cumulative_gpa"] else "Not available"
    projected_text = f"{summary['projected_cumulative_gpa']:.2f} / 4.00" if summary["projected_cumulative_gpa"] == summary["projected_cumulative_gpa"] else "Not available"
    metric_cols[0].metric("Predicted term GPA", term_text)
    metric_cols[1].metric("Current cumulative GPA", current_text)
    metric_cols[2].metric("Projected cumulative GPA", projected_text)
    st.caption(f"Recommended credits: {summary['selected_credits']} (preference range: {summary.get('minimum_credits', 0)}–{summary.get('maximum_credits', 0)}). Model: {bundle['model_kind']}.")

    st.subheader("Recommended schedule")
    if schedule.empty:
        st.warning("No eligible schedule could be assembled for this student and semester.")
    else:
        view_columns = ["course_id", "name", "section_id", "instructor_id", "days", "start_time", "end_time", "credit_hours", "predicted_grade_points", "instructor_rating"]
        st.dataframe(schedule[view_columns].rename(columns={
            "course_id": "Course", "name": "Course name", "section_id": "Section", "instructor_id": "Instructor",
            "days": "Days", "start_time": "Start", "end_time": "End", "credit_hours": "Credits",
            "predicted_grade_points": "Predicted grade points", "instructor_rating": "Instructor feedback rating",
        }).round(2), width="stretch", hide_index=True)

    with st.expander("View all eligible sections and predictions"):
        if candidates.empty:
            st.write("No eligible sections were found.")
        else:
            details = candidates[["course_id", "name", "section_id", "instructor_id", "days", "start_time", "end_time", "credit_hours", "predicted_grade_points", "instructor_rating"]].copy()
            st.dataframe(details.round(2), width="stretch", hide_index=True)

    if summary.get("selected_credits", 0) < summary.get("minimum_credits", 0):
        st.warning("The minimum preferred credit load could not be reached while respecting prerequisites, time conflicts, and the maximum credit limit.")

st.divider()
st.caption("Local demo. Recommendations use historical grades and feedback available before the selected semester.")
