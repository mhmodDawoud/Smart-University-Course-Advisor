"""Credit-weighted term and cumulative GPA calculations."""

from __future__ import annotations

import numpy as np
import pandas as pd


def weighted_term_gpa(schedule: pd.DataFrame) -> float:
    """Calculate predicted term GPA weighted by course credits."""
    if schedule.empty:
        return np.nan
    return float(np.average(
        schedule["predicted_grade_points"],
        weights=schedule["credit_hours"],
    ))


def calculate_cumulative_gpa(
    history: pd.DataFrame,
    courses: pd.DataFrame,
    schedule: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, float, float]:
    """Use each course's latest attempt, replacing scheduled retakes by predictions."""
    credit_map = courses.set_index("course_id").credit_hours.to_dict()
    gpa_rows = history.copy()
    gpa_rows["credit_hours"] = gpa_rows.course_id.map(credit_map)
    gpa_rows = gpa_rows.dropna(subset=["grade_points", "credit_hours"])
    latest = (
        gpa_rows.sort_values(["semester_key", "attempt"])
        .drop_duplicates("course_id", keep="last")
    )
    if latest.empty:
        return latest, np.nan, np.nan

    current_gpa = float(np.average(latest.grade_points, weights=latest.credit_hours))
    projected_points = latest.set_index("course_id").grade_points.to_dict()
    if schedule is not None and not schedule.empty:
        for row in schedule.itertuples(index=False):
            projected_points[row.course_id] = row.predicted_grade_points
    course_ids = list(projected_points)
    weights = [credit_map[course_id] for course_id in course_ids]
    projected_gpa = float(np.average(
        [projected_points[course_id] for course_id in course_ids],
        weights=weights,
    ))
    return latest, current_gpa, projected_gpa
