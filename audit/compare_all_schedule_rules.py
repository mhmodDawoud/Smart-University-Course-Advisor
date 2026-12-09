"""Compare the legacy and documented time preferences for all existing students."""

import importlib.util
import sys
import types
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "audit" / "results"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if importlib.util.find_spec("streamlit") is None:
    stub = types.ModuleType("streamlit")
    stub.cache_data = lambda **kwargs: (lambda function: function)
    sys.modules["streamlit"] = stub

from src.app import recommender as rec  # noqa: E402


def schedule_ids(candidates, pref, *, documented):
    if candidates.empty:
        return []
    ranked = candidates.copy()
    if rec.clean_bool(pref.avoid_early_morning):
        if documented:
            ranked = ranked.loc[ranked.start_time.astype(str).ge("10:00")]
        else:
            ranked = ranked.loc[ranked.start_time.map(lambda value: int(str(value).split(":")[0]) >= 9)]
    if rec.clean_bool(pref.avoid_late_evening):
        if documented:
            ranked = ranked.loc[ranked.end_time.astype(str).le("16:00")]
        else:
            ranked = ranked.loc[ranked.end_time.map(lambda value: int(str(value).split(":")[0]) < 18)]
    ranked = ranked.sort_values("rank_score", ascending=False)
    chosen, courses, credits = [], set(), 0
    for row in ranked.itertuples(index=False):
        if row.course_id in courses or credits + int(row.credit_hours) > int(pref.max_credit_hours):
            continue
        if any(rec.has_conflict(row, old) for old in chosen):
            continue
        chosen.append(row)
        courses.add(row.course_id)
        credits += int(row.credit_hours)
    return [row.section_id for row in chosen]


