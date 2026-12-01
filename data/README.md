# data/

Synthetic dataset (**version 3**) for the Smart University Course Advisor. It is **fake but realistic**: no real student,
instructor or course information is used. State clearly in the report that the data is synthetic.

```
data/
├── raw/          # the 12 CSV files below
├── schema.sql    # relational schema (primary keys, foreign keys, views) for SQLite
└── processed/    # outputs of your own cleaning / feature scripts
```

## What changed in v3
The 9 files of v2 are **unchanged** (byte-identical). New:
1. **`attendance.csv`:** attendance of **each student, in each course, in each class session** (before, only a summary rate per course existed).
2. **`feedback_instructor.csv`:** the student's evaluation of the **instructor** (and of the course) after finishing a course, with ratings, a text comment and a sentiment label.
3. **`feedback_university.csv`:** the student's opinion about the **university** (facilities, advising, registration system) per term.
4. **`schema.sql`:** every table has a **primary key** and every link is a **foreign key**, plus ready-made **views**, so tables are easy to read and to join. The schema was tested by loading all files into SQLite with foreign keys enforced (no violations).

## Files in `raw/`

| File | Rows | Primary key | What it contains |
|---|---|---|---|
| `instructors.csv` | 20 | `instructor_id` | Instructors (anonymous) with years of experience |
| `courses.csv` | 52 | `course_id` | Course catalog + grading scheme weights |
| `prerequisites.csv` | 53 | `course_id` + `prerequisite_course_id` | Which course must be passed before another one |
| `students.csv` | 1,400 | `student_id` | One row per student (4 admission years) |
| `preferences.csv` | 1,400 | `student_id` | Scheduling preferences for Spring-2027 |
| `sections.csv` | 70 | `section_id` | Timetable of the **target semester, Spring-2027** |
| `grades.csv` | 27,269 | `enrollment_id` | **One row per course attempt** (final result) |
| `course_activity.csv` | 27,269 | `enrollment_id` | Summary of attendance, assignments, quizzes, midterm, LMS (1 row per attempt) |
| `assessments.csv` | 218,152 | `enrollment_id` + `assessment_type` + `item_no` | Every assignment, quiz and midterm score (8 per attempt) |
| `attendance.csv` | 668,542 | `enrollment_id` + `session_no` | **Every class session of every attempt**: present, late or absent |
| `feedback_instructor.csv` | 21,548 | `feedback_id` | Student's rating of the instructor and course (about 79% of attempts) |
| `feedback_university.csv` | 2,597 | `feedback_id` | Student's rating of the university per term (about 50% of terms) |

Total size about 27 MB. `attendance.csv` and `assessments.csv` are too big for Excel to be comfortable: use pandas or SQL.

## How the tables are linked
The center of everything is **`enrollment_id`** (one student taking one course in one term, one attempt).

```
students ─┬─ preferences            (1 to 1)
          ├─ grades ─┬─ course_activity          (1 to 1)
          │          ├─ assessments              (1 to 8)
          │          ├─ attendance               (1 to 14 or 28 sessions)
          │          └─ feedback_instructor      (0 or 1)
          └─ feedback_university                 (0 or 1 per term)
courses ── grades, sections, prerequisites       instructors ── grades, sections, feedback_instructor
```
The full diagram and the list of keys are in [`../docs/DATA_SCHEMA.md`](../docs/DATA_SCHEMA.md); the SQL is in [`schema.sql`](schema.sql).

## How feedback is used in the project
- **Personalized schedules:** the advisor can prefer instructors the student rated well in the past. Views in `schema.sql`:
  `v_student_instructor_pref` (what each student thinks of each instructor) and `v_instructor_rating_summary` (overall rating per instructor).
  Sections in `sections.csv` have an `instructor_id`, so a schedule can include "the doctor you rated highly".
- **Feature for the Learning model:** the instructor's average rating (computed from earlier terms) can help predict grades.
- **Feedback analysis (NLP):** `comment` + `sentiment` allow a sentiment classifier and a list of recurring complaints.
- **Website:** a feedback form can write new rows to these tables.

## The story behind the data
- The advisor plans **Spring-2027**. History is complete through Fall-2026.
- Four cohorts; `current_level` is the level they enter in Spring-2027: 2023 (280 students, level 4), 2024 (340, level 3), 2025 (400, level 2), 2026 (380, level 1).
- Students register term by term following the curriculum, only after passing prerequisites. Some fail and retake (449 retake attempts).
- A course is **eligible** in Spring-2027 when it has sections, the student has not passed it, and all its prerequisites are passed.
  A student has about 10 eligible courses on average.

