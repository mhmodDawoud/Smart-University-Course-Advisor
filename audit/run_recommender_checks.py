"""Run app/recommender behavior checks without a Streamlit UI or pytest."""

import csv
import hashlib
import importlib.util
import sys
import types
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "audit"
RESULTS = AUDIT / "results"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if importlib.util.find_spec("streamlit") is None:
    streamlit_stub = types.ModuleType("streamlit")
    streamlit_stub.cache_data = lambda **kwargs: (lambda function: function)
    sys.modules["streamlit"] = streamlit_stub

from src.app import recommender as rec  # noqa: E402


def _hashes():
    paths = sorted((ROOT / "data" / "raw").glob("*.csv")) + [ROOT / "models" / "course_advisor_model.joblib"]
    return {path.relative_to(ROOT).as_posix(): hashlib.md5(path.read_bytes()).hexdigest() for path in paths}


def _schedule_ids(candidates, pref, use_documented):
    if candidates.empty:
        return []
    ranked = candidates.copy()
    if rec.clean_bool(pref.avoid_early_morning):
        if use_documented:
            ranked = ranked.loc[ranked.start_time.astype(str).ge("10:00")]
        else:
            ranked = ranked.loc[ranked.start_time.map(lambda value: int(str(value).split(":")[0]) >= 9)]
    if rec.clean_bool(pref.avoid_late_evening):
        if use_documented:
            ranked = ranked.loc[ranked.end_time.astype(str).le("16:00")]
        else:
            ranked = ranked.loc[ranked.end_time.map(lambda value: int(str(value).split(":")[0]) < 18)]
    ranked = ranked.sort_values("rank_score", ascending=False)
    chosen, course_ids, credits = [], set(), 0
    for row in ranked.itertuples(index=False):
        if row.course_id in course_ids or credits + int(row.credit_hours) > int(pref.max_credit_hours):
            continue
        if any(rec.has_conflict(row, old) for old in chosen):
            continue
        chosen.append(row)
        course_ids.add(row.course_id)
        credits += int(row.credit_hours)
    return [row.section_id for row in chosen]


