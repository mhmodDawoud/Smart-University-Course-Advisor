"""Reusable model construction, validation search, and fitting."""

from __future__ import annotations

import gc
from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd
from sklearn import set_config
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVR

from src.evaluation.metrics import fit_diagnostic, regression_metrics


set_config(working_memory=2)
try:
    from xgboost import XGBRegressor
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBRegressor = None
    XGBOOST_AVAILABLE = False

TREE_MODELS = {"HistGradientBoosting", "XGBoost"}


def get_parameter_grid(include_xgboost: bool | None = None) -> list[tuple[str, dict]]:
    """Return the course project's fixed, regularized model search space."""
    if include_xgboost is None:
        include_xgboost = XGBOOST_AVAILABLE
    grid = [
        ("Ridge", {"alpha": 0.1}),
        ("Ridge", {"alpha": 1.0}),
        ("Ridge", {"alpha": 10.0}),
        ("KNN", {"n_neighbors": 7}),
        ("KNN", {"n_neighbors": 15}),
        ("KNN", {"n_neighbors": 25}),
        ("LinearSVR", {"C": 0.1}),
        ("LinearSVR", {"C": 0.5}),
        ("LinearSVR", {"C": 1.0}),
        ("NeuralNetwork", {"alpha": 0.001}),
        ("NeuralNetwork", {"alpha": 0.01}),
        ("NeuralNetwork", {"alpha": 0.1}),
        ("HistGradientBoosting", {"max_leaf_nodes": 7, "l2_regularization": 1.0}),
        ("HistGradientBoosting", {"max_leaf_nodes": 15, "l2_regularization": 1.0}),
        ("HistGradientBoosting", {"max_leaf_nodes": 15, "l2_regularization": 5.0}),
    ]
    if include_xgboost:
        if XGBRegressor is None:
            raise ImportError("XGBoost was requested but is not installed.")
        grid += [
            ("XGBoost", {"max_depth": 2, "reg_lambda": 2.0, "n_estimators": 100}),
            ("XGBoost", {"max_depth": 3, "reg_lambda": 2.0, "n_estimators": 120}),
            ("XGBoost", {"max_depth": 3, "reg_lambda": 10.0, "n_estimators": 120}),
        ]
    return grid


def make_scaled_preprocessor(
    numeric_features: Sequence[str],
    categorical_features: Sequence[str],
) -> ColumnTransformer:
    """Create numeric and categorical preprocessing for linear and neural models."""
    numeric_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scaler", StandardScaler()),
    ])
    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore")),
    ])
    return ColumnTransformer([
        ("numeric", numeric_pipeline, list(numeric_features)),
        ("categorical", categorical_pipeline, list(categorical_features)),
    ])


def build_model(
    name: str,
    params: dict,
    numeric_features: Sequence[str],
    categorical_features: Sequence[str],
):
    """Construct one estimator using the project's documented hyperparameters."""
    if name == "Ridge":
        estimator = Ridge(alpha=params["alpha"], solver="lsqr")
        return Pipeline([
            ("preprocess", make_scaled_preprocessor(numeric_features, categorical_features)),
            ("regressor", estimator),
        ])
    if name == "KNN":
        estimator = KNeighborsRegressor(
            n_neighbors=params["n_neighbors"],
            weights="distance",
            algorithm="brute",
            n_jobs=1,
        )
        return Pipeline([
            ("preprocess", make_scaled_preprocessor(numeric_features, categorical_features)),
            ("regressor", estimator),
        ])
    if name == "LinearSVR":
        estimator = LinearSVR(
            C=params["C"], epsilon=0.1, max_iter=5000, dual="auto", random_state=42
        )
        return Pipeline([
            ("preprocess", make_scaled_preprocessor(numeric_features, categorical_features)),
            ("regressor", estimator),
        ])
    if name == "NeuralNetwork":
        estimator = MLPRegressor(
            hidden_layer_sizes=(32,),
            activation="relu",
            alpha=params["alpha"],
            learning_rate_init=0.001,
            batch_size=256,
            max_iter=120,
            early_stopping=True,
            n_iter_no_change=10,
            random_state=42,
        )
        return Pipeline([
            ("preprocess", make_scaled_preprocessor(numeric_features, categorical_features)),
            ("regressor", estimator),
        ])
    if name == "HistGradientBoosting":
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
    if name == "XGBoost":
        if XGBRegressor is None:
            raise ImportError("XGBoost is not installed.")
        return XGBRegressor(
            objective="reg:squarederror",
            tree_method="hist",
            enable_categorical=True,
            n_estimators=params["n_estimators"],
            max_depth=params["max_depth"],
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=params["reg_lambda"],
            n_jobs=1,
            random_state=42,
            verbosity=0,
        )
    raise ValueError(f"Unknown model: {name}")


def prepare_model_input(
    name: str,
    frame: pd.DataFrame,
    features: Sequence[str],
    categorical_features: Sequence[str],
    category_vocab: dict[str, Sequence[str]],
) -> pd.DataFrame:
    """Select features and cast categories for tree estimators."""
    result = frame[list(features)].copy()
    if name in TREE_MODELS:
        for column in categorical_features:
            result[column] = pd.Categorical(
                result[column].astype("object"),
                categories=category_vocab[column],
            )
    return result


