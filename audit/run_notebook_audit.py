"""Execute the all-in-one notebook cells without saving outputs or replacing the model."""

import ast
import contextlib
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "audit"
RESULTS = AUDIT / "results"
NOTEBOOK = ROOT / "notebooks" / "course_advisor_ml.ipynb"
MODEL_PATH = ROOT / "models" / "course_advisor_model.joblib"
RESULTS.mkdir(parents=True, exist_ok=True)
LOG_PATH = RESULTS / "notebook_execution.log"


def write_csv(path, rows):
    rows = list(rows)
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def metric_row(label, truth, prediction, np, mean_absolute_error, mean_squared_error, r2_score):
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    import numpy as np

    errors = np.abs(np.asarray(truth) - np.asarray(prediction))
    return {
        "model": label,
        "MAE": float(mean_absolute_error(truth, prediction)),
        "RMSE": float(mean_squared_error(truth, prediction) ** 0.5),
        "R2": float(r2_score(truth, prediction)),
        "within_0_5_share": float(np.mean(errors <= 0.5)),
    }


def run_notebook():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    namespace = {"__name__": "__main__"}
    blocked_dump = False
    original_dump = None
    with LOG_PATH.open("w", encoding="utf-8", buffering=1) as log:
        log.write("Audit mode: source notebook cells, clean Python namespace, source model write disabled.\n")
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                for cell_index, cell in enumerate(notebook["cells"]):
                    if cell.get("cell_type") != "code":
                        continue
                    source = "".join(cell.get("source", []))
                    log.write(f"\n--- CELL {cell_index} START ---\n")
                    if cell_index == 64:
                        import joblib

                        original_dump = joblib.dump

                        def blocked_joblib_dump(obj, filename, *args, **kwargs):
                            nonlocal blocked_dump
                            blocked_dump = True
                            log.write(f"\nAUDIT SAFEGUARD: skipped joblib.dump to {filename}\n")
                            return [str(filename)]

                        joblib.dump = blocked_joblib_dump
                    try:
                        exec(compile(source, f"{NOTEBOOK.name}:cell-{cell_index}", "exec"), namespace)
                    finally:
                        if cell_index == 64 and original_dump is not None:
                            import joblib

                            joblib.dump = original_dump
                    log.write(f"\n--- CELL {cell_index} DONE ---\n")
                if not blocked_dump:
                    raise RuntimeError("Notebook model-save call was not intercepted.")
            except BaseException:
                import traceback

                traceback.print_exc(file=log)
                raise
    return namespace


