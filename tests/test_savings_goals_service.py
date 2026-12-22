import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import savings_goals_service


class SavingsGoalsServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir_patch = patch.object(savings_goals_service, "BASE_DATA_DIR", self.temp_dir.name)
        self.base_dir_patch.start()

    def tearDown(self):
        self.base_dir_patch.stop()
        self.temp_dir.cleanup()

    def test_goal_contributions_are_kept_separate_and_calculated(self):
        goal = savings_goals_service.create_savings_goal(
            "Emergency fund", "1000.00", "MYR", "2027-12-31"
        )
        updated = savings_goals_service.add_savings_contribution(
            goal["id"], "125.25", "2026-12-01", "First deposit", "Salary"
        )

        self.assertEqual(updated["saved_amount"], 125.25)
        self.assertEqual(updated["remaining_amount"], 874.75)
        self.assertEqual(updated["progress_pct"], 12.5)
        self.assertEqual(updated["contributions"][0]["note"], "First deposit")
        self.assertEqual(updated["contributions"][0]["source"], "Salary")

    def test_contribution_source_is_required(self):
        goal = savings_goals_service.create_savings_goal("Emergency fund", "1000", "MYR")

        with self.assertRaisesRegex(ValueError, "source is required"):
            savings_goals_service.add_savings_contribution(
                goal["id"], "100", "2026-12-01"
            )

    def test_currency_cannot_change_after_contributions(self):
        goal = savings_goals_service.create_savings_goal("Holiday", "2000", "MYR")
        savings_goals_service.add_savings_contribution(
            goal["id"], "100", "2026-12-01", source="Salary"
        )

        with self.assertRaisesRegex(ValueError, "Currency cannot be changed"):
            savings_goals_service.update_savings_goal(
                goal["id"], "Holiday", "2000", "INR"
            )

    def test_lowering_target_to_or_below_saved_amount_keeps_progress_capped(self):
        goal = savings_goals_service.create_savings_goal("Holiday", "10000", "MYR")
        savings_goals_service.add_savings_contribution(
            goal["id"], "8500", "2026-12-01", source="Savings"
        )

        reached = savings_goals_service.update_savings_goal(
            goal["id"], "Holiday", "8500", "MYR"
        )
        self.assertEqual(reached["saved_amount"], 8500)
        self.assertEqual(reached["remaining_amount"], 0)
        self.assertEqual(reached["progress_pct"], 100)

        exceeded = savings_goals_service.update_savings_goal(
            goal["id"], "Holiday", "8000", "MYR"
        )
        self.assertEqual(exceeded["saved_amount"], 8500)
        self.assertEqual(exceeded["remaining_amount"], 0)
        self.assertEqual(exceeded["progress_pct"], 100)

    def test_adjustments_change_saved_total_without_rewriting_contributions(self):
        goal = savings_goals_service.create_savings_goal("Emergency fund", "1000", "MYR")
        savings_goals_service.add_savings_contribution(
            goal["id"], "125.25", "2026-12-01", "Original deposit", "Salary"
        )

        updated = savings_goals_service.add_savings_adjustment(
            goal["id"], "-25.25", "2026-12-02", "Corrected duplicate entry"
        )
        self.assertEqual(updated["saved_amount"], 100)
        self.assertEqual(updated["contributions"][0]["amount"], 125.25)
        self.assertEqual(updated["contributions"][0]["note"], "Original deposit")
        self.assertEqual(updated["contributions"][0]["source"], "Salary")
        self.assertEqual(updated["adjustments"][0]["amount"], -25.25)
        self.assertEqual(updated["adjustments"][0]["reason"], "Corrected duplicate entry")

        increased = savings_goals_service.add_savings_adjustment(
            goal["id"], "10", "2026-12-03", "Added omitted interest"
        )
        self.assertEqual(increased["saved_amount"], 110)

    def test_adjustment_cannot_reduce_saved_amount_below_zero(self):
        goal = savings_goals_service.create_savings_goal("Emergency fund", "1000", "MYR")

        with self.assertRaisesRegex(ValueError, "below zero"):
            savings_goals_service.add_savings_adjustment(
                goal["id"], "-0.01", "2026-12-01", "Invalid reduction"
            )

        unchanged = savings_goals_service.list_savings_goals()[0]
        self.assertEqual(unchanged["saved_amount"], 0)
        self.assertEqual(unchanged["adjustments"], [])

    def test_adjustment_requires_a_reason_and_nonzero_amount(self):
        goal = savings_goals_service.create_savings_goal("Emergency fund", "1000", "MYR")

        with self.assertRaisesRegex(ValueError, "reason is required"):
            savings_goals_service.add_savings_adjustment(
                goal["id"], "10", "2026-12-01", " "
            )
        with self.assertRaisesRegex(ValueError, "must not be zero"):
            savings_goals_service.add_savings_adjustment(
                goal["id"], "0", "2026-12-01", "Correction"
            )

    def test_currency_cannot_change_after_adjustment(self):
        goal = savings_goals_service.create_savings_goal("Holiday", "2000", "MYR")
        savings_goals_service.add_savings_adjustment(
            goal["id"], "10", "2026-12-01", "Initial balance correction"
        )

        with self.assertRaisesRegex(ValueError, "Currency cannot be changed"):
            savings_goals_service.update_savings_goal(
                goal["id"], "Holiday", "2000", "INR"
            )

    def test_existing_contributions_migrate_with_unspecified_source(self):
        database_path = os.path.join(self.temp_dir.name, "Savings_Goals.db")
        connection = sqlite3.connect(database_path)
        try:
            connection.executescript(
                """
                CREATE TABLE savings_goals (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    target_amount TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    target_date TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE savings_goal_contributions (
                    id INTEGER PRIMARY KEY,
                    goal_id INTEGER NOT NULL,
                    amount TEXT NOT NULL,
                    contribution_date TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT ''
                );
                INSERT INTO savings_goals VALUES
                    (1, 'Legacy goal', '100.00', 'MYR', '', '2026-01-01 00:00:00');
                INSERT INTO savings_goal_contributions VALUES
                    (1, 1, '25.00', '2026-01-02', 'Old note');
                """
            )
        finally:
            connection.close()

        goal = savings_goals_service.list_savings_goals()[0]

        self.assertEqual(goal["saved_amount"], 25)
        self.assertEqual(goal["contributions"][0]["source"], "")
        self.assertEqual(goal["contributions"][0]["note"], "Old note")
        self.assertEqual(goal["adjustments"], [])

    def test_invalid_amount_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            savings_goals_service.create_savings_goal("Emergency fund", "-10", "MYR")


if __name__ == "__main__":
    unittest.main()
