from __future__ import annotations

import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

from src.app.ui_common import _style_axes, page_context, render_hero

tables, bundle = page_context()
render_hero("Plan your next semester with confidence", "A clearer view of performance, course options, and instructor feedback.", "STUDENT SUCCESS, PLANNED SMARTER")

grades = tables["grades"].copy()
grades["grade_points"] = pd.to_numeric(grades.grade_points, errors="coerce")
grades = grades.dropna(subset=["grade_points"])
students = tables["students"]
courses = tables["courses"]

with st.container(horizontal=True):
    st.metric("Students", f"{students.student_id.nunique():,}", border=True)
    st.metric("Course attempts", f"{len(grades):,}", border=True)
    st.metric("Courses", f"{courses.course_id.nunique():,}", border=True)
    st.metric("Average grade points", f"{grades.grade_points.mean():.2f} / 4", border=True)

st.subheader("Academic performance")
left, right = st.columns(2)
term_trend = (grades.groupby("semester", as_index=False).grade_points.mean()
              .rename(columns={"semester": "Semester", "grade_points": "Average grade"}))
term_trend["_sort"] = term_trend.Semester.map(lambda x: (int(str(x).split("-")[1]), 0 if str(x).startswith("Spring") else 1))
term_trend = term_trend.sort_values("_sort")
with left:
    with st.container(border=True):
        st.markdown("**Average grade by semester**")
        fig, ax = plt.subplots(figsize=(7, 3.1), facecolor="#0e1117")
        _style_axes(ax)
        ax.plot(term_trend.Semester, term_trend["Average grade"], color="#22c7bd", marker="o", linewidth=2.5)
        ax.set_ylim(0, 4)
        ax.set_ylabel("Average grade", color="#cbd5e1")
        ax.grid(axis="y", color="#526174", alpha=.32)
        ax.tick_params(axis="x", rotation=35)
        st.pyplot(fig)
        plt.close(fig)
with right:
    with st.container(border=True):
        st.markdown("**Grade distribution**")
        distribution = pd.cut(grades.grade_points, bins=[-0.01, 1, 2, 3, 4.01], labels=["0–1", "1–2", "2–3", "3–4"]).value_counts(sort=False)
        fig, ax = plt.subplots(figsize=(7, 3.1), facecolor="#0e1117")
        _style_axes(ax)
        ax.bar(distribution.index.astype(str), distribution.values, color=["#6574e8", "#4d8bd6", "#27a9a0", "#70c99b"])
        ax.set_ylabel("Course attempts", color="#cbd5e1")
        ax.grid(axis="y", color="#526174", alpha=.32)
        st.pyplot(fig)
        plt.close(fig)

st.subheader("Start with an action")
action_cols = st.columns(2)
with action_cols[0]:
    with st.container(border=True):
        st.markdown(":material/calendar_month: **Course planner**")
        st.write("See eligible sections, predicted grades, and a conflict-free schedule.")
        st.caption("Open **Course Planner** from the sidebar.")
with action_cols[1]:
    with st.container(border=True):
        st.markdown(":material/person_add: **New student**")
        st.write("Enter a student profile and previous grades to get a personalized estimate.")
        st.caption("Open **New Student** from the sidebar.")
