# Local Streamlit app

The local app loads the saved model from `models/course_advisor_model.joblib` and the original CSV tables from `data/raw/`.

## Run it

From the project root, install the pinned dependencies and run:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run src/app/streamlit_app.py
```

Before the first launch, run the notebook through **Save the model for the local app**. That cell refits the selected model using records before the target semester and stores the model bundle. The bundle is intentionally included in version control for this small course project; do not commit student data or other sensitive information.

The app has sidebar pages for the overview, existing-student course planner, new-student predictions, and statistics/trends. The statistics page includes grade distribution, term trends, course performance, and instructor feedback graphs with semester and department filters. Animated hero banners use a brief, reduced-motion-aware CSS transition. The app reads a selected existing student or a manually entered profile and previous attempts; only historical attempts before the target term contribute to features and GPA. It runs locally and does not publish data or predictions to an external service.
