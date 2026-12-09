import ast
import hashlib
import importlib.util
import sys
import types
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "audit"
RESULTS = AUDIT / "results"
sys.dont_write_bytecode = True
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The audit environment has no Streamlit wheel. The recommender only needs
# Streamlit's cache decorator, so use a no-op shim for these logic-only tests.
if importlib.util.find_spec("streamlit") is None:
    streamlit_stub = types.ModuleType("streamlit")
    streamlit_stub.cache_data = lambda **kwargs: (lambda function: function)
    sys.modules["streamlit"] = streamlit_stub

from src.app import recommender as rec  # noqa: E402


TARGET = "Spring-2027"
VALIDATION = "Spring-2026"
TEST_TERM = "Fall-2026"
HISTORY_FEATURES = [
    "student_prior_mean", "student_prior_count", "student_prior_pass_rate",
    "course_prior_mean", "course_prior_count", "instructor_prior_mean",
    "instructor_prior_count", "student_course_prior_count",
]
FORBIDDEN = {
    "score", "grade_points", "letter_grade", "fail_reason", "final_exam_score",
    "midterm_score", "attendance_rate", "assign_avg", "quiz_avg",
    "assignments_submitted_ratio", "avg_days_late", "lms_logins", "forum_posts",
    "gpa_so_far", "feedback_instructor", "instructor_rating", "teaching_clarity",
    "support_availability", "grading_fairness", "course_rating",
    "perceived_difficulty", "would_recommend_instructor", "sentiment", "comment",
}


def _key(term):
    return rec.semester_key(term)