def main():
    bundle = rec.load_model_bundle()
    tables = rec.load_tables()
    original_hashes = _hashes()
    metrics_path = RESULTS / "reproduced_metrics.csv"
    metrics_hash = hashlib.md5(metrics_path.read_bytes()).hexdigest()
    report_rows = []

    student_id = "ST0001" if "ST0001" in set(tables["students"].student_id) else tables["students"].student_id.iloc[0]
    candidates_a, schedule_a, summary_a = rec.recommend(student_id, "Spring-2027", bundle, tables)
    candidates_b, schedule_b, summary_b = rec.recommend(student_id, "Spring-2027", bundle, tables)
    deterministic = candidates_a.empty or np.array_equal(candidates_a.predicted_grade_points.to_numpy(), candidates_b.predicted_grade_points.to_numpy())
    if not candidates_a.empty:
        assert candidates_a.predicted_grade_points.between(0, 4).all()
    assert deterministic
    assert summary_a["selected_credits"] == summary_b["selected_credits"]
    reloaded = joblib.load(rec.MODEL_PATH)
    candidates_reload, _, _ = rec.recommend(student_id, "Spring-2027", reloaded, tables)
    reload_equal = candidates_a.empty or np.array_equal(candidates_a.predicted_grade_points.to_numpy(), candidates_reload.predicted_grade_points.to_numpy())
    assert reload_equal
    report_rows += [
        {"check": "deterministic_recommendation", "result": "PASS", "detail": str(deterministic)},
        {"check": "reload_prediction_equality", "result": "PASS", "detail": str(reload_equal)},
        {"check": "prediction_range_0_to_4", "result": "PASS", "detail": "checked returned candidates"},
    ]

    profile = {"admission_year": 2026, "high_school_score": 82.0, "study_hours_per_week": 12.0}
    no_history = pd.DataFrame(columns=["course_id", "semester", "attempt", "grade_points"])
    preferences = {
        "min_credit_hours": 12, "max_credit_hours": 18, "preferred_days": "Sun;Mon;Wed",
        "avoid_early_morning": False, "avoid_late_evening": False,
    }
    metrics_before_student = hashlib.md5(metrics_path.read_bytes()).hexdigest()
    new_candidates, new_schedule, new_summary = rec.recommend(
        "AUDIT_NEW_STUDENT", "Spring-2027", bundle, tables,
        student_profile=profile, past_attempts=no_history, preference_profile=preferences,
    )
    assert not new_candidates.empty
    assert new_candidates.predicted_grade_points.between(0, 4).all()
    assert hashlib.md5(metrics_path.read_bytes()).hexdigest() == metrics_before_student
    report_rows.append({"check": "new_student_with_no_history", "result": "PASS", "detail": f"{len(new_candidates)} section predictions"})

    missing_profile = dict(profile, high_school_score=np.nan, study_hours_per_week=np.nan)
    missing_candidates, _, _ = rec.recommend(
        "AUDIT_MISSING_PROFILE", "Spring-2027", bundle, tables,
        student_profile=missing_profile, past_attempts=no_history, preference_profile=preferences,
    )
    assert missing_candidates.empty or missing_candidates.predicted_grade_points.between(0, 4).all()
    extreme_profile = dict(profile, high_school_score=999, study_hours_per_week=-100)
    extreme_candidates, _, _ = rec.recommend(
        "AUDIT_EXTREME_PROFILE", "Spring-2027", bundle, tables,
        student_profile=extreme_profile, past_attempts=no_history, preference_profile=preferences,
    )
    assert extreme_candidates.empty or extreme_candidates.predicted_grade_points.between(0, 4).all()
    unseen_ok = False
    if not new_candidates.empty:
        history_model_data, _ = rec._history_features(tables, "Spring-2027")
        student_series = pd.Series({**profile, "student_id": "AUDIT_NEW_STUDENT"})
        feature_frame = rec._candidate_features(student_series, new_candidates, history_model_data, no_history)
        probe = feature_frame.iloc[[0]][bundle["features"]].copy()
        probe["course_id"] = "AUDIT_UNSEEN_COURSE"
        probe["instructor_id"] = "AUDIT_UNSEEN_INSTRUCTOR"
        for column in bundle["cat_features"]:
            probe[column] = pd.Categorical(probe[column].astype("object"), categories=bundle["category_vocab"][column])
        unseen_ok = bool(np.isfinite(bundle["model"].predict(probe)).all())
    assert unseen_ok
    report_rows += [
        {"check": "missing_background_values", "result": "PASS", "detail": f"{len(missing_candidates)} predictions returned"},
        {"check": "unseen_course_and_instructor", "result": "PASS", "detail": str(unseen_ok)},
        {"check": "extreme_background_inputs", "result": "PASS", "detail": "predictions clipped to 0..4; inputs are not range-validated by recommender"},
    ]

    grades = tables["grades"].copy()
    grades["semester_key"] = grades.semester.map(rec.semester_key)
    history = grades.loc[grades.semester_key.lt(rec.semester_key("Spring-2027"))]
    prereq_map = tables["prerequisites"].groupby("course_id").prerequisite_course_id.apply(set).to_dict()
    sample_ids = tables["students"].student_id.sample(n=min(50, len(tables["students"])), random_state=42)
    threshold_rows = []
    time_conflicts = duplicate_courses = prerequisite_violations = passed_course_violations = max_credit_violations = 0
    min_credit_shortfalls = 0
    for current_id in sample_ids:
        candidates, schedule, summary = rec.recommend(current_id, "Spring-2027", bundle, tables)
        pref = tables["preferences"].loc[tables["preferences"].student_id.eq(current_id)].iloc[0]
        code_ids = list(schedule.section_id) if not schedule.empty else []
        documented_ids = _schedule_ids(candidates, pref, use_documented=True)
        legacy_ids = _schedule_ids(candidates, pref, use_documented=False)
        assert documented_ids == code_ids
        threshold_rows.append({
            "student_id": current_id,
            "code_rule_sections": ";".join(code_ids),
            "legacy_rule_sections": ";".join(legacy_ids),
            "documented_rule_sections": ";".join(documented_ids),
            "schedule_changed": legacy_ids != documented_ids,
        })
        if schedule.empty:
            continue
        max_credit_violations += int(summary["selected_credits"] > summary.get("maximum_credits", 18))
        min_credit_shortfalls += int(summary["selected_credits"] < summary.get("minimum_credits", 0))
        duplicate_courses += int(schedule.course_id.nunique() != len(schedule))
        past = history.loc[history.student_id.eq(current_id)]
        passed = set(past.groupby("course_id").grade_points.max().loc[lambda values: values.ge(1)].index)
        for row in schedule.itertuples(index=False):
            passed_course_violations += int(row.course_id in passed)
            prerequisite_violations += int(not prereq_map.get(row.course_id, set()).issubset(passed))
        rows = list(schedule.itertuples(index=False))
        for index, left in enumerate(rows):
            for right in rows[index + 1:]:
                time_conflicts += int(rec.has_conflict(left, right))
        assert summary["current_cumulative_gpa"] == summary["current_cumulative_gpa"]
        course_credits = tables["courses"].set_index("course_id").credit_hours.to_dict()
        past["credit_hours"] = past.course_id.map(course_credits)
        latest = past.sort_values(["semester_key", "attempt"]).drop_duplicates("course_id", keep="last")
        projected = latest.set_index("course_id").grade_points.to_dict()
        for row in schedule.itertuples(index=False):
            projected[row.course_id] = row.predicted_grade_points
        expected = float(np.average(list(projected.values()), weights=[course_credits[c] for c in projected]))
        assert abs(expected - summary["projected_cumulative_gpa"]) < 1e-10

    pd.DataFrame(threshold_rows).to_csv(RESULTS / "schedule_threshold_changes.csv", index=False)
    assert time_conflicts == duplicate_courses == prerequisite_violations == passed_course_violations == max_credit_violations == 0
    report_rows += [
        {"check": "schedule_constraints_50_students", "result": "PASS", "detail": "0 conflicts, duplicates, unmet prerequisites, passed-course selections, or max-credit violations"},
        {"check": "below_minimum_credit_schedules_in_50", "result": "OBSERVED", "detail": str(min_credit_shortfalls)},
        {"check": "documented_time_rule_schedule_changes_in_50", "result": "OBSERVED", "detail": str(sum(row["schedule_changed"] for row in threshold_rows))},
        {"check": "projected_gpa_recalculation", "result": "PASS", "detail": "latest attempt per course, credit-weighted; checked all nonempty sampled schedules"},
    ]

    # Compare the schema-defined cumulative GPA with the value stored in students.csv.
    all_students = pd.read_csv(ROOT / "data" / "raw" / "students.csv")
    all_grades = pd.read_csv(ROOT / "data" / "raw" / "grades.csv")
    all_courses = pd.read_csv(ROOT / "data" / "raw" / "courses.csv", usecols=["course_id", "credit_hours"])
    all_grades["semester_key"] = all_grades.semester.map(rec.semester_key)
    all_grades["credit_hours"] = all_grades.course_id.map(all_courses.set_index("course_id").credit_hours)
    all_grades = all_grades.loc[all_grades.semester_key.lt(rec.semester_key("Spring-2027"))]
    latest_all = all_grades.sort_values(["semester_key", "attempt"]).drop_duplicates(["student_id", "course_id"], keep="last")
    calculated = latest_all.assign(weighted=lambda frame: frame.grade_points * frame.credit_hours).groupby("student_id").agg(points=("weighted", "sum"), credits=("credit_hours", "sum"))
    calculated["calculated_gpa"] = calculated.points / calculated.credits
    comparison = all_students[["student_id", "gpa_so_far"]].merge(calculated[["calculated_gpa"]], left_on="student_id", right_index=True, how="left")
    comparison["absolute_difference"] = (comparison.gpa_so_far - comparison.calculated_gpa).abs()
    comparison.to_csv(RESULTS / "gpa_schema_comparison.csv", index=False)
    max_gpa_delta = float(comparison.absolute_difference.max())
    report_rows.append({"check": "stored_gpa_vs_latest_attempt_definition", "result": "OBSERVED", "detail": f"max absolute difference {max_gpa_delta:.8f}; mismatches > 0.01: {int(comparison.absolute_difference.gt(0.01).sum())}"})

    pd.DataFrame(report_rows).to_csv(RESULTS / "recommendation_checks.csv", index=False)
    assert _hashes() == original_hashes
    assert hashlib.md5(metrics_path.read_bytes()).hexdigest() == metrics_hash
    print(pd.DataFrame(report_rows).to_string(index=False))
    print("Schedule rules changed in sample:", sum(row["schedule_changed"] for row in threshold_rows), "/", len(threshold_rows))
    print("Minimum-credit shortfalls in sample:", min_credit_shortfalls, "/", len(threshold_rows))
    print("Stored GPA maximum difference:", max_gpa_delta, "mismatches >0.01:", int(comparison.absolute_difference.gt(0.01).sum()))
    print("Raw CSV/model MD5 unchanged:", _hashes() == original_hashes)
    print("Reported metrics unchanged after new-student input:", hashlib.md5(metrics_path.read_bytes()).hexdigest() == metrics_hash)


if __name__ == "__main__":
    main()
