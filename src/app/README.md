# Local Streamlit app

The local app loads the saved model from `models/course_advisor_model.joblib` and the original CSV tables from `data/raw/`.

## Run it

From the project root, install the pinned dependencies and run:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run src/app/streamlit_app.py
```

Before the first launch, run the notebook through **Save the model for the local app**. That cell refits the selected model using records before the target semester and stores the model bundle. The bundle is intentionally included in version control for this small course project; do not commit student data or other sensitive information.

The app lets a user select an existing student or enter a new student's profile and previous course attempts. New-student history accepts catalog courses, semesters, and grade points; only attempts before the target semester contribute to model features and GPA calculations. The app also collects schedule preferences and displays eligible sections, predicted grade points, instructor feedback ratings, a conflict-free schedule, predicted term GPA, and projected cumulative GPA. It runs locally and does not publish data or predictions to an external service.
