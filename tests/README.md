# tests/

Fast unit tests for the shared project components live in test_components.py. They use the Python standard library unittest runner and cover point-in-time history, eligibility, schedule conflicts and limits, regression metrics, and GPA calculations.

Run them from the repository root:

python -m unittest discover -s tests -v

The broader model audit suite is separate under audit/tests and uses pytest. It covers model metrics and baselines, robustness, saved-model parity, and 50-student recommendation checks.