## How a course grade is built
4 assignments (weeks 3, 6, 9, 12), 3 quizzes (weeks 4, 8, 11), 1 midterm (week 8) and a final exam. `score` is the weighted sum using the per-course
`weight_*` columns. Late assignments lose 10% per day (max 50%); a missing assignment counts as 0. **Absence rule:** attendance below 60% caps the score
at 55 and gives an F (`fail_reason = absence`). `grade_points` and `letter_grade` come from the scale below; a course is **passed** when `grade_points >= 1.0`.

| Score | Letter | Grade points |
|---|---|---|
| 93-100 | A | 4.0 |
| 90-92 | A- | 3.7 |
| 87-89 | B+ | 3.3 |
| 83-86 | B | 3.0 |
| 80-82 | B- | 2.7 |
| 77-79 | C+ | 2.3 |
| 73-76 | C | 2.0 |
| 70-72 | C- | 1.7 |
| 67-69 | D+ | 1.3 |
| 60-66 | D | 1.0 |
| below 60 | F | 0.0 |

## Attendance in detail
- One row per class session: a 3-credit course has 28 sessions (2 per week, 14 weeks), a 2-credit course has 14.
- `status` is `present`, `late` or `absent`. **Present and late count as attended.**
- `attendance_rate` and `attendance_rate_wk6` in `course_activity.csv` are exactly what you get by aggregating this table
  (checked); view `v_enrollment_attendance` does it in SQL. Use the session table for patterns (trend, streaks of absence, last weeks).

## When is each piece of information known? (very important)
Using information that is not yet available is **data leakage**.

| Information | At registration | At week 6 | End of the term |
|---|---|---|---|
| Past grades, past behaviour and past feedback (earlier terms) | yes | yes | yes |
| Student background (`high_school_score`, `study_hours_per_week`) | yes | yes | yes |
| Course info, instructor, instructor's average rating from earlier terms | yes | yes | yes |
| Attendance sessions, assignments and quizzes of **this** course | no | weeks 1-6 only (`*_wk6`, `week <= 6`) | yes |
| Midterm, final exam, `score`, `grade_points` of **this** course | no | no | yes |
| `feedback_instructor` of **this** attempt | no | no | only after the term |
| `gpa_so_far` in `students.csv` | **leaks** for any term up to Fall-2026 (it contains them) | | |

## Modelling tasks
- **Task A: registration advisor.** Predict `grade_points` for a course not taken yet, from information known before the term.
- **Task B: early warning at week 6.** Predict the final `grade_points` or "at risk" (`grade_points < 2.0`) using the first 6 weeks of the same course.
- **Task C: instructor preference.** Predict the rating a student would give an instructor he has not had, from his past ratings and the instructor's summary.
- **Task D: feedback analysis.** Classify `sentiment` from `comment`; find recurring complaints.
- **Feature ideas:** attendance trend between early and late weeks, longest absence streak, share of late arrivals, assignment lateness, instructor average rating,
  the student's average rating of instructors, workload (`term_credits`), engagement drop between terms.

## How the feedback was generated (for the report)
A simulation. A rating depends on the instructor's hidden "likeability" (partly related to how he affects grades), the student's own harshness or leniency,
a **stable personal taste for each student-instructor pair**, and the student's grade (better grades, slightly better ratings), plus noise. Students with good
attendance answer more often. Comments are built from sentence templates that match the sub-ratings, so **sentiment analysis will be easier than on real text**;
say so in the report. About 25% of instructor feedback rows have no comment.

## Data quality notes (on purpose)
- `lms_logins` and `forum_posts` are missing together in about 4% of rows.
- Feedback is optional: attempts without a `feedback_instructor` row are normal (about 21%).
- `fail_reason` is `none` or `absence`. In `assessments.csv` a not-submitted assignment has `submitted = False`, `score_pct = 0` and an empty `days_late`.
- Known limitation: assessment scores are percentages (0-100) with averages around 78-80%, a bit higher than in many real courses.

## Checks already done
- All 12 tables loaded into SQLite with the schema: **no foreign key violations**, integrity check OK.
- `attendance.csv` aggregates match `course_activity.csv`; `score` can be recomputed from the components and weights.
- Feedback rows always match their enrollment (same student, course, instructor, term).
- No student took a course before passing its prerequisites; no instructor or room double-booked in `sections.csv`.

## Tips
- Build features only from **earlier terms** when predicting a course, and split by time (train on older terms, test on Fall-2026).
- Compare against simple baselines before trusting a model.
- Do not commit the SQLite file (about 60 MB); commit `schema.sql` and a script that builds it from the CSVs.
- Quick peek (Python):
  ```python
  import pandas as pd
  grades = pd.read_csv("data/raw/grades.csv")
  print(grades.head())
  ```
