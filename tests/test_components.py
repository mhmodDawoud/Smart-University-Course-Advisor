"""Fast unit tests for the shared course-advisor components."""

import unittest

import pandas as pd

from src.evaluation.gpa import calculate_cumulative_gpa, weighted_term_gpa
from src.evaluation.metrics import regression_metrics
from src.learning.features import add_point_in_time_features, semester_key
from src.optimization.scheduler import build_greedy_schedule, has_conflict
from src.search.eligibility import eligible_course_ids


class LearningFeatureTests(unittest.TestCase):
    def test_semester_order_is_academic(self):
        self.assertLess(semester_key("Fall-2023"), semester_key("Spring-2024"))
        self.assertLess(semester_key("Spring-2024"), semester_key("Fall-2024"))

    def test_history_statistics_exclude_same_term_and_future_rows(self):
        frame = pd.DataFrame([
            {"student_id": "S1", "course_id": "C1", "instructor_id": "I1", "semester": "Fall-2023", "grade_points": 4.0},
            {"student_id": "S1", "course_id": "C1", "instructor_id": "I1", "semester": "Fall-2023", "grade_points": 0.0},
            {"student_id": "S1", "course_id": "C1", "instructor_id": "I1", "semester": "Spring-2024", "grade_points": 2.0},
            {"student_id": "S1", "course_id": "C1", "instructor_id": "I1", "semester": "Fall-2024", "grade_points": 1.0},
        ])
        frame["semester_key"] = frame.semester.map(semester_key)

        features = add_point_in_time_features(frame)

        fall_2023 = features.loc[features.semester.eq("Fall-2023")]
        spring_2024 = features.loc[features.semester.eq("Spring-2024")]
        fall_2024 = features.loc[features.semester.eq("Fall-2024")]

        self.assertTrue(fall_2023.student_prior_mean.isna().all())
        self.assertTrue(fall_2023.student_prior_count.eq(0).all())
        self.assertAlmostEqual(float(spring_2024.student_prior_mean.iloc[0]), 2.0)
        self.assertEqual(int(spring_2024.student_prior_count.iloc[0]), 2)
        self.assertAlmostEqual(float(spring_2024.student_prior_pass_rate.iloc[0]), 0.5)
        self.assertAlmostEqual(float(fall_2024.student_prior_mean.iloc[0]), 2.0)
        self.assertEqual(int(fall_2024.student_prior_count.iloc[0]), 3)


class SearchTests(unittest.TestCase):
    def test_eligibility_requires_all_prerequisites_and_removes_passed_courses(self):
        sections = pd.DataFrame({
            "course_id": ["PASSED", "READY", "MISSING", "OPEN"],
            "semester": ["Spring-2027"] * 4,
        })
        history = pd.DataFrame({
            "course_id": ["PASSED", "PREREQ"],
            "grade_points": [2.0, 3.0],
        })
        prerequisites = pd.DataFrame({
            "course_id": ["READY", "MISSING", "MISSING"],
            "prerequisite_course_id": ["PREREQ", "PREREQ", "NOT_PASSED"],
        })

        eligible = set(eligible_course_ids(sections, history, prerequisites))

        self.assertEqual(eligible, {"READY", "OPEN"})
        self.assertNotIn("PASSED", eligible)
        self.assertNotIn("MISSING", eligible)


class OptimizationTests(unittest.TestCase):
    @staticmethod
    def row(section, course, day, start, end):
        return pd.Series({
            "section_id": section,
            "course_id": course,
            "days": day,
            "start_time": start,
            "end_time": end,
            "credit_hours": 2,
            "predicted_grade_points": 3.5,
            "instructor_rating": 4.0,
        })

    def test_conflict_requires_same_day_and_overlapping_times(self):
        monday = self.row("A", "A", "Mon", "10:00", "11:30")
        overlap = self.row("B", "B", "Mon", "11:00", "12:00")
        touches = self.row("C", "C", "Mon", "11:30", "12:00")
        different_day = self.row("D", "D", "Tue", "11:00", "12:00")

        self.assertTrue(has_conflict(monday, overlap))
        self.assertFalse(has_conflict(monday, touches))
        self.assertFalse(has_conflict(monday, different_day))

    def test_greedy_schedule_obeys_conflict_credit_and_time_rules(self):
        candidates = pd.DataFrame([
            self.row("A1", "A", "Mon", "10:00", "11:00"),
            self.row("B1", "B", "Mon", "10:30", "11:30"),
            self.row("C1", "C", "Tue", "09:00", "10:00"),
            self.row("D1", "D", "Wed", "10:00", "11:00"),
        ])
        preferences = pd.Series({
            "preferred_days": "Wed",
            "avoid_early_morning": True,
            "avoid_late_evening": True,
            "max_credit_hours": 4,
        })

        scored, schedule, credits = build_greedy_schedule(candidates, preferences)

        self.assertTrue(credits <= 4)
        self.assertEqual(credits, int(schedule.credit_hours.sum()))
        self.assertEqual(schedule.course_id.nunique(), len(schedule))
        self.assertTrue(schedule.start_time.astype(str).ge("10:00").all())
        self.assertTrue(schedule.end_time.astype(str).le("16:00").all())
        rows = list(schedule.itertuples(index=False))
        for index, left in enumerate(rows):
            for right in rows[index + 1:]:
                self.assertFalse(has_conflict(left, right))
        self.assertIn("rank_score", scored.columns)


class EvaluationTests(unittest.TestCase):
    def test_regression_metrics_include_tolerance_share(self):
        metrics = regression_metrics([0.0, 2.0, 4.0], [0.5, 2.0, 3.0])

        self.assertAlmostEqual(metrics["MAE"], 0.5)
        self.assertAlmostEqual(metrics["R2"], 0.84375)
        self.assertAlmostEqual(metrics["within_0_5_share"], 2 / 3)

    def test_term_and_cumulative_gpa_replace_retake_with_prediction(self):
        schedule = pd.DataFrame({
            "course_id": ["C1"],
            "credit_hours": [3],
            "predicted_grade_points": [1.0],
        })
        self.assertAlmostEqual(weighted_term_gpa(schedule), 1.0)

        history = pd.DataFrame([
            {"course_id": "C1", "semester_key": 4048, "attempt": 1, "grade_points": 2.0},
            {"course_id": "C1", "semester_key": 4049, "attempt": 2, "grade_points": 3.0},
            {"course_id": "C2", "semester_key": 4048, "attempt": 1, "grade_points": 4.0},
        ])
        courses = pd.DataFrame({
            "course_id": ["C1", "C2"],
            "credit_hours": [3, 2],
        })

        latest, current_gpa, projected_gpa = calculate_cumulative_gpa(
            history, courses, schedule
        )

        self.assertEqual(len(latest), 2)
        self.assertAlmostEqual(current_gpa, 3.4)
        self.assertAlmostEqual(projected_gpa, 2.2)


if __name__ == "__main__":
    unittest.main()
