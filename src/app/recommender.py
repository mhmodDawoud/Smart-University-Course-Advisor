"""Data loading and recommendation logic for the local Streamlit app."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st


PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data" / "raw"
MODEL_PATH = PROJECT_DIR / "models" / "course_advisor_model.joblib"


def semester_key(value: str) -> int:
    season, year = str(value).split("-")
    rank = {"spring": 0, "fall": 1}[season.lower()]
    return int(year) * 2 + rank


@st.cache_data(show_spinner=False)
def load_tables() -> dict[str, pd.DataFrame]:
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
        "students": ["student_id"], "courses": ["course_id"], "instructors": ["instructor_id"],
        "grades": ["enrollment_id", "student_id", "course_id", "semester", "grade_points"],
        "sections": ["section_id", "course_id", "semester", "instructor_id"],
        "preferences": ["student_id"], "prerequisites": ["course_id", "prerequisite_course_id"],
        "feedback_instructor": ["feedback_id", "enrollment_id", "student_id", "course_id", "instructor_id", "semester", "instructor_rating"],
    }
    tables = {}
    for name, usecols in columns.items():
        path = DATA_DIR / f"{name}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Required data file was not found: {path}")
        tables[name] = pd.read_csv(path, usecols=usecols)
        for column in tables[name].select_dtypes(include=["object", "string"]).columns:
            tables[name][column] = tables[name][column].str.strip()
            tables[name][column] = tables[name][column].replace("", pd.NA)
        tables[name] = (tables[name].dropna(how="all").drop_duplicates()
                        .dropna(subset=required[name]).reset_index(drop=True))
    return tables


def clean_bool(value) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return bool(value)


def day_set(value) -> set[str]:
    if pd.isna(value):
        return set()
    return {part.strip() for part in str(value).split(";") if part.strip()}


def has_conflict(a, b) -> bool:
    if not (day_set(a.days) & day_set(b.days)):
        return False
    return pd.to_datetime(a.start_time) < pd.to_datetime(b.end_time) and pd.to_datetime(b.start_time) < pd.to_datetime(a.end_time)


def _history_features(tables: dict[str, pd.DataFrame], target_semester: str):
    students, courses, instructors = tables["students"], tables["courses"], tables["instructors"]
    grades = tables["grades"].copy()
    grades["semester_key"] = grades["semester"].map(semester_key)
    history = grades.loc[grades.semester_key.lt(semester_key(target_semester))]
    course_cols = ["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]
    model_data = (history
        .merge(students, on="student_id", how="left", validate="many_to_one")
        .merge(courses[course_cols], on="course_id", how="left", validate="many_to_one")
        .merge(instructors, on="instructor_id", how="left", validate="many_to_one"))
    return model_data, grades


def _candidate_features(student, candidates: pd.DataFrame, history: pd.DataFrame, student_history: pd.DataFrame) -> pd.DataFrame:
    attempts = student_history.groupby("course_id").size().to_dict()
    student_rows = student_history
    student_mean = student_rows.grade_points.mean()
    student_pass_rate = student_rows.grade_points.ge(1).mean() if not student_rows.empty else np.nan
    student_count = len(student_rows)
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
    students, courses, instructors = tables["students"], tables["courses"], tables["instructors"]
    sections, preferences = tables["sections"], tables["preferences"]
    prerequisites, feedback = tables["prerequisites"], tables["feedback_instructor"].copy()
    model_data, all_grades = _history_features(tables, target_semester)
    if student_profile is None:
        student_row = students.loc[students.student_id.eq(student_id)]
        if student_row.empty:
            raise ValueError(f"Student {student_id} was not found in students.csv")
        student = student_row.iloc[0]
    else:
        student = pd.Series({**student_profile, "student_id": student_id})
    if preference_profile is None:
        pref_row = preferences.loc[preferences.student_id.eq(student_id)]
        if pref_row.empty:
            raise ValueError(f"No preference row was found for {student_id}")
        pref = pref_row.iloc[0]
    else:
        pref = pd.Series(preference_profile)

    key = semester_key(target_semester)
    past_grades = all_grades.loc[all_grades.semester_key.lt(key)]
    if past_attempts is None:
        student_past_grades = past_grades.loc[past_grades.student_id.eq(student_id)].copy()
    else:
        student_past_grades = past_attempts.copy()
        needed = {"course_id", "semester", "grade_points"}
        if not needed.issubset(student_past_grades.columns):
            raise ValueError("Past attempts need course_id, semester, and grade_points columns.")
        student_past_grades["semester_key"] = student_past_grades.semester.map(semester_key)
        student_past_grades = student_past_grades.loc[student_past_grades.semester_key.lt(key)].copy()
        if "attempt" not in student_past_grades:
            student_past_grades["attempt"] = 1
        student_past_grades["attempt"] = pd.to_numeric(student_past_grades["attempt"], errors="coerce").fillna(1)
        student_past_grades["student_id"] = student_id
        student_past_grades["grade_points"] = pd.to_numeric(student_past_grades.grade_points, errors="coerce")
        student_past_grades = student_past_grades.loc[
            student_past_grades.course_id.isin(set(courses.course_id))
            & student_past_grades.grade_points.between(0, 4)
        ]
    passed = set(student_past_grades.groupby("course_id").grade_points.max().loc[lambda x: x.ge(1)].index)
    prereq_map = prerequisites.groupby("course_id").prerequisite_course_id.apply(set).to_dict()
    term_sections = sections.loc[sections.semester.eq(target_semester)].copy()
    eligible = [course for course in set(term_sections.course_id) - passed if prereq_map.get(course, set()).issubset(passed)]

    course_cols = ["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]
    candidates = (term_sections.loc[term_sections.course_id.isin(eligible)]
        .merge(courses[course_cols], on="course_id", how="left", validate="many_to_one")
        .merge(instructors, on="instructor_id", how="left", validate="many_to_one"))
    if candidates.empty:
        empty_schedule = pd.DataFrame()
        return candidates, empty_schedule, {"term_gpa": np.nan, "current_cumulative_gpa": np.nan, "projected_cumulative_gpa": np.nan, "selected_credits": 0}

    features = _candidate_features(student, candidates, model_data, student_past_grades)
    feature_cols = bundle["features"]
    model_input = features[feature_cols].copy()
    for column in bundle["cat_features"]:
        model_input[column] = pd.Categorical(model_input[column].astype("object"), categories=bundle["category_vocab"][column])
    predictions = np.clip(bundle["model"].predict(model_input), 0, 4)
    candidates["predicted_grade_points"] = predictions

    feedback["semester_key"] = feedback.semester.map(semester_key)
    past_feedback = feedback.loc[feedback.semester_key.lt(key)]
    personal_ratings = past_feedback.loc[past_feedback.student_id.eq(student_id)].groupby("instructor_id").instructor_rating.mean()
    overall_ratings = past_feedback.groupby("instructor_id").instructor_rating.mean()
    candidates["instructor_rating"] = candidates.instructor_id.map(personal_ratings).fillna(candidates.instructor_id.map(overall_ratings)).fillna(3.0)

    preferred_days = day_set(pref.preferred_days)
    candidates["rank_score"] = (0.75 * candidates.predicted_grade_points
        + 0.25 * (candidates.instructor_rating - 1)
        + candidates.days.map(lambda days: 0.25 if preferred_days & day_set(days) else 0.0))
    ranked = candidates.copy()
    if clean_bool(pref.avoid_early_morning):
        ranked = ranked.loc[ranked.start_time.map(lambda x: int(str(x).split(":")[0]) >= 9)]
    if clean_bool(pref.avoid_late_evening):
        ranked = ranked.loc[ranked.end_time.map(lambda x: int(str(x).split(":")[0]) < 18)]
    ranked = ranked.sort_values("rank_score", ascending=False)
    chosen, course_ids, credits = [], set(), 0
    max_credits = int(pref.max_credit_hours)
    for row in ranked.itertuples(index=False):
        if row.course_id in course_ids or credits + int(row.credit_hours) > max_credits:
            continue
        if any(has_conflict(row, old) for old in chosen):
            continue
        chosen.append(row)
        course_ids.add(row.course_id)
        credits += int(row.credit_hours)
    schedule = pd.DataFrame([row._asdict() for row in chosen])
    term_gpa = float(np.average(schedule.predicted_grade_points, weights=schedule.credit_hours)) if not schedule.empty else np.nan

    credit_map = courses.set_index("course_id").credit_hours.to_dict()
    gpa_rows = student_past_grades.copy()
    gpa_rows["credit_hours"] = gpa_rows.course_id.map(credit_map)
    gpa_rows = gpa_rows.dropna(subset=["grade_points", "credit_hours"])
    latest = gpa_rows.sort_values(["semester_key", "attempt"]).drop_duplicates("course_id", keep="last")
    current_gpa = float(np.average(latest.grade_points, weights=latest.credit_hours)) if not latest.empty else np.nan
    projected_points = latest.set_index("course_id").grade_points.to_dict()
    if not schedule.empty:
        for row in schedule.itertuples(index=False):
            projected_points[row.course_id] = row.predicted_grade_points
    ids = list(projected_points)
    weights = [credit_map[course_id] for course_id in ids]
    projected_gpa = float(np.average([projected_points[course_id] for course_id in ids], weights=weights)) if ids else np.nan
    return candidates, schedule, {"term_gpa": term_gpa, "current_cumulative_gpa": current_gpa, "projected_cumulative_gpa": projected_gpa, "selected_credits": credits, "minimum_credits": int(pref.min_credit_hours), "maximum_credits": max_credits}


def load_model_bundle() -> dict:
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Saved model is missing: {MODEL_PATH}. Run the notebook's model-saving cell first.")
    return joblib.load(MODEL_PATH)
