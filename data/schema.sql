-- =====================================================================================
-- Smart University Course Advisor : relational schema (SQLite)
-- One table per CSV file in data/raw/. Every table has a PRIMARY KEY, and every link between
-- tables is a FOREIGN KEY, so you can JOIN tables safely.
-- Booleans are stored as 0/1. Load the CSVs with foreign keys ON:  PRAGMA foreign_keys = ON;
-- Load order = the order below (parents first, children after).
-- =====================================================================================
PRAGMA foreign_keys = ON;

-- ---------- reference tables ---------------------------------------------------------
CREATE TABLE instructors (
    instructor_id     TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    department        TEXT NOT NULL,
    years_experience  INTEGER NOT NULL CHECK (years_experience >= 0)
);

CREATE TABLE courses (
    course_id            TEXT PRIMARY KEY,
    name                 TEXT NOT NULL,
    credit_hours         INTEGER NOT NULL CHECK (credit_hours IN (2, 3)),
    level                INTEGER NOT NULL CHECK (level BETWEEN 1 AND 4),
    department           TEXT NOT NULL,
    semester_offered     TEXT NOT NULL CHECK (semester_offered IN ('Fall', 'Spring', 'Both')),
    course_type          TEXT NOT NULL CHECK (course_type IN ('core', 'elective')),
    weight_assignments   REAL NOT NULL,
    weight_quizzes       REAL NOT NULL,
    weight_midterm       REAL NOT NULL,
    weight_final_exam    REAL NOT NULL
);

CREATE TABLE prerequisites (
    course_id               TEXT NOT NULL REFERENCES courses(course_id),
    prerequisite_course_id  TEXT NOT NULL REFERENCES courses(course_id),
    PRIMARY KEY (course_id, prerequisite_course_id)
);

CREATE TABLE students (
    student_id              TEXT PRIMARY KEY,
    admission_year          INTEGER NOT NULL,
    current_level           INTEGER NOT NULL CHECK (current_level BETWEEN 1 AND 4),
    semesters_completed     INTEGER NOT NULL,
    high_school_score       REAL,
    study_hours_per_week    INTEGER,
    gpa_so_far              REAL,           -- includes ALL terms up to Fall-2026: do not use it to predict those terms (leakage)
    completed_credit_hours  INTEGER
);

CREATE TABLE preferences (
    student_id           TEXT PRIMARY KEY REFERENCES students(student_id),
    min_credit_hours     INTEGER NOT NULL,
    max_credit_hours     INTEGER NOT NULL,
    preferred_days       TEXT NOT NULL,     -- e.g. 'Sun;Mon;Wed'
    avoid_early_morning  INTEGER NOT NULL CHECK (avoid_early_morning IN (0, 1)),
    avoid_late_evening   INTEGER NOT NULL CHECK (avoid_late_evening IN (0, 1))
);

CREATE TABLE sections (                      -- timetable of the target semester (Spring-2027)
    section_id     TEXT PRIMARY KEY,
    course_id      TEXT NOT NULL REFERENCES courses(course_id),
    semester       TEXT NOT NULL,
    instructor_id  TEXT NOT NULL REFERENCES instructors(instructor_id),
    days           TEXT NOT NULL,           -- e.g. 'Sun;Tue'
    start_time     TEXT NOT NULL,
    end_time       TEXT NOT NULL,
    room           TEXT NOT NULL,
    capacity       INTEGER NOT NULL
);

-- ---------- history: one row per course attempt (the center of the schema) -----------
CREATE TABLE grades (
    enrollment_id  TEXT PRIMARY KEY,
    student_id     TEXT NOT NULL REFERENCES students(student_id),
    course_id      TEXT NOT NULL REFERENCES courses(course_id),
    semester       TEXT NOT NULL,
    attempt        INTEGER NOT NULL CHECK (attempt >= 1),
    score          REAL NOT NULL,
    grade_points   REAL NOT NULL CHECK (grade_points BETWEEN 0 AND 4),
    letter_grade   TEXT NOT NULL,
    instructor_id  TEXT NOT NULL REFERENCES instructors(instructor_id),
    term_credits   INTEGER NOT NULL,
    fail_reason    TEXT NOT NULL CHECK (fail_reason IN ('none', 'absence')),
    UNIQUE (student_id, course_id, attempt)
);

CREATE TABLE course_activity (               -- 1 row per enrollment (summary of the term)
    enrollment_id               TEXT PRIMARY KEY REFERENCES grades(enrollment_id),
    attendance_rate             REAL,
    attendance_rate_wk6         REAL,
    assignments_submitted_ratio REAL,
    assign_avg                  REAL,
    assign_avg_wk6              REAL,
    avg_days_late               REAL,
    quiz_avg                    REAL,
    quiz1_score                 REAL,
    midterm_score               REAL,
    lms_logins                  REAL,        -- about 4% missing
    forum_posts                 REAL,        -- about 4% missing
    final_exam_score            REAL
);

CREATE TABLE assessments (                   -- 8 rows per enrollment: 4 assignments, 3 quizzes, 1 midterm
    enrollment_id    TEXT NOT NULL REFERENCES grades(enrollment_id),
    assessment_type  TEXT NOT NULL CHECK (assessment_type IN ('assignment', 'quiz', 'midterm')),
    item_no          INTEGER NOT NULL,
    week             INTEGER NOT NULL CHECK (week BETWEEN 1 AND 15),
    score_pct        REAL NOT NULL,
    submitted        INTEGER NOT NULL CHECK (submitted IN (0, 1)),
    days_late        INTEGER,
    PRIMARY KEY (enrollment_id, assessment_type, item_no)
);

