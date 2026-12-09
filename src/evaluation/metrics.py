"""Regression metrics used to evaluate grade predictions."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def regression_metrics(y_true, y_pred) -> dict[str, float]:
    """Return standard grade-prediction metrics, including tolerance accuracy."""
    truth = np.asarray(y_true)
    prediction = np.asarray(y_pred)
    errors = np.abs(truth - prediction)
    return {
        "MAE": float(mean_absolute_error(truth, prediction)),
        "RMSE": float(mean_squared_error(truth, prediction) ** 0.5),
        "R2": float(r2_score(truth, prediction)),
        "within_0_5_share": float(np.mean(errors <= 0.5)),
    }


def fit_diagnostic(
    train_mae: float,
    validation_mae: float,
    baseline_train_mae: float,
    baseline_validation_mae: float,
) -> str:
    """Apply the project's simple underfit/overfit diagnostic."""
    gap = validation_mae - train_mae
    if train_mae > baseline_train_mae and validation_mae > baseline_validation_mae:
        return "Possible underfitting"
    if gap > 0.10:
        return "Possible overfitting"
    return "No large generalization gap"
