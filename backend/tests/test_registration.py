import unittest
from unittest.mock import patch
from backend.core import ApiError

from backend.eligibility import _registration_policy_allows
from backend.routes.evaluator import _has_evaluator_target_access


class RegistrationProfileTests(unittest.TestCase):
    def test_office_access_uses_selected_roles_without_membership(self):
        office = {
            "id": 14,
            "target_type": "office",
            "active": 1,
            "evaluator_roles": "teaching_faculty,director",
        }
        with patch("backend.routes.evaluator.fetch_one") as fetch, patch(
            "backend.routes.evaluator.fetch_all", return_value=[]
        ):
            for role in ("teaching_faculty", "director"):
                with self.subTest(role=role):
                    self.assertTrue(_has_evaluator_target_access(None, {"id": 7, "position_role": role}, office))
            for role in ("student_leader", "non_teaching_staff", None):
                with self.subTest(role=role):
                    self.assertFalse(_has_evaluator_target_access(None, {"position_role": role}, office))
            self.assertTrue(_has_evaluator_target_access(
                None, {"position_role": "student_leader"},
                {**office, "evaluator_roles": office["evaluator_roles"] + ",student_leader"},
            ))
            self.assertFalse(_has_evaluator_target_access(
                None, {"position_role": "teaching_faculty"}, {**office, "active": 0}
            ))
            fetch.assert_not_called()

    def test_leadership_roles_cannot_evaluate_their_assigned_target(self):
        with patch("backend.routes.evaluator.fetch_all", return_value=[{"target_id": 14}]):
            for role in ("campus_administrator_satellite_director", "director", "vice_president"):
                with self.subTest(role=role), self.assertRaises(ApiError):
                    _has_evaluator_target_access(
                        None, {"id": 7, "position_role": role}, {"id": 14, "target_type": "director", "active": 1}
                    )

    def test_campus_leadership_access_is_limited_to_the_evaluators_campus(self):
        target = {
            "id": 14, "target_type": "campus_administrator",
            "campus_id": 19, "active": 1, "campus_active": 1,
        }
        with patch("backend.routes.evaluator.fetch_one") as fetch:
            self.assertFalse(_has_evaluator_target_access(None, {"id": 8, "campus_id": 28}, target))
            self.assertTrue(_has_evaluator_target_access(None, {"id": 9, "campus_id": 19}, target))
            self.assertFalse(_has_evaluator_target_access(None, {"id": 9, "campus_id": 20}, target))
            fetch.assert_not_called()

    def test_evaluators_have_direct_access_to_active_leadership_targets(self):
        with patch("backend.routes.evaluator.fetch_one") as fetch:
            user = {"id": 8, "position_role": "non_teaching_staff", "campus_id": 21}
            for target_type in ("director", "vice_president", "rde_director"):
                with self.subTest(target_type=target_type):
                    target = {"id": 14, "target_type": target_type, "campus_id": None, "active": 1}
                    self.assertTrue(_has_evaluator_target_access(None, user, target))
                    self.assertFalse(_has_evaluator_target_access(None, user, {**target, "active": 0}))
            fetch.assert_not_called()

    def test_teaching_faculty_can_evaluate_vice_presidents_regardless_of_campus(self):
        with patch("backend.eligibility.fetch_one") as fetch:
            self.assertTrue(
                _registration_policy_allows(
                    None,
                    {"id": 8, "position_role": "teaching_faculty", "campus_id": 21},
                    {"id": 14, "target_type": "vice_president", "campus_id": None},
                )
            )
            fetch.assert_not_called()

    def test_evaluator_cannot_evaluate_a_target_they_are_assigned_to(self):
        user = {"id": 8, "position_role": "teaching_faculty"}
        target = {"target_id": 14}
        with patch(
            "backend.eligibility.fetch_one",
            return_value={"id": 5},
        ) as fetch:
            self.assertFalse(_registration_policy_allows(None, user, target))
        self.assertIn("user_office_assignments", fetch.call_args.args[1])
        self.assertEqual(fetch.call_args.args[2], (8, 14))

    def test_evaluator_can_evaluate_unassigned_target(self):
        with patch("backend.eligibility.fetch_one", return_value=None):
            self.assertTrue(
                _registration_policy_allows(
                    None,
                    {"id": 8, "position_role": "teaching_faculty"},
                    {"id": 14},
                )
            )

    def test_non_teaching_staff_can_evaluate_their_assigned_office(self):
        with patch("backend.eligibility.fetch_one") as fetch:
            self.assertTrue(
                _registration_policy_allows(
                    None,
                    {"id": 8, "position_role": "non_teaching_staff"},
                    {"id": 14},
                )
            )
            fetch.assert_not_called()

    def test_teaching_faculty_can_evaluate_unassigned_target(self):
        with patch("backend.eligibility.fetch_one", return_value=None):
            self.assertTrue(
                _registration_policy_allows(
                    None,
                    {"id": 8, "position_role": "teaching_faculty"},
                    {"target_id": 14},
                )
            )

    def test_missing_user_or_target_id_does_not_query_assignment_table(self):
        with patch("backend.eligibility.fetch_one") as fetch:
            self.assertTrue(_registration_policy_allows(None, {}, {"id": 14}))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
