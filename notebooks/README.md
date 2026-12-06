# Notebooks

Run the project notebooks in this order:

1. `01_data_exploration_preprocessing.ipynb` — inspect and clean in-memory copies of the source data.
2. `02_model_training_evaluation.ipynb` — build historical features, compare/tune models, evaluate the time-based holdout, and save `models/course_advisor_model.joblib`. It also reads optional observed student outcomes from `notebooks/manual_training/`.
3. `03_course_recommendations.ipynb` — load the saved model and generate the schedule, instructor ranking, and GPA projections.

Each notebook includes its own required setup and data-loading cells to avoid reliance on another notebook's live kernel. The original `course_advisor_ml.ipynb` remains unchanged as the complete workflow reference. The split notebooks preserve the original section code; the recommendation notebook adds a small model-loading cell so it can run in a fresh kernel.