def _model_data():
    tables = rec.load_tables()
    students, courses, instructors = tables["students"], tables["courses"], tables["instructors"]
    grades = tables["grades"].copy()
    model_data = (grades
        .merge(students[["student_id", "admission_year", "high_school_score", "study_hours_per_week"]],
               on="student_id", how="left", validate="many_to_one")
        .merge(courses[["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]],
               on="course_id", how="left", validate="many_to_one")
        .merge(instructors[["instructor_id", "years_experience"]],
               on="instructor_id", how="left", validate="many_to_one"))
    model_data["semester_key"] = model_data["semester"].map(_key)
    model_data[HISTORY_FEATURES] = np.nan

    for term in sorted(model_data["semester_key"].unique()):
        idx = model_data.index[model_data.semester_key.eq(term)]
        prior = model_data.loc[model_data.semester_key.lt(term)]
        if prior.empty:
            model_data.loc[idx, [
                "student_prior_count", "course_prior_count",
                "instructor_prior_count", "student_course_prior_count",
            ]] = 0
            continue
        for key, mean_col, count_col in [
            ("student_id", "student_prior_mean", "student_prior_count"),
            ("course_id", "course_prior_mean", "course_prior_count"),
            ("instructor_id", "instructor_prior_mean", "instructor_prior_count"),
        ]:
            stats = prior.groupby(key).grade_points.agg(["mean", "count"])
            model_data.loc[idx, mean_col] = model_data.loc[idx, key].map(stats["mean"])
            model_data.loc[idx, count_col] = model_data.loc[idx, key].map(stats["count"]).fillna(0)
        pass_rate = prior.assign(passed=prior.grade_points.ge(1).astype(float)).groupby("student_id").passed.mean()
        model_data.loc[idx, "student_prior_pass_rate"] = model_data.loc[idx, "student_id"].map(pass_rate)
        attempt_counts = prior.groupby(["student_id", "course_id"]).size()
        model_data.loc[idx, "student_course_prior_count"] = [
            attempt_counts.get((student_id, course_id), 0)
            for student_id, course_id in zip(model_data.loc[idx, "student_id"], model_data.loc[idx, "course_id"])
        ]
        model_data.loc[idx, "student_course_prior_count"] = model_data.loc[idx, "student_course_prior_count"].fillna(0)
    return tables, model_data


def _cast_categories(frame, bundle, categorical):
    result = frame.copy()
    for column in categorical:
        result[column] = pd.Categorical(
            result[column].astype("object"),
            categories=bundle["category_vocab"][column],
        )
    return result


def _new_hgb(bundle):
    params = bundle["selected_parameters"]
    if isinstance(params, str):
        params = ast.literal_eval(params)
    if bundle["model_kind"] != "HistGradientBoosting":
        raise AssertionError(f"Saved model is {bundle['model_kind']}; audit factory currently expects the observed HGB bundle")
    return HistGradientBoostingRegressor(
        categorical_features="from_dtype",
        learning_rate=0.08,
        max_iter=100,
        max_leaf_nodes=params["max_leaf_nodes"],
        min_samples_leaf=20,
        l2_regularization=params["l2_regularization"],
        early_stopping=False,
        random_state=42,
    )


def _metric_row(name, truth, prediction):
    return {
        "model": name,
        "MAE": mean_absolute_error(truth, prediction),
        "RMSE": mean_squared_error(truth, prediction) ** 0.5,
        "R2": r2_score(truth, prediction),
        "within_0_5_share": float(np.mean(np.abs(np.asarray(truth) - np.asarray(prediction)) <= 0.5)),
    }


def _greedy_schedule_ids(candidates, pref, *, documented_rules):
    if candidates.empty:
        return []
    ranked = candidates.copy()
    if rec.clean_bool(pref.avoid_early_morning):
        if documented_rules:
            ranked = ranked.loc[ranked.start_time.astype(str).ge("10:00")]
        else:
            ranked = ranked.loc[ranked.start_time.map(lambda value: int(str(value).split(":")[0]) >= 9)]
    if rec.clean_bool(pref.avoid_late_evening):
        if documented_rules:
            ranked = ranked.loc[ranked.end_time.astype(str).le("16:00")]
        else:
            ranked = ranked.loc[ranked.end_time.map(lambda value: int(str(value).split(":")[0]) < 18)]
    ranked = ranked.sort_values("rank_score", ascending=False)
    chosen, courses, credits = [], set(), 0
    max_credits = int(pref.max_credit_hours)
    for row in ranked.itertuples(index=False):
        if row.course_id in courses or credits + int(row.credit_hours) > max_credits:
            continue
        if any(rec.has_conflict(row, previous) for previous in chosen):
            continue
        chosen.append(row)
        courses.add(row.course_id)
        credits += int(row.credit_hours)
    return [row.section_id for row in chosen]


@pytest.fixture(scope="session")
def bundle_tables():
    return rec.load_model_bundle(), rec.load_tables()


@pytest.fixture(scope="session")
def metric_audit(bundle_tables):
    bundle, tables = bundle_tables
    data = (tables["grades"]
        .merge(tables["students"][["student_id", "admission_year", "high_school_score", "study_hours_per_week"]],
               on="student_id", how="left", validate="many_to_one")
        .merge(tables["courses"][["course_id", "name", "department", "credit_hours", "level", "course_type", "semester_offered"]],
               on="course_id", how="left", validate="many_to_one")
        .merge(tables["instructors"][["instructor_id", "years_experience"]],
               on="instructor_id", how="left", validate="many_to_one"))
    data["semester_key"] = data["semester"].map(_key)
    # Build the point-in-time columns using the same strict earlier-term rule as the notebook.
    data[HISTORY_FEATURES] = np.nan
    for term in sorted(data.semester_key.unique()):
        idx = data.index[data.semester_key.eq(term)]
        prior = data.loc[data.semester_key.lt(term)]
        if prior.empty:
            data.loc[idx, ["student_prior_count", "course_prior_count", "instructor_prior_count", "student_course_prior_count"]] = 0
            continue
        for key, mean_col, count_col in [
            ("student_id", "student_prior_mean", "student_prior_count"),
            ("course_id", "course_prior_mean", "course_prior_count"),
            ("instructor_id", "instructor_prior_mean", "instructor_prior_count"),
        ]:
            stats = prior.groupby(key).grade_points.agg(["mean", "count"])
            data.loc[idx, mean_col] = data.loc[idx, key].map(stats["mean"])
            data.loc[idx, count_col] = data.loc[idx, key].map(stats["count"]).fillna(0)
        rates = prior.assign(passed=prior.grade_points.ge(1).astype(float)).groupby("student_id").passed.mean()
        data.loc[idx, "student_prior_pass_rate"] = data.loc[idx, "student_id"].map(rates)
        counts = prior.groupby(["student_id", "course_id"]).size()
        data.loc[idx, "student_course_prior_count"] = [
            counts.get((student_id, course_id), 0)
            for student_id, course_id in zip(data.loc[idx, "student_id"], data.loc[idx, "course_id"])
        ]
        data.loc[idx, "student_course_prior_count"] = data.loc[idx, "student_course_prior_count"].fillna(0)

    cutoff = _key(TEST_TERM)
    train = data.loc[data.semester_key.lt(cutoff)].copy()
    test = data.loc[data.semester.eq(TEST_TERM)].copy()
    assert not set(train.enrollment_id) & set(test.enrollment_id)
    features = list(bundle["features"])
    cats = list(bundle["cat_features"])
    X_train, y_train = train[features], train.grade_points
    X_test, y_test = test[features], test.grade_points
    model = _new_hgb(bundle)
    model.fit(_cast_categories(X_train, bundle, cats), y_train)
    model_pred = np.clip(model.predict(_cast_categories(X_test, bundle, cats)), 0, 4)

    overall_mean = float(y_train.mean())
    course_means = train.groupby("course_id").grade_points.mean()
    student_means = train.groupby("student_id").grade_points.mean()
    predictions = {
        "Selected model (fixed validation choice)": model_pred,
        "Training-mean baseline": np.repeat(overall_mean, len(test)),
        "Course-prior-mean baseline": test.course_id.map(course_means).fillna(overall_mean).to_numpy(),
        "Student-past-mean baseline": test.student_id.map(student_means).fillna(overall_mean).to_numpy(),
    }
    rows = [_metric_row(name, y_test, pred) for name, pred in predictions.items()]
    pd.DataFrame(rows).to_csv(RESULTS / "reproduced_metrics.csv", index=False)

    ablations = []
    groups = {
        "full_features": [],
        "without_history": HISTORY_FEATURES,
        "without_instructor": ["years_experience", "instructor_id", "instructor_prior_mean", "instructor_prior_count"],
        "without_categoricals": cats,
    }
    for name, dropped in groups.items():
        keep = [column for column in features if column not in dropped]
        kept_cats = [column for column in cats if column in keep]
        ablated = _new_hgb(bundle)
        ablated.fit(_cast_categories(train[keep], bundle, kept_cats), y_train)
        pred = np.clip(ablated.predict(_cast_categories(test[keep], bundle, kept_cats)), 0, 4)
        row = _metric_row(name, y_test, pred)
        row["delta_MAE_vs_full"] = row["MAE"] - rows[0]["MAE"]
        ablations.append(row)
    pd.DataFrame(ablations).to_csv(RESULTS / "ablation_metrics.csv", index=False)

    abs_error = np.abs(y_test.to_numpy() - model_pred)
    scored = test[["enrollment_id", "student_id", "course_id", "semester", "attempt", "level", "department", "student_prior_count"]].copy()
    scored["actual_grade_points"] = y_test.to_numpy()
    scored["predicted_grade_points"] = model_pred
    scored["absolute_error"] = abs_error
    groups_out = []
    for label, group_col in [("level", "level"), ("department", "department"), ("retake", None), ("little_history_le_2", None)]:
        if group_col:
            slices = scored.groupby(group_col, dropna=False)
        elif label == "retake":
            slices = [("retake (attempt>1)", scored.loc[scored.attempt.gt(1)]), ("first attempt", scored.loc[scored.attempt.eq(1)])]
        else:
            slices = [("little history (prior count<=2)", scored.loc[scored.student_prior_count.le(2)]),
                      ("more history (prior count>2)", scored.loc[scored.student_prior_count.gt(2)])]
        for key, part in slices:
            if len(part):
                groups_out.append({"group_type": label, "group": key, "rows": len(part), "MAE": float(part.absolute_error.mean())})
    pd.DataFrame(groups_out).to_csv(RESULTS / "error_analysis.csv", index=False)
    scored.nlargest(10, "absolute_error").to_csv(RESULTS / "worst10_predictions.csv", index=False)

    base_mae = mean_absolute_error(y_test, model_pred)
    importance = []
    for column in features:
        permuted = X_test.copy()
        permuted[column] = permuted[column].sample(frac=1, random_state=42).to_numpy()
        permuted = _cast_categories(permuted, bundle, cats)
        p = np.clip(model.predict(permuted), 0, 4)
        importance.append({"feature": column, "permutation_delta_MAE": mean_absolute_error(y_test, p) - base_mae})
    pd.DataFrame(importance).sort_values("permutation_delta_MAE", ascending=False).to_csv(RESULTS / "feature_importance.csv", index=False)

    # Negative control: same basic features, but shuffled training targets.
    basic = [
        "admission_year", "high_school_score", "study_hours_per_week", "credit_hours",
        "level", "years_experience", "attempt", "course_id", "department",
        "course_type", "semester_offered", "instructor_id",
    ]
    train_shuf = data.loc[data.semester_key.lt(cutoff)].copy()
    test_shuf = data.loc[data.semester.eq(TEST_TERM)].copy()
    basic_cats = [column for column in cats if column in basic]
    shuffled = _new_hgb(bundle)
    # The negative control uses the original test helper's smaller, fixed tree.
    shuffled = HistGradientBoostingRegressor(
        categorical_features="from_dtype", random_state=42, max_iter=50,
    )
    shuffled.fit(
        _cast_categories(train_shuf[basic], bundle, basic_cats),
        train_shuf.grade_points.sample(frac=1.0, random_state=42).to_numpy(),
    )
    shuffled_pred = shuffled.predict(_cast_categories(test_shuf[basic], bundle, basic_cats))
    shuffled_r2 = r2_score(test_shuf.grade_points, shuffled_pred)
    pd.DataFrame([{"negative_control": "shuffled target", "test_R2": shuffled_r2}]).to_csv(
        RESULTS / "shuffled_target.csv", index=False
    )
    return {
        "metrics": rows,
        "ablations": ablations,
        "error_groups": groups_out,
        "shuffled_r2": shuffled_r2,
        "test_size": len(test),
        "features": features,
    }


@pytest.fixture(scope="session")
def protected_hashes(metric_audit):
    protected = list((ROOT / "data" / "raw").glob("*.csv")) + [
        ROOT / "models" / "course_advisor_model.joblib",
        RESULTS / "reproduced_metrics.csv",
    ]
    return {str(path): hashlib.md5(path.read_bytes()).hexdigest() for path in protected}


def test_forbidden_columns_and_expected_features(bundle_tables):
    bundle, _ = bundle_tables
    assert not (set(bundle["features"]) & FORBIDDEN)
    assert len(bundle["features"]) == 20
    assert set(HISTORY_FEATURES).issubset(bundle["features"])
    assert "gpa_so_far" not in bundle["features"]


def test_point_in_time_features_and_split_ids(metric_audit):
    tables, data = _model_data()
    row_sample = data.sample(n=min(100, len(data)), random_state=42)
    for row in row_sample.itertuples(index=False):
        prior = data.loc[data.semester_key.lt(row.semester_key)]
        course_rows = prior.loc[prior.course_id.eq(row.course_id), "grade_points"]
        assert row.course_prior_count == len(course_rows)
        if len(course_rows):
            assert row.course_prior_mean == pytest.approx(course_rows.mean())
        student_rows = prior.loc[prior.student_id.eq(row.student_id), "grade_points"]
        assert row.student_prior_count == len(student_rows)
        if len(student_rows):
            assert row.student_prior_mean == pytest.approx(student_rows.mean())
        pair_count = len(prior.loc[prior.student_id.eq(row.student_id) & prior.course_id.eq(row.course_id)])
        assert row.student_course_prior_count == pair_count
    grades = tables["grades"].copy()
    grades["key"] = grades.semester.map(_key)
    train = grades.loc[grades.key.lt(_key(TEST_TERM))]
    test = grades.loc[grades.semester.eq(TEST_TERM)]
    assert not set(train.enrollment_id) & set(test.enrollment_id)


def test_metrics_baselines_ablation_and_error_analysis(metric_audit):
    assert metric_audit["test_size"] == 7208
    assert {row["model"] for row in metric_audit["metrics"]} == {
        "Selected model (fixed validation choice)", "Training-mean baseline",
        "Course-prior-mean baseline", "Student-past-mean baseline",
    }
    assert len(metric_audit["ablations"]) == 4
    assert all(np.isfinite(row["MAE"]) for row in metric_audit["ablations"])
    assert metric_audit["error_groups"]
    assert (RESULTS / "worst10_predictions.csv").is_file()
    assert (RESULTS / "feature_importance.csv").is_file()


def test_shuffled_target_has_no_useful_signal(metric_audit):
    assert metric_audit["shuffled_r2"] <= 0.05


def test_recommendations_are_deterministic_bounded_and_reloadable(bundle_tables):
    bundle, tables = bundle_tables
    student_id = "ST0001" if "ST0001" in set(tables["students"].student_id) else tables["students"].student_id.iloc[0]
    candidates_a, schedule_a, summary_a = rec.recommend(student_id, TARGET, bundle, tables)
    candidates_b, schedule_b, summary_b = rec.recommend(student_id, TARGET, bundle, tables)
    if not candidates_a.empty:
        assert candidates_a.predicted_grade_points.between(0, 4).all()
        np.testing.assert_array_equal(candidates_a.predicted_grade_points, candidates_b.predicted_grade_points)
        reloaded = joblib.load(rec.MODEL_PATH)
        candidates_c, _, _ = rec.recommend(student_id, TARGET, reloaded, tables)
        np.testing.assert_array_equal(candidates_a.predicted_grade_points, candidates_c.predicted_grade_points)
    assert summary_a["selected_credits"] == summary_b["selected_credits"]


def test_new_student_prediction_does_not_change_data_model_or_metrics(bundle_tables, protected_hashes):
    bundle, tables = bundle_tables
    profile = {"admission_year": 2026, "high_school_score": 82.0, "study_hours_per_week": 12.0}
    no_history = pd.DataFrame(columns=["course_id", "semester", "attempt", "grade_points"])
    preferences = {
        "min_credit_hours": 12, "max_credit_hours": 18, "preferred_days": "Sun;Mon;Wed",
        "avoid_early_morning": False, "avoid_late_evening": False,
    }
    candidates, schedule, _ = rec.recommend(
        "AUDIT_NEW_STUDENT", TARGET, bundle, tables, student_profile=profile,
        past_attempts=no_history, preference_profile=preferences,
    )
    assert not candidates.empty
    assert candidates.predicted_grade_points.between(0, 4).all()
    after = {
        str(path): hashlib.md5(Path(path).read_bytes()).hexdigest()
        for path in protected_hashes
    }
    assert after == protected_hashes


def test_robustness_missing_unseen_categories_and_out_of_range(bundle_tables):
    bundle, tables = bundle_tables
    student_id = "ST0001" if "ST0001" in set(tables["students"].student_id) else tables["students"].student_id.iloc[0]
    student = tables["students"].loc[tables["students"].student_id.eq(student_id)].iloc[0].to_dict()
    student["high_school_score"] = np.nan
    student["study_hours_per_week"] = np.nan
    candidates, _, _ = rec.recommend(student_id, TARGET, bundle, tables, student_profile=student)
    assert candidates.empty or candidates.predicted_grade_points.between(0, 4).all()
    if not candidates.empty:
        probe = candidates.iloc[[0]][bundle["features"]].copy()
        probe["course_id"] = "UNSEEN_COURSE"
        probe["instructor_id"] = "UNSEEN_INSTRUCTOR"
        probe = _cast_categories(probe, bundle, bundle["cat_features"])
        assert np.isfinite(bundle["model"].predict(probe)).all()
    student["high_school_score"] = 999
    student["study_hours_per_week"] = -100
    extreme, _, _ = rec.recommend(student_id, TARGET, bundle, tables, student_profile=student)
    assert extreme.empty or extreme.predicted_grade_points.between(0, 4).all()


def test_schedule_constraints_for_50_random_students(bundle_tables):
    bundle, tables = bundle_tables
    ids = tables["students"].student_id.sample(n=min(50, len(tables["students"])), random_state=42)
    all_grades = tables["grades"].copy()
    all_grades["key"] = all_grades.semester.map(_key)
    history = all_grades.loc[all_grades.key.lt(_key(TARGET))]
    prereq_map = tables["prerequisites"].groupby("course_id").prerequisite_course_id.apply(set).to_dict()
    changes = []
    for student_id in ids:
        candidates, schedule, summary = rec.recommend(student_id, TARGET, bundle, tables)
        assert summary["selected_credits"] <= summary.get("maximum_credits", 18)
        pref = tables["preferences"].loc[tables["preferences"].student_id.eq(student_id)].iloc[0]
        code_ids = list(schedule.section_id) if not schedule.empty else []
        documented_ids = _greedy_schedule_ids(candidates, pref, documented_rules=True)
        legacy_ids = _greedy_schedule_ids(candidates, pref, documented_rules=False)
        assert documented_ids == code_ids
        changes.append({
            "student_id": student_id,
            "code_rule_sections": ";".join(code_ids),
            "legacy_rule_sections": ";".join(legacy_ids),
            "documented_rule_sections": ";".join(documented_ids),
            "schedule_changed": legacy_ids != documented_ids,
            "below_minimum_credits": summary.get("selected_credits", 0) < summary.get("minimum_credits", 0),
        })
        if schedule.empty:
            continue
        assert schedule.course_id.nunique() == len(schedule)
        assert set(schedule.section_id).issubset(set(candidates.section_id))
        passed = set(
            history.loc[history.student_id.eq(student_id)]
            .groupby("course_id").grade_points.max().loc[lambda values: values.ge(1)].index
        )
        for row in schedule.itertuples(index=False):
            assert row.course_id not in passed
            assert prereq_map.get(row.course_id, set()).issubset(passed)
        rows = list(schedule.itertuples(index=False))
        for i, left in enumerate(rows):
            for right in rows[i + 1:]:
                assert not rec.has_conflict(left, right)
    pd.DataFrame(changes).to_csv(RESULTS / "schedule_threshold_changes.csv", index=False)


def test_manual_training_templates_are_empty_and_prediction_is_separate():
    students = pd.read_csv(ROOT / "notebooks/manual_training/manual_students.csv")
    attempts = pd.read_csv(ROOT / "notebooks/manual_training/manual_course_attempts.csv")
    assert students.empty and attempts.empty
