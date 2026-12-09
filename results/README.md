# Results

Presentation-ready outputs for the Smart University Course Advisor. The full audit trail, execution logs, hashes, and detailed diagnostics remain under audit/results.

## Model evaluation

- model_metrics.csv: Fall-2026 holdout metrics for the selected model and three baselines.
- validation_results.csv: validation comparison used to select the model on Spring-2026.
- ablation_metrics.csv: effect of removing history, instructor, and categorical features.
- feature_importance.csv: permutation importance on the Fall-2026 holdout.
- error_analysis.csv and worst10_predictions.csv: subgroup errors and largest individual errors.

## Recommendation evaluation

- recommendation_checks.csv: deterministic/reload, robustness, GPA, and 50-student schedule checks.
- schedule_threshold_population_summary.csv: count of schedules affected by the documented time preference rules.
- split_counts.csv: chronological train, validation, and test row counts.
- data_quality.csv: source table sizes and missing-value totals.

These results use synthetic dataset version 3. The notebook audit was executed with the locally available Python environment; the pinned dependency installation could not be verified because PyPI DNS resolution failed, and XGBoost was unavailable. See [the full audit report](../audit/MODEL_AUDIT.md) for evidence and limitations.
