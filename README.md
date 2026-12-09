# Smart University Course Advisor

> An intelligent course-registration assistant that recommends eligible courses, builds a recommended
> conflict-free timetable, and predicts student performance.
> Artificial Intelligence course project (group of 10).

---

## 1. Overview

Every semester a student must choose courses that (a) they are eligible to take (prerequisites),
(b) do not clash in time, (c) respect a credit-hour limit, and (d) fit their abilities and preferences.
Doing this by hand is slow and error-prone.

**Smart University Course Advisor** automates it with three AI components working together:

| Required component | What it does in this project |
|---|---|
| **Searching** | Finds courses offered this term that are not passed and have all prerequisites passed. |
| **Learning** | Predicts student performance from historical academic data. |
| **Optimization** | Greedily builds a conflict-free schedule from predicted grades and student preferences. |

**Expected outcomes:** eligible course recommendations, optimized schedules, and predicted academic performance.

## 2. How it works (pipeline)

```mermaid
flowchart LR
    A[Student record and preferences] --> B[Search: valid course combinations]
    C[Course catalog, prerequisites, timetable] --> B
    D[Historical academic data] --> E[Learning: predicted performance]
    A --> E
    B --> F[Optimization: recommended conflict-free schedule]
    E --> F
    F --> G[Recommended schedule and predicted grades]
```

1. **Search** filters this term's sections to courses the student may take and checks prerequisites.
2. **Learning** estimates how well the student is likely to do in each candidate course.
3. **Optimization** ranks sections and greedily selects a schedule under conflict and maximum-credit constraints. It does not guarantee a globally best schedule or the minimum credit target.
4. The **app** shows the recommended schedule and the predicted performance.

> The exact algorithms (for example CSP/backtracking, a regression or classification model, a genetic
> algorithm) are decided by the team and documented in `docs/`.

## Results: Fall-2026 holdout

The project data is synthetic. On the 7,208-row Fall-2026 holdout, HistGradientBoosting achieved MAE 0.5675 and R-squared 0.4139. It reduced MAE by about 9.5% versus the student's point-in-time past-average baseline.

| Method | MAE | RMSE | R-squared | Within 0.5 grade points |
|---|---:|---:|---:|---:|
| HistGradientBoosting | 0.5675 | 0.7154 | 0.4139 | 51.72% |
| Training mean | 0.7595 | 0.9351 | -0.0013 | 39.10% |
| Course prior mean | 0.7412 | 0.9159 | 0.0395 | 40.26% |
| Student past mean | 0.6269 | 0.7910 | 0.2836 | 48.49% |

The selected model and baselines are in results/model_metrics.csv. Validation, ablation, feature-importance, and error-analysis tables are also in results/. The XGBoost family was not evaluated in the local run because XGBoost was unavailable.

## 3. Repository structure

Core Python code is grouped by the course component it implements:

- src/learning: point-in-time features, model training, validation, and prediction.
- src/search: course eligibility and prerequisite checks.
- src/optimization: section scoring and conflict-aware greedy scheduling.
- src/evaluation: model metrics, baselines, and GPA calculations.
- src/app: Streamlit UI and orchestration across the core components.
- notebooks: teaching walkthroughs that use the shared Python modules.
- data, models, results, docs: project inputs, saved model, outputs, and documentation.

See src/README.md for the module map and each component README for its files.

## 4. Getting started

Install the pinned dependencies from the project root:

```powershell
python -m pip install -r requirements.txt
```

Open `notebooks/course_advisor_ml.ipynb` and run it through **Save the model for the local app**. This records the Fall-2026 holdout score, refits the selected model on all records before the configured recommendation term, and saves `models/course_advisor_model.joblib`.

Then launch the local app:

```powershell
python -m streamlit run src/app/streamlit_app.py
```

The app reads CSV files from `data/raw/` and displays a conflict-free schedule, predicted course grade points, instructor feedback ratings, predicted term GPA, and projected cumulative GPA. It runs locally and does not send data to a cloud service.

Team workflow (branches, pull requests, reviews): see [`docs/TEAM_WORKFLOW.md`](docs/TEAM_WORKFLOW.md).

## 5. Course requirements covered

- Group of 7-10 students (we are 10).
- The project contains **Searching, Learning and Optimization**.
- Deliverables on discussion day: **a working project** and **a presentation**.
- Grading (20 marks): Presentation (5), Code running + Results and conclusion + Challenges and
  proposed solutions (10 in total), Questions and discussion, individual (5).
- Bonus marks may be granted for technical complexity and creativity.

## 6. Team members

| # | Name | Role / module | Contribution notes |
|---|---|---|---|
| 1 | Ahmed Ayman | _TBD_ | _TBD_ |
| 2 | Ahmed Taha | _TBD_ | _TBD_ |
| 3 | Ebrahem Mahmoud | _TBD_ | _TBD_ |
| 4 | Oday Emad Eldin | _TBD_ | _TBD_ |
| 5 | Adham Mohamed | _TBD_ | _TBD_ |
| 6 | Hassan Ibrahim | _TBD_ | _TBD_ |
| 7 | Abdalrahman Mohamed Talaat | _TBD_ | _TBD_ |
| 8 | Mahmoud Dawood Abdelhamed | _TBD_ | _TBD_ |
| 9 | Emad Ahmoud | _TBD_ | _TBD_ |
| 10 | Zeyad Mahoud | _TBD_ | _TBD_ |

## 7. Project status

- [ ] Data schema agreed ([`docs/DATA_SCHEMA.md`](docs/DATA_SCHEMA.md))
- [ ] Data collected / generated and cleaned
- [ ] Searching component
- [ ] Learning component
- [ ] Optimization component
- [ ] Components integrated
- [ ] Evaluation and baselines
- [ ] App / demo
- [ ] Report and presentation
