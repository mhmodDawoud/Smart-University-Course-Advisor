"""Point-in-time feature construction for grade prediction."""

from __future__ import annotations

import numpy as np
import pandas as pd


HISTORY_FEATURES = (
    "student_prior_mean",
    "student_prior_count",
    "student_prior_pass_rate",
    "course_prior_mean",
    "course_prior_count",
    "instructor_prior_mean",
    "instructor_prior_count",
    "student_course_prior_count",
)
NUMERIC_FEATURES = (
    "admission_year",
    "high_school_score",
    "study_hours_per_week",
    "credit_hours",
    "level",
    "years_experience",
    "attempt",
    *HISTORY_FEATURES,
)
CATEGORICAL_FEATURES = (
    "course_id",
    "department",
    "course_type",
    "semester_offered",
    "instructor_id",
)
FEATURES = (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)
TARGET = "grade_points"

STUDENT_COLUMNS = ["student_id", "admission_year", "high_school_score", "study_hours_per_week"]
COURSE_COLUMNS = ["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]
INSTRUCTOR_COLUMNS = ["instructor_id", "years_experience"]


def semester_key(value: str) -> int:
    """Map terms to chronological integer keys; Spring precedes Fall."""
    season, year = str(value).split("-")
    rank = {"spring": 0, "fall": 1}[season.lower()]
    return int(year) * 2 + rank


def build_model_frame(tables: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join grades to registration-time student, course, and instructor attributes."""
    grades = tables["grades"].copy()
    grades["semester_key"] = grades["semester"].map(semester_key)
    model_data = (
        grades
        .merge(tables["students"][STUDENT_COLUMNS], on="student_id", how="left", validate="many_to_one")
        .merge(tables["courses"][COURSE_COLUMNS], on="course_id", how="left", validate="many_to_one")
        .merge(tables["instructors"][INSTRUCTOR_COLUMNS], on="instructor_id", how="left", validate="many_to_one")
    )
    return model_data, grades


def add_point_in_time_features(model_data: pd.DataFrame) -> pd.DataFrame:
    """Add history statistics using only rows from strictly earlier academic terms."""
    result = model_data.copy()
    result[list(HISTORY_FEATURES)] = np.nan
    for term in sorted(result["semester_key"].unique()):
        current_idx = result.index[result.semester_key.eq(term)]
        prior = result.loc[result.semester_key.lt(term)]
        count_columns = [
            "student_prior_count",
            "course_prior_count",
            "instructor_prior_count",
            "student_course_prior_count",
        ]
        if prior.empty:
            result.loc[current_idx, count_columns] = 0
            continue

        for key, mean_column, count_column in [
            ("student_id", "student_prior_mean", "student_prior_count"),
            ("course_id", "course_prior_mean", "course_prior_count"),
            ("instructor_id", "instructor_prior_mean", "instructor_prior_count"),
        ]:
            stats = prior.groupby(key).grade_points.agg(["mean", "count"])
            result.loc[current_idx, mean_column] = result.loc[current_idx, key].map(stats["mean"])
            result.loc[current_idx, count_column] = result.loc[current_idx, key].map(stats["count"]).fillna(0)

        pass_rate = (
            prior.assign(passed=prior.grade_points.ge(1).astype(float))
            .groupby("student_id").passed.mean()
        )
        result.loc[current_idx, "student_prior_pass_rate"] = result.loc[current_idx, "student_id"].map(pass_rate)

        attempt_counts = prior.groupby(["student_id", "course_id"]).size()
        result.loc[current_idx, "student_course_prior_count"] = [
            attempt_counts.get((student_id, course_id), 0)
            for student_id, course_id in zip(
                result.loc[current_idx, "student_id"],
                result.loc[current_idx, "course_id"],
            )
        ]
        result.loc[current_idx, "student_course_prior_count"] = (
            result.loc[current_idx, "student_course_prior_count"].fillna(0)
        )
    return result


def build_history_frame(
    tables: dict[str, pd.DataFrame],
    target_semester: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return joined grade history and all grade rows, strictly before target term."""
    model_data, all_grades = build_model_frame(tables)
    target_key = semester_key(target_semester)
    history = model_data.loc[model_data.semester_key.lt(target_key)].copy()
    return history, all_grades


def build_candidate_features(
    student,
    candidates: pd.DataFrame,
    history: pd.DataFrame,
    student_history: pd.DataFrame,
) -> pd.DataFrame:
    """Create the same model features for candidate sections as training uses."""
    attempts = student_history.groupby("course_id").size().to_dict()
    student_mean = student_history.grade_points.mean()
    student_pass_rate = (
        student_history.grade_points.ge(1).mean()
        if not student_history.empty
        else np.nan
    )
    student_count = len(student_history)
    course_stats = history.groupby("course_id").grade_points.agg(["mean", "count"])
    instructor_stats = history.groupby("instructor_id").grade_points.agg(["mean", "count"])

    result = candidates.copy()
    result["admission_year"] = student.admission_year
    result["high_school_score"] = student.high_school_score
    result["study_hours_per_week"] = student.study_hours_per_week
    result["attempt"] = result.course_id.map(attempts).fillna(0).astype(int) + 1
    result["student_prior_mean"] = student_mean
    result["student_prior_count"] = student_count
    result["student_prior_pass_rate"] = student_pass_rate
    result["course_prior_mean"] = result.course_id.map(course_stats["mean"])
    result["course_prior_count"] = result.course_id.map(course_stats["count"]).fillna(0)
    result["instructor_prior_mean"] = result.instructor_id.map(instructor_stats["mean"])
    result["instructor_prior_count"] = result.instructor_id.map(instructor_stats["count"]).fillna(0)
    result["student_course_prior_count"] = result.course_id.map(attempts).fillna(0)
    return result
