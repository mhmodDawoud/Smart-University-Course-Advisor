"""Simple baselines for grade-prediction evaluation."""

from __future__ import annotations

import numpy as np


def mean_baseline_predictions(training_target, row_count: int) -> np.ndarray:
    """Predict the training target mean for each evaluation row."""
    value = float(training_target.mean())
    return np.repeat(value, row_count)
