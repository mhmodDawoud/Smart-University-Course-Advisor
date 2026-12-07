from __future__ import annotations

import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

from src.app.ui_common import _style_axes, page_context, render_hero

tables, _bundle = page_context()
render_hero("Statistics & trends", "Explore academic performance, course outcomes, and instructor feedback.", "ACADEMIC INSIGHTS")

grades = tables["grades"].copy()
grades["grade_points"] = pd.to_numeric(grades.grade_points, errors="coerce")
grades = grades.dropna(subset=["grade_points"])
terms = sorted(grades.semester.dropna().astype(str).unique(), key=lambda term: (int(term.split("-")[1]), 0 if term.startswith("Spring") else 1))
departments = sorted(tables["courses"].department.dropna().astype(str).unique())
filter_left, filter_right = st.columns(2)
selected_terms = filter_left.multiselect("Semesters", terms, default=terms[-min(4, len(terms)):])
selected_departments = filter_right.multiselect("Departments", departments)
filtered = grades.loc[grades.semester.isin(selected_terms)] if selected_terms else grades.iloc[0:0]
course_data = filtered.merge(tables["courses"][["course_id", "name", "department"]], on="course_id", how="left")
if selected_departments:
    course_data = course_data.loc[course_data.department.isin(selected_departments)]
    filtered = filtered.loc[filtered.course_id.isin(course_data.course_id)]

metrics = st.columns(3)
metrics[0].metric("Course attempts", f"{len(filtered):,}", border=True)
metrics[1].metric("Average grade", f"{filtered.grade_points.mean():.2f} / 4" if not filtered.empty else "—", border=True)
metrics[2].metric("Pass rate", f"{filtered.grade_points.ge(1).mean():.1%}" if not filtered.empty else "—", border=True)

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.markdown("**Grade points distribution**")
        if filtered.empty:
            st.info("Choose semesters to display grade data.")
        else:
            counts = pd.cut(filtered.grade_points, [-0.01, 1, 2, 3, 4.01], labels=["0–1", "1–2", "2–3", "3–4"]).value_counts(sort=False)
            fig, ax = plt.subplots(figsize=(7, 3.4), facecolor="#0e1117")
            _style_axes(ax)
            ax.bar(counts.index.astype(str), counts.values, color=["#6574e8", "#4d8bd6", "#27a9a0", "#70c99b"])
            ax.set_ylabel("Course attempts", color="#cbd5e1")
            ax.grid(axis="y", color="#526174", alpha=.32)
            st.pyplot(fig)
            plt.close(fig)
with right:
    with st.container(border=True):
        st.markdown("**Average grade by semester**")
        if filtered.empty:
            st.info("No grades match the current filters.")
        else:
            trend = filtered.groupby("semester", as_index=False).grade_points.mean().rename(columns={"semester": "Semester", "grade_points": "Average grade"})
            trend["_sort"] = trend.Semester.map(lambda term: (int(term.split("-")[1]), 0 if term.startswith("Spring") else 1))
            trend = trend.sort_values("_sort").set_index("Semester")
            fig, ax = plt.subplots(figsize=(7, 3.4), facecolor="#0e1117")
            _style_axes(ax)
            ax.plot(trend.index, trend["Average grade"], color="#22c7bd", marker="o", linewidth=2.5)
            ax.set_ylim(0, 4)
            ax.set_ylabel("Average grade", color="#cbd5e1")
            ax.grid(axis="y", color="#526174", alpha=.32)
            ax.tick_params(axis="x", rotation=35)
            st.pyplot(fig)
            plt.close(fig)

st.subheader("Course performance")
if course_data.empty:
    st.info("No courses match the current filters.")
else:
    course_stats = course_data.groupby(["course_id", "name"], as_index=False).grade_points.agg(average_grade="mean", attempts="count").sort_values("average_grade", ascending=False).head(15)
    course_stats = course_stats.sort_values("average_grade")
    fig, ax = plt.subplots(figsize=(9, 5), facecolor="#0e1117")
    _style_axes(ax)
    ax.barh(course_stats.name, course_stats.average_grade, color="#168f7a")
    ax.set_xlim(0, 4)
    ax.set_xlabel("Average grade points", color="#cbd5e1")
    ax.grid(axis="x", color="#526174", alpha=.32)
    st.pyplot(fig)
    plt.close(fig)
    with st.expander("View course statistics"):
        st.dataframe(course_stats.rename(columns={"course_id": "Course ID", "name": "Course", "average_grade": "Average grade", "attempts": "Attempts"}).round(2), width="stretch", hide_index=True)

st.subheader("Instructor feedback")
feedback = tables["feedback_instructor"].copy()
feedback["instructor_rating"] = pd.to_numeric(feedback.instructor_rating, errors="coerce")
feedback = feedback.dropna(subset=["instructor_rating"])
if selected_terms:
    feedback = feedback.loc[feedback.semester.isin(selected_terms)]
if feedback.empty:
    st.info("No instructor feedback matches the selected semesters.")
else:
    ratings = feedback.groupby("instructor_id", as_index=False).instructor_rating.agg(average_rating="mean", responses="count").sort_values("average_rating", ascending=False)
    fig, ax = plt.subplots(figsize=(9, 4), facecolor="#0e1117")
    _style_axes(ax)
    ax.barh(ratings.instructor_id, ratings.average_rating, color="#e0a04b")
    ax.set_xlim(1, 5)
    ax.set_xlabel("Average feedback rating", color="#cbd5e1")
    ax.grid(axis="x", color="#526174", alpha=.32)
    st.pyplot(fig)
    plt.close(fig)
    st.dataframe(ratings.rename(columns={"instructor_id": "Instructor", "average_rating": "Average rating", "responses": "Responses"}).round(2), width="stretch", hide_index=True)