def main():
    bundle = rec.load_model_bundle()
    tables = rec.load_tables()
    students, courses, instructors = tables["students"], tables["courses"], tables["instructors"]
    grades = tables["grades"].copy()
    target_key = rec.semester_key("Spring-2027")
    grades["semester_key"] = grades.semester.map(rec.semester_key)
    history = grades.loc[grades.semester_key.lt(target_key)]
    sections = tables["sections"].loc[tables["sections"].semester.eq("Spring-2027")].copy()
    prerequisites = tables["prerequisites"].groupby("course_id").prerequisite_course_id.apply(set).to_dict()
    passed_map = history.groupby(["student_id", "course_id"]).grade_points.max().ge(1).groupby(level=0).apply(
        lambda values: set(values.index.get_level_values("course_id")[values.to_numpy()])
    )
    student_stats = history.groupby("student_id").grade_points.agg(["mean", "count"])
    pass_rates = history.assign(passed=history.grade_points.ge(1).astype(float)).groupby("student_id").passed.mean()
    course_stats = history.groupby("course_id").grade_points.agg(["mean", "count"])
    instructor_stats = history.groupby("instructor_id").grade_points.agg(["mean", "count"])
    pair_counts = history.groupby(["student_id", "course_id"]).size()

    feedback = tables["feedback_instructor"].copy()
    feedback["semester_key"] = feedback.semester.map(rec.semester_key)
    feedback = feedback.loc[feedback.semester_key.lt(target_key)]
    personal = feedback.groupby(["student_id", "instructor_id"]).instructor_rating.mean()
    overall = feedback.groupby("instructor_id").instructor_rating.mean()
    course_cols = ["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]
    candidates_by_student = []

    for student in students.itertuples(index=False):
        student_id = student.student_id
        passed = passed_map.get(student_id, set())
        eligible = [course_id for course_id in set(sections.course_id) - passed
                    if prerequisites.get(course_id, set()).issubset(passed)]
        block = (sections.loc[sections.course_id.isin(eligible)]
            .merge(courses[course_cols], on="course_id", how="left", validate="many_to_one")
            .merge(instructors[["instructor_id", "years_experience"]], on="instructor_id", how="left", validate="many_to_one"))
        if block.empty:
            continue
        block["student_id"] = student_id
        block["admission_year"] = student.admission_year
        block["high_school_score"] = student.high_school_score
        block["study_hours_per_week"] = student.study_hours_per_week
        block["attempt"] = [int(pair_counts.get((student_id, course_id), 0)) + 1 for course_id in block.course_id]
        stats = student_stats.loc[student_id] if student_id in student_stats.index else None
        block["student_prior_mean"] = stats["mean"] if stats is not None else np.nan
        block["student_prior_count"] = int(stats["count"]) if stats is not None else 0
        block["student_prior_pass_rate"] = pass_rates.get(student_id, np.nan)
        block["course_prior_mean"] = block.course_id.map(course_stats["mean"])
        block["course_prior_count"] = block.course_id.map(course_stats["count"]).fillna(0)
        block["instructor_prior_mean"] = block.instructor_id.map(instructor_stats["mean"])
        block["instructor_prior_count"] = block.instructor_id.map(instructor_stats["count"]).fillna(0)
        block["student_course_prior_count"] = [int(pair_counts.get((student_id, course_id), 0)) for course_id in block.course_id]
        block["instructor_rating"] = [
            personal.get((student_id, instructor_id), overall.get(instructor_id, 3.0))
            for instructor_id in block.instructor_id
        ]
        pref = tables["preferences"].loc[tables["preferences"].student_id.eq(student_id)].iloc[0]
        preferred_days = rec.day_set(pref.preferred_days)
        block["rank_score"] = (
            0.75 * 0.0 + 0.25 * (block.instructor_rating - 1)
        )  # The grade term is filled after batch prediction.
        block["pref_bonus"] = block.days.map(lambda value: 0.25 if preferred_days & rec.day_set(value) else 0.0)
        candidates_by_student.append(block)

    candidates = pd.concat(candidates_by_student, ignore_index=True)
    model_input = candidates[bundle["features"]].copy()
    for column in bundle["cat_features"]:
        model_input[column] = pd.Categorical(model_input[column].astype("object"), categories=bundle["category_vocab"][column])
    candidates["predicted_grade_points"] = np.clip(bundle["model"].predict(model_input), 0, 4)
    candidates["rank_score"] = (
        0.75 * candidates.predicted_grade_points
        + 0.25 * (candidates.instructor_rating - 1)
        + candidates.pref_bonus
    )

    # Cross-check the vectorized candidate features against the app for one student.
    probe_id = "ST0001" if "ST0001" in set(students.student_id) else students.student_id.iloc[0]
    app_candidates, _, _ = rec.recommend(probe_id, "Spring-2027", bundle, tables)
    vector = candidates.loc[candidates.student_id.eq(probe_id)].sort_values("section_id")
    app = app_candidates.sort_values("section_id")
    assert vector.section_id.tolist() == app.section_id.tolist()
    np.testing.assert_array_equal(vector.predicted_grade_points.to_numpy(), app.predicted_grade_points.to_numpy())

    rows = []
    for student_id, group in candidates.groupby("student_id", sort=False):
        pref = tables["preferences"].loc[tables["preferences"].student_id.eq(student_id)].iloc[0]
        old_ids = schedule_ids(group, pref, documented=False)
        new_ids = schedule_ids(group, pref, documented=True)
        rows.append({
            "student_id": student_id,
            "legacy_sections": ";".join(old_ids),
            "documented_sections": ";".join(new_ids),
            "schedule_changed": old_ids != new_ids,
        })
    population = pd.DataFrame(rows)
    population.to_csv(RESULTS / "schedule_threshold_changes_all_students.csv", index=False)
    changes = int(population.schedule_changed.sum())
    pd.DataFrame([{
        "population_students_with_candidates": len(population),
        "changed_schedules": changes,
        "unchanged_schedules": len(population) - changes,
        "changed_share": changes / len(population) if len(population) else 0,
        "comparison": "legacy 09:00/18:00 behavior vs documented start<10:00/end>16:00",
    }]).to_csv(RESULTS / "schedule_threshold_population_summary.csv", index=False)
    print("Students with eligible sections:", len(population))
    print("Schedules changed under documented rules:", changes, "of", len(population))
    print("Changed share:", changes / len(population) if len(population) else 0)
    print("Vectorized candidates match recommender for", probe_id)


if __name__ == "__main__":
    main()
