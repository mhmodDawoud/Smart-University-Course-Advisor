# Manual training records

Fill `manual_students.csv` with new, unique student IDs and profile values. Add one row per real, completed course attempt in `manual_course_attempts.csv`. Use a course ID from `data/raw/courses.csv`, semester labels such as `Spring-2025`, actual grade points from 0 to 4, and an optional instructor ID.

Run the notebook from the beginning after entering records. It validates and combines these rows in memory, rebuilds time-aware features, retrains and reevaluates the model, and saves the refreshed bundle. Original CSV files in `data/raw/` are not changed. Never use model predictions as training labels.
