"""Student grade prediction and feature engineering."""

from .features import (
    CATEGORICAL_FEATURES,
    COURSE_COLUMNS,
    FEATURES,
    HISTORY_FEATURES,
    NUMERIC_FEATURES,
    TARGET,
    add_point_in_time_features,
    build_candidate_features,
    build_model_frame,
    semester_key,
)
from .inference import load_model_bundle, predict_grade_points
