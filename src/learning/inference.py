"""Model bundle loading and inference for course grade predictions."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[2]
MODEL_PATH = PROJECT_DIR / "models" / "course_advisor_model.joblib"


def load_model_bundle(model_path: str | Path | None = None) -> dict:
    """Load the versioned model bundle from the project models directory."""
    path = Path(model_path) if model_path is not None else MODEL_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"Saved model is missing: {path}. Run the training notebook's save-model step first."
        )
    return joblib.load(path)


def prepare_inference_frame(candidates: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    """Select bundle features and apply the stored categorical vocabulary."""
    model_input = candidates[list(bundle["features"])].copy()
    for column in bundle["cat_features"]:
        model_input[column] = pd.Categorical(
            model_input[column].astype("object"),
            categories=bundle["category_vocab"][column],
        )
    return model_input


def predict_grade_points(candidates: pd.DataFrame, bundle: dict) -> np.ndarray:
    """Predict candidate grades and keep outputs on the documented 0–4 scale."""
    model_input = prepare_inference_frame(candidates, bundle)
    return np.clip(bundle["model"].predict(model_input), 0, 4)
