# Evaluation component

Reusable scoring and summary calculations live here.

- metrics.py reports MAE, RMSE, R-squared, within-0.5 share, and the simple fit diagnostic.
- baselines.py provides the training-mean baseline.
- gpa.py calculates credit-weighted term GPA and cumulative GPA using each course's latest attempt.

The training package calls these metrics during validation. The app and notebooks use the GPA helpers.
