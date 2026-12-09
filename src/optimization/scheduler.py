"""Preference-aware greedy course scheduling and timetable constraints."""

from __future__ import annotations

import pandas as pd


def clean_bool(value) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return bool(value)


def day_set(value) -> set[str]:
    if pd.isna(value):
        return set()
    return {
        part.strip()
        for part in str(value).split(";")
        if part.strip() and part.strip().lower() != "nan"
    }


def has_conflict(a, b) -> bool:
    """A conflict needs at least one shared day and overlapping clock intervals."""
    if not (day_set(a.days) & day_set(b.days)):
        return False
    return (
        pd.to_datetime(a.start_time) < pd.to_datetime(b.end_time)
        and pd.to_datetime(b.start_time) < pd.to_datetime(a.end_time)
    )


def build_greedy_schedule(
    candidates: pd.DataFrame,
    preferences,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Score sections, apply time preferences, and greedily honor max credits."""
    scored = candidates.copy()
    if scored.empty:
        return scored, pd.DataFrame(), 0

    preferred_days = day_set(preferences.preferred_days)
    scored["pref_bonus"] = scored.days.map(
        lambda days: 0.25 if preferred_days & day_set(days) else 0.0
    )
    scored["rank_score"] = (
        0.75 * scored.predicted_grade_points
        + 0.25 * (scored.instructor_rating - 1)
        + scored.pref_bonus
    )
    ranked = scored
    if clean_bool(preferences.avoid_early_morning):
        ranked = ranked.loc[ranked.start_time.astype(str).ge("10:00")]
    if clean_bool(preferences.avoid_late_evening):
        ranked = ranked.loc[ranked.end_time.astype(str).le("16:00")]
    ranked = ranked.sort_values("rank_score", ascending=False)

    chosen = []
    course_ids = set()
    credits = 0
    max_credits = int(preferences.max_credit_hours)
    for row in ranked.itertuples(index=False):
        if row.course_id in course_ids or credits + int(row.credit_hours) > max_credits:
            continue
        if any(has_conflict(row, old) for old in chosen):
            continue
        chosen.append(row)
        course_ids.add(row.course_id)
        credits += int(row.credit_hours)
    schedule = pd.DataFrame([row._asdict() for row in chosen])
    return scored, schedule, credits