def add_metric_artifacts(ns):
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    data = ns["model_data"]
    bundle = ns["model_bundle"]
    features = list(ns["features"])
    cat_features = list(ns["cat_features"])
    category_vocab = ns["category_vocab"]
    test_mask = ns["test_mask"]
    final_train_mask = ns["final_train_mask"]
    test_rows = data.loc[test_mask].copy()
    train_rows = data.loc[final_train_mask].copy()
    y_test = test_rows["grade_points"]
    truth = y_test.to_numpy()
    model_prediction = np.asarray(ns["test_prediction"])
    global_mean = float(train_rows.grade_points.mean())
    course_means = train_rows.groupby("course_id").grade_points.mean()
    student_means = train_rows.groupby("student_id").grade_points.mean()
    predictions = {
        ns["best_model_kind"]: model_prediction,
        "Training-mean baseline": np.repeat(global_mean, len(test_rows)),
        "Course-prior-mean baseline": test_rows.course_id.map(course_means).fillna(global_mean).to_numpy(),
        "Student-past-mean baseline": test_rows.student_prior_mean.fillna(global_mean).to_numpy(),
    }
    rows = [metric_row(name, truth, pred, np, mean_absolute_error, mean_squared_error, r2_score)
            for name, pred in predictions.items()]
    write_csv(RESULTS / "reproduced_metrics.csv", rows)
    ns["final_evaluation"].to_csv(RESULTS / "final_evaluation.csv", index=False)
    ns["validation_results"].to_csv(RESULTS / "validation_results.csv", index=False)

    params = bundle["selected_parameters"]
    if isinstance(params, str):
        params = ast.literal_eval(params)

    def cast_tree(frame, keep):
        result = frame[keep].copy()
        for column in cat_features:
            if column in keep:
                result[column] = pd.Categorical(result[column].astype("object"), categories=category_vocab[column])
        return result

    def fit_tree(keep):
        model = HistGradientBoostingRegressor(
            categorical_features="from_dtype", learning_rate=0.08, max_iter=100,
            max_leaf_nodes=params["max_leaf_nodes"], min_samples_leaf=20,
            l2_regularization=params["l2_regularization"], early_stopping=False, random_state=42,
        )
        model.fit(cast_tree(ns["X_final_train"], keep), ns["y_final_train"])
        return model

    if ns["best_model_kind"] != "HistGradientBoosting":
        raise RuntimeError("Audit ablation/permutation helper expects the loaded team bundle's HGB model.")
    groups = {
        "full_features": [],
        "without_history": ns["hist_cols"],
        "without_instructor": ["years_experience", "instructor_id", "instructor_prior_mean", "instructor_prior_count"],
        "without_categoricals": cat_features,
    }
    ablation_rows = []
    for label, dropped in groups.items():
        keep = [column for column in features if column not in dropped]
        model = fit_tree(keep)
        prediction = np.clip(model.predict(cast_tree(ns["X_test"], keep)), 0, 4)
        row = metric_row(label, truth, prediction, np, mean_absolute_error, mean_squared_error, r2_score)
        row["delta_MAE_vs_full"] = row["MAE"] - rows[0]["MAE"]
        ablation_rows.append(row)
    write_csv(RESULTS / "ablation_metrics.csv", ablation_rows)

    full_model = fit_tree(features)
    full_test = cast_tree(ns["X_test"], features)
    base_mae = mean_absolute_error(truth, np.clip(full_model.predict(full_test), 0, 4))
    importance_rows = []
    rng = np.random.default_rng(42)
    for column in features:
        permuted = ns["X_test"].copy()
        permuted[column] = rng.permutation(permuted[column].to_numpy())
        prediction = np.clip(full_model.predict(cast_tree(permuted, features)), 0, 4)
        importance_rows.append({
            "feature": column,
            "permutation_delta_MAE": float(mean_absolute_error(truth, prediction) - base_mae),
        })
    write_csv(RESULTS / "feature_importance.csv",
              sorted(importance_rows, key=lambda row: row["permutation_delta_MAE"], reverse=True))

    scored = test_rows[["enrollment_id", "student_id", "course_id", "semester", "attempt", "level", "department", "student_prior_count"]].copy()
    scored["actual_grade_points"] = truth
    scored["predicted_grade_points"] = model_prediction
    scored["absolute_error"] = np.abs(truth - model_prediction)
    error_groups = []
    for label, groups_by in [
        ("level", scored.groupby("level", dropna=False)),
        ("department", scored.groupby("department", dropna=False)),
        ("retake", [("attempt>1", scored.loc[scored.attempt.gt(1)]), ("attempt=1", scored.loc[scored.attempt.eq(1)])]),
        ("history", [("prior count<=2", scored.loc[scored.student_prior_count.le(2)]), ("prior count>2", scored.loc[scored.student_prior_count.gt(2)])]),
    ]:
        for key, group in groups_by:
            if len(group):
                error_groups.append({"group_type": label, "group": key, "rows": len(group), "MAE": float(group.absolute_error.mean())})
    write_csv(RESULTS / "error_analysis.csv", error_groups)
    scored.nlargest(10, "absolute_error").to_csv(RESULTS / "worst10_predictions.csv", index=False)

    basic_features = [
        "admission_year", "high_school_score", "study_hours_per_week", "credit_hours", "level",
        "years_experience", "attempt", "course_id", "department", "course_type", "semester_offered", "instructor_id",
    ]
    basic_categories = [column for column in cat_features if column in basic_features]
    negative_control = HistGradientBoostingRegressor(categorical_features="from_dtype", random_state=42, max_iter=50)
    shuffled_y = ns["y_final_train"].sample(frac=1.0, random_state=42).to_numpy()
    negative_control.fit(cast_tree(ns["X_final_train"], basic_features), shuffled_y)
    shuffled_prediction = negative_control.predict(cast_tree(ns["X_test"], basic_features))
    shuffled_r2 = float(r2_score(truth, shuffled_prediction))
    write_csv(RESULTS / "shuffled_target.csv", [{"negative_control": "shuffled target", "test_R2": shuffled_r2}])

    # The persisted model is loaded from disk and compared on the notebook's same candidate rows.
    import joblib

    persisted = joblib.load(MODEL_PATH)
    candidates = ns["candidates"]
    if candidates.empty:
        comparison = {"rows": 0, "max_absolute_difference": 0.0, "exact_equal": True}
    else:
        candidate_input = ns["model_input"](ns["best_model_kind"], candidates)
        notebook_prediction = candidates["predicted_grade_points"].to_numpy()
        saved_prediction = np.clip(persisted["model"].predict(candidate_input), 0, 4)
        differences = np.abs(notebook_prediction - saved_prediction)
        comparison = {
            "rows": len(candidates),
            "max_absolute_difference": float(differences.max()),
            "exact_equal": bool(np.array_equal(notebook_prediction, saved_prediction)),
        }
    write_csv(RESULTS / "saved_model_comparison.csv", [comparison])

    print("Selected model:", ns["best_model_kind"])
    print("Parameters:", params)
    print("Validation rows:", int(ns["validation_mask"].sum()), "Fall-2026 test rows:", len(test_rows))
    print("Test metrics:", rows)
    print("Ablation metrics:", ablation_rows)
    print("Shuffled-target R2:", shuffled_r2)
    print("Saved-model comparison:", comparison)
    print("Artifacts:", RESULTS)


if __name__ == "__main__":
    os.environ.setdefault("MPLBACKEND", "Agg")
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    namespace = run_notebook()
    add_metric_artifacts(namespace)