def predict_in_batches(
    estimator,
    model_name: str,
    frame: pd.DataFrame,
    model_input: Callable[[str, pd.DataFrame], pd.DataFrame],
    batch_rows: int = 32,
) -> np.ndarray:
    """Predict in small chunks for KNN to keep memory use controlled."""
    if model_name != "KNN":
        return estimator.predict(model_input(model_name, frame))
    batches = []
    for start in range(0, len(frame), batch_rows):
        batch = frame.iloc[start:start + batch_rows]
        batches.append(estimator.predict(model_input(model_name, batch)))
    return np.concatenate(batches) if batches else np.array([], dtype=float)


def knn_leave_one_out_predictions(estimator, y_true: pd.Series) -> np.ndarray:
    """Estimate KNN training error without letting each row be its own neighbor."""
    knn = estimator.named_steps["regressor"]
    distances, indices = knn.kneighbors(X=None, n_neighbors=knn.n_neighbors)
    neighbor_targets = y_true.to_numpy()[indices]
    weights = 1.0 / np.maximum(distances, 1e-12)
    return np.sum(weights * neighbor_targets, axis=1) / np.sum(weights, axis=1)


def fit_model(
    estimator,
    model_name: str,
    frame: pd.DataFrame,
    target: pd.Series,
    model_input: Callable[[str, pd.DataFrame], pd.DataFrame],
):
    """Fit an estimator after applying the model-specific input representation."""
    estimator.fit(model_input(model_name, frame), target)
    return estimator


def select_model_on_validation(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_validation: pd.DataFrame,
    y_validation: pd.Series,
    *,
    features: Sequence[str],
    numeric_features: Sequence[str],
    categorical_features: Sequence[str],
    category_vocab: dict[str, Sequence[str]],
    parameter_grid: list[tuple[str, dict]] | None = None,
) -> dict:
    """Train candidate models, score validation only, and return the best family."""
    grid = get_parameter_grid() if parameter_grid is None else parameter_grid
    input_builder = lambda name, frame: prepare_model_input(
        name, frame, features, categorical_features, category_vocab
    )
    baseline_train_mean = float(y_train.mean())
    baseline_train_prediction = np.repeat(baseline_train_mean, len(y_train))
    baseline_validation_prediction = np.repeat(baseline_train_mean, len(y_validation))
    baseline_train_metrics = regression_metrics(y_train, baseline_train_prediction)
    baseline_validation_metrics = regression_metrics(y_validation, baseline_validation_prediction)

    candidate_results = []
    best_model_by_family = {}
    for model_name, params in grid:
        candidate_model = build_model(
            model_name, params, numeric_features, categorical_features
        )
        fit_model(candidate_model, model_name, X_train, y_train, input_builder)

        if model_name == "KNN":
            train_prediction = knn_leave_one_out_predictions(candidate_model, y_train)
        else:
            train_prediction = predict_in_batches(
                candidate_model, model_name, X_train, input_builder
            )
        validation_prediction = np.clip(
            predict_in_batches(candidate_model, model_name, X_validation, input_builder),
            0,
            4,
        )
        train_metrics = regression_metrics(y_train, train_prediction)
        validation_metrics = regression_metrics(y_validation, validation_prediction)
        result = {
            "model": model_name,
            "parameters": str(params),
            "train_MAE": train_metrics["MAE"],
            "validation_MAE": validation_metrics["MAE"],
            "MAE_gap": validation_metrics["MAE"] - train_metrics["MAE"],
            "validation_RMSE": validation_metrics["RMSE"],
            "validation_R2": validation_metrics["R2"],
            "fit_diagnostic": fit_diagnostic(
                train_metrics["MAE"],
                validation_metrics["MAE"],
                baseline_train_metrics["MAE"],
                baseline_validation_metrics["MAE"],
            ),
        }
        candidate_results.append(result)
        if (
            model_name not in best_model_by_family
            or validation_metrics["MAE"] < best_model_by_family[model_name]["validation_MAE"]
        ):
            best_model_by_family[model_name] = {
                "model": candidate_model,
                "validation_MAE": validation_metrics["MAE"],
                "parameters": params,
            }
        del candidate_model, train_prediction, validation_prediction
        gc.collect()

    candidate_results.append({
        "model": "Training-mean baseline",
        "parameters": "constant mean",
        "train_MAE": baseline_train_metrics["MAE"],
        "validation_MAE": baseline_validation_metrics["MAE"],
        "MAE_gap": baseline_validation_metrics["MAE"] - baseline_train_metrics["MAE"],
        "validation_RMSE": baseline_validation_metrics["RMSE"],
        "validation_R2": baseline_validation_metrics["R2"],
        "fit_diagnostic": "Baseline",
    })
    validation_results = pd.DataFrame(candidate_results).sort_values(
        ["model", "validation_MAE"]
    )
    best_per_family = (
        validation_results.groupby("model", as_index=False).first()
        .sort_values("validation_MAE")
    )
    best_model_name = best_per_family.loc[
        best_per_family.model.ne("Training-mean baseline")
    ].iloc[0].model
    best_model = best_model_by_family.pop(best_model_name)["model"]
    return {
        "parameter_grid": grid,
        "candidate_results": candidate_results,
        "validation_results": validation_results,
        "best_per_family": best_per_family,
        "best_model_name": best_model_name,
        "best_model": best_model,
    }
