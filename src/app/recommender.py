"""Application orchestration for the course-advisor core components."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src.evaluation.gpa import calculate_cumulative_gpa, weighted_term_gpa
from src.learning.features import (
    COURSE_COLUMNS,
    build_candidate_features as _candidate_features,
    build_history_frame as _history_features,
    semester_key,
)
from src.learning.inference import MODEL_PATH, load_model_bundle
from src.learning.inference import predict_grade_points
from src.optimization.scheduler import (
    build_greedy_schedule,
    clean_bool,
    day_set,
    has_conflict,
)
from src.search.eligibility import eligible_course_ids


PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data" / "raw"


@st.cache_data(show_spinner=False)
def load_tables() -> dict[str, pd.DataFrame]:
    """Load and validate the tables needed by the local app."""
    columns = {
        "students": ["student_id", "admission_year", "high_school_score", "study_hours_per_week"],
        "courses": ["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"],
        "instructors": ["instructor_id", "years_experience"],
        "grades": ["enrollment_id", "student_id", "course_id", "semester", "attempt", "grade_points", "instructor_id"],
        "sections": ["section_id", "course_id", "semester", "instructor_id", "days", "start_time", "end_time", "capacity"],
        "preferences": ["student_id", "min_credit_hours", "max_credit_hours", "preferred_days", "avoid_early_morning", "avoid_late_evening"],
        "prerequisites": ["course_id", "prerequisite_course_id"],
        "feedback_instructor": ["feedback_id", "enrollment_id", "student_id", "course_id", "instructor_id", "semester", "instructor_rating"],
    }
    required = {
        "students": ["student_id"],
        "courses": ["course_id"],
        "instructors": ["instructor_id"],
        "grades": ["enrollment_id", "student_id", "course_id", "semester", "grade_points"],
        "sections": ["section_id", "course_id", "semester", "instructor_id"],
        "preferences": ["student_id"],
        "prerequisites": ["course_id", "prerequisite_course_id"],
        "feedback_instructor": ["feedback_id", "enrollment_id", "student_id", "course_id", "instructor_id", "semester", "instructor_rating"],
    }
    tables = {}
    for name, usecols in columns.items():
        path = DATA_DIR / f"{name}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Required data file was not found: {path}")
        table = pd.read_csv(path, usecols=usecols)
        for column in table.select_dtypes(include=["object", "string"]).columns:
            table[column] = table[column].str.strip().replace("", pd.NA)
        tables[name] = (
            table.dropna(how="all")
            .drop_duplicates()
            .dropna(subset=required[name])
            .reset_index(drop=True)
        )
    return tables


def recommend(
    student_id: str,
    target_semester: str,
    bundle: dict,
    tables: dict[str, pd.DataFrame],
    *,
    student_profile: dict | None = None,
    past_attempts: pd.DataFrame | None = None,
    preference_profile: dict | None = None,
):
    """Connect data, search, learning, and optimization for one student."""
    students, courses, instructors = tables["students"], tables["courses"], tables["instructors"]
    sections, preferences = tables["sections"], tables["preferences"]
    prerequisites = tables["prerequisites"]
    history, all_grades = _history_features(tables, target_semester)

    if student_profile is None:
        student_row = students.loc[students.student_id.eq(student_id)]
        if student_row.empty:
            raise ValueError(f"Student {student_id} was not found in students.csv")
        student = student_row.iloc[0]
    else:
        student = pd.Series({**student_profile, "student_id": student_id})

    if preference_profile is None:
        preference_row = preferences.loc[preferences.student_id.eq(student_id)]
        if preference_row.empty:
            raise ValueError(f"No preference row was found for {student_id}")
        preference = preference_row.iloc[0]
    else:
        preference = pd.Series(preference_profile)

    target_key = semester_key(target_semester)
    eligible_history = all_grades.loc[all_grades.semester_key.lt(target_key)]
    if past_attempts is None:
        student_history = eligible_history.loc[
            eligible_history.student_id.eq(student_id)
        ].copy()
    else:
        student_history = past_attempts.copy()
        needed = {"course_id", "semester", "grade_points"}
        if not needed.issubset(student_history.columns):
            raise ValueError("Past attempts need course_id, semester, and grade_points columns.")
        student_history["semester_key"] = student_history.semester.map(semester_key)
        student_history = student_history.loc[
            student_history.semester_key.lt(target_key)
        ].copy()
        if "attempt" not in student_history:
            student_history["attempt"] = 1
        student_history["attempt"] = (
            pd.to_numeric(student_history["attempt"], errors="coerce").fillna(1)
        )
        student_history["student_id"] = student_id
        student_history["grade_points"] = pd.to_numeric(
            student_history.grade_points, errors="coerce"
        )
        student_history = student_history.loc[
            student_history.course_id.isin(set(courses.course_id))
            & student_history.grade_points.between(0, 4)
        ]

    term_sections = sections.loc[sections.semester.eq(target_semester)].copy()
    eligible = eligible_course_ids(term_sections, student_history, prerequisites)
    candidates = (
        term_sections.loc[term_sections.course_id.isin(eligible)]
        .merge(courses[COURSE_COLUMNS], on="course_id", how="left", validate="many_to_one")
        .merge(instructors, on="instructor_id", how="left", validate="many_to_one")
    )
    if candidates.empty:
        return candidates, pd.DataFrame(), {
            "term_gpa": np.nan,
            "current_cumulative_gpa": np.nan,
            "projected_cumulative_gpa": np.nan,
            "selected_credits": 0,
        }

    candidate_features = _candidate_features(
        student, candidates, history, student_history
    )
    candidates["predicted_grade_points"] = predict_grade_points(
        candidate_features, bundle
    )

    feedback = tables["feedback_instructor"].copy()
    feedback["semester_key"] = feedback.semester.map(semester_key)
    past_feedback = feedback.loc[feedback.semester_key.lt(target_key)]
    personal_ratings = (
        past_feedback.loc[past_feedback.student_id.eq(student_id)]
        .groupby("instructor_id").instructor_rating.mean()
    )
    overall_ratings = past_feedback.groupby("instructor_id").instructor_rating.mean()
    candidates["instructor_rating"] = (
        candidates.instructor_id.map(personal_ratings)
        .fillna(candidates.instructor_id.map(overall_ratings))
        .fillna(3.0)
    )

    candidates, schedule, credits = build_greedy_schedule(candidates, preference)
    term_gpa = weighted_term_gpa(schedule)
    _, current_gpa, projected_gpa = calculate_cumulative_gpa(
        student_history, courses, schedule
    )
    return candidates, schedule, {
        "term_gpa": term_gpa,
        "current_cumulative_gpa": current_gpa,
        "projected_cumulative_gpa": projected_gpa,
        "selected_credits": credits,
        "minimum_credits": int(preference.min_credit_hours),
        "maximum_credits": int(preference.max_credit_hours),
    }


__all__ = [
    "DATA_DIR",
    "MODEL_PATH",
    "PROJECT_DIR",
    "_candidate_features",
    "_history_features",
    "build_greedy_schedule",
    "clean_bool",
    "day_set",
    "has_conflict",
    "load_model_bundle",
    "load_tables",
    "recommend",
    "semester_key",
]
