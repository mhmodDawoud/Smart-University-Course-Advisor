"""Eligibility search for courses and sections in a target semester."""

from __future__ import annotations

import pandas as pd


def passed_course_ids(past_grades: pd.DataFrame) -> set[str]:
    """Return courses with at least one passing grade in the supplied history."""
    if past_grades.empty:
        return set()
    return set(
        past_grades.groupby("course_id").grade_points.max()
        .loc[lambda values: values.ge(1)].index
    )


def eligible_course_ids(
    term_sections: pd.DataFrame,
    past_grades: pd.DataFrame,
    prerequisites: pd.DataFrame,
) -> list[str]:
    """Find offered courses not passed where all prerequisites have been passed."""
    passed = passed_course_ids(past_grades)
    prereq_map = (
        prerequisites.groupby("course_id").prerequisite_course_id.apply(set).to_dict()
    )
    return [
        course
        for course in set(term_sections.course_id) - passed
        if prereq_map.get(course, set()).issubset(passed)
    ]


def filter_eligible_sections(
    sections: pd.DataFrame,
    past_grades: pd.DataFrame,
    prerequisites: pd.DataFrame,
    target_semester: str,
) -> pd.DataFrame:
    """Return only sections in the target term whose courses are eligible."""
    term_sections = sections.loc[sections.semester.eq(target_semester)].copy()
    eligible = eligible_course_ids(term_sections, past_grades, prerequisites)
    return term_sections.loc[term_sections.course_id.isin(eligible)].copy()
