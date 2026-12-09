import sqlite3
import pandas as pd
import hashlib

# Calculate hashes again to verify
files = [
    'data/raw/courses.csv',
    'data/raw/grades.csv',
    'data/raw/students.csv',
    'data/raw/instructors.csv',
    'data/raw/sections.csv',
    'data/raw/prerequisites.csv',
    'data/raw/preferences.csv',
    'data/raw/feedback_instructor.csv',
    'data/raw/attendance.csv',
    'data/raw/assessments.csv',
    'data/raw/course_activity.csv',
    'data/raw/feedback_university.csv',
    'models/course_advisor_model.joblib'
]
print("=== MD5 Hashes ===")
for f in files:
    h = hashlib.md5(open(f,'rb').read()).hexdigest()
    print(f'{f}: {h}')

# Load all CSVs and check against DATA_SCHEMA.md
print("\n=== Loading all CSV files ===")
tables = {}
for f in files[:-1]:  # exclude model
    name = f.split('/')[-1].replace('.csv', '')
    tables[name] = pd.read_csv(f)
    print(f'{name}: {len(tables[name])} rows, {len(tables[name].columns)} cols')

# Check data/schema.sql with SQLite
print("\n=== Loading into SQLite with schema.sql ===")
conn = sqlite3.connect(':memory:')
conn.execute('PRAGMA foreign_keys = ON;')

# Read and execute schema
with open('data/schema.sql', 'r') as f:
    schema = f.read()

# Execute schema statements
for stmt in schema.split(';'):
    stmt = stmt.strip()
    if stmt and not stmt.startswith('--'):
        try:
            conn.execute(stmt)
        except Exception as e:
            print(f'Schema error: {e}')

# Insert data in order (parents first)
order = ['instructors', 'courses', 'prerequisites', 'students', 'preferences',
         'sections', 'grades', 'course_activity', 'assessments', 'attendance',
         'feedback_instructor', 'feedback_university']

for name in order:
    if name in tables:
        df = tables[name].copy()
        # Clean for SQLite
        for col in df.columns:
            if df[col].dtype == 'object':
                df[col] = df[col].astype(str).replace('nan', None)
        # Insert
        cols = ','.join(df.columns)
        placeholders = ','.join(['?'] * len(df.columns))
        sql = f'INSERT INTO {name} ({cols}) VALUES ({placeholders})'
        try:
            conn.executemany(sql, df.values.tolist())
            print(f'Inserted {name}: {len(df)} rows')
        except Exception as e:
            print(f'Insert error {name}: {e}')

# Check foreign keys
print("\n=== Foreign key check ===")
cursor = conn.execute('PRAGMA foreign_key_check;')
violations = cursor.fetchall()
if violations:
    for v in violations:
        print(f'FK VIOLATION: {v}')
else:
    print('No foreign key violations!')

# Check key constraints
print("\n=== Key checks ===")
for name in order:
    if name in tables:
        df = tables[name]
        # Check primary key uniqueness
        pk_map = {
            'instructors': ['instructor_id'],
            'courses': ['course_id'],
            'prerequisites': ['course_id', 'prerequisite_course_id'],
            'students': ['student_id'],
            'preferences': ['student_id'],
            'sections': ['section_id'],
            'grades': ['enrollment_id'],
            'course_activity': ['enrollment_id'],
            'assessments': ['enrollment_id', 'assessment_type', 'item_no'],
            'attendance': ['enrollment_id', 'session_no'],
            'feedback_instructor': ['feedback_id'],
            'feedback_university': ['feedback_id'],
        }
        if name in pk_map:
            pk = pk_map[name]
            dupes = df.duplicated(subset=pk).sum()
            missing = df[pk].isna().any(axis=1).sum()
            print(f'{name}: PK duplicates={dupes}, missing={missing}')

# Data range checks
print("\n=== Data range checks ===")
# grades: grade_points 0-4
if 'grades' in tables:
    gp = tables['grades']['grade_points']
    print(f"grade_points: min={gp.min()}, max={gp.max()}, out_of_range={((gp < 0) | (gp > 4)).sum()}")
    # score 0-100
    sc = tables['grades']['score']
    print(f"score: min={sc.min()}, max={sc.max()}, out_of_range={((sc < 0) | (sc > 100)).sum()}")

# feedback_instructor: rating 1-5
if 'feedback_instructor' in tables:
    ir = tables['feedback_instructor']['instructor_rating']
    print(f"instructor_rating: min={ir.min()}, max={ir.max()}, out_of_range={((ir < 1) | (ir > 5)).sum()}")

# students: gpa_so_far
if 'students' in tables:
    gpa = tables['students']['gpa_so_far']
    print(f"gpa_so_far: min={gpa.min()}, max={gpa.max()}, missing={gpa.isna().sum()}")

# courses: credit_hours 2 or 3, level 1-4
if 'courses' in tables:
    ch = tables['courses']['credit_hours']
    print(f"credit_hours: values={ch.unique()}, out_of_range={~ch.isin([2,3]).sum()}")
    lvl = tables['courses']['level']
    print(f"level: min={lvl.min()}, max={lvl.max()}, out_of_range={((lvl < 1) | (lvl > 4)).sum()}")

# preferences: avoid_early_morning, avoid_late_evening 0/1
if 'preferences' in tables:
    for col in ['avoid_early_morning', 'avoid_late_evening']:
        vals = tables['preferences'][col].unique()
        print(f"{col}: unique={vals}")

# sections: capacity
if 'sections' in tables:
    cap = tables['sections']['capacity']
    print(f"capacity: min={cap.min()}, max={cap.max()}")

# grades: attempt >= 1
if 'grades' in tables:
    att = tables['grades']['attempt']
    print(f"attempt: min={att.min()}, max={att.max()}, invalid={(att < 1).sum()}")

# attendance: status
if 'attendance' in tables:
    print(f"attendance status values: {tables['attendance']['status'].unique()}")

# assessments: assessment_type
if 'assessments' in tables:
    print(f"assessment_type values: {tables['assessments']['assessment_type'].unique()}")

print("\n=== Done ===")