CREATE TABLE attendance (                    -- 1 row per student, per course, per class session
    enrollment_id  TEXT NOT NULL REFERENCES grades(enrollment_id),
    session_no     INTEGER NOT NULL,
    week           INTEGER NOT NULL CHECK (week BETWEEN 1 AND 14),
    status         TEXT NOT NULL CHECK (status IN ('present', 'late', 'absent')),   -- present and late count as attended
    PRIMARY KEY (enrollment_id, session_no)
);

-- ---------- feedback ----------------------------------------------------------------
CREATE TABLE feedback_instructor (           -- end-of-course evaluation; about 79% of enrollments have one
    feedback_id                 TEXT PRIMARY KEY,
    enrollment_id               TEXT NOT NULL UNIQUE REFERENCES grades(enrollment_id),
    student_id                  TEXT NOT NULL REFERENCES students(student_id),
    course_id                   TEXT NOT NULL REFERENCES courses(course_id),
    instructor_id               TEXT NOT NULL REFERENCES instructors(instructor_id),
    semester                    TEXT NOT NULL,
    instructor_rating           INTEGER NOT NULL CHECK (instructor_rating BETWEEN 1 AND 5),
    teaching_clarity            INTEGER NOT NULL CHECK (teaching_clarity BETWEEN 1 AND 5),
    support_availability        INTEGER NOT NULL CHECK (support_availability BETWEEN 1 AND 5),
    grading_fairness            INTEGER NOT NULL CHECK (grading_fairness BETWEEN 1 AND 5),
    course_rating               INTEGER NOT NULL CHECK (course_rating BETWEEN 1 AND 5),
    perceived_difficulty        INTEGER NOT NULL CHECK (perceived_difficulty BETWEEN 1 AND 5),   -- 1 easy, 5 very hard
    would_recommend_instructor  INTEGER NOT NULL CHECK (would_recommend_instructor IN (0, 1)),
    comment                     TEXT,        -- empty in about 25% of rows
    sentiment                   TEXT NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative'))
);

CREATE TABLE feedback_university (           -- student's opinion about the university, per term; about 50% respond
    feedback_id                 TEXT PRIMARY KEY,
    student_id                  TEXT NOT NULL REFERENCES students(student_id),
    semester                    TEXT NOT NULL,
    facilities_rating           INTEGER NOT NULL CHECK (facilities_rating BETWEEN 1 AND 5),
    advising_rating             INTEGER NOT NULL CHECK (advising_rating BETWEEN 1 AND 5),
    registration_system_rating  INTEGER NOT NULL CHECK (registration_system_rating BETWEEN 1 AND 5),
    overall_satisfaction        INTEGER NOT NULL CHECK (overall_satisfaction BETWEEN 1 AND 5),
    comment                     TEXT,
    sentiment                   TEXT NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    UNIQUE (student_id, semester)
);

-- ---------- indexes on the foreign keys (faster JOINs) --------------------------------
CREATE INDEX ix_grades_student        ON grades(student_id);
CREATE INDEX ix_grades_course         ON grades(course_id);
CREATE INDEX ix_grades_instructor     ON grades(instructor_id);
CREATE INDEX ix_sections_course       ON sections(course_id);
CREATE INDEX ix_sections_instructor   ON sections(instructor_id);
CREATE INDEX ix_fbi_student           ON feedback_instructor(student_id);
CREATE INDEX ix_fbi_instructor        ON feedback_instructor(instructor_id);
CREATE INDEX ix_fbi_course            ON feedback_instructor(course_id);
CREATE INDEX ix_fbu_student           ON feedback_university(student_id);

-- ---------- ready-made views: easy to read (use them like tables) ---------------------
CREATE VIEW v_enrollment_overview AS          -- everything about one course attempt in one row
SELECT g.enrollment_id, g.student_id, g.course_id, c.name AS course_name, g.semester, g.attempt,
       g.score, g.grade_points, g.letter_grade, g.instructor_id, i.name AS instructor_name,
       a.attendance_rate, a.assign_avg, a.quiz_avg, a.midterm_score, a.final_exam_score,
       f.instructor_rating
FROM grades g
JOIN courses c            ON c.course_id = g.course_id
JOIN instructors i        ON i.instructor_id = g.instructor_id
LEFT JOIN course_activity a      ON a.enrollment_id = g.enrollment_id
LEFT JOIN feedback_instructor f  ON f.enrollment_id = g.enrollment_id;

CREATE VIEW v_enrollment_attendance AS         -- attendance computed from the session rows
SELECT enrollment_id,
       COUNT(*) AS sessions_total,
       SUM(status IN ('present', 'late')) AS sessions_attended,
       ROUND(1.0 * SUM(status IN ('present', 'late')) / COUNT(*), 3) AS attendance_rate
FROM attendance GROUP BY enrollment_id;

CREATE VIEW v_instructor_rating_summary AS     -- how students rate each instructor overall
SELECT instructor_id, COUNT(*) AS n_ratings,
       ROUND(AVG(instructor_rating), 2) AS avg_rating,
       ROUND(AVG(would_recommend_instructor), 2) AS share_recommend
FROM feedback_instructor GROUP BY instructor_id;

CREATE VIEW v_student_instructor_pref AS       -- what EACH student thinks of EACH instructor he/she had
SELECT student_id, instructor_id, COUNT(*) AS n_ratings, ROUND(AVG(instructor_rating), 2) AS avg_rating
FROM feedback_instructor GROUP BY student_id, instructor_id;
