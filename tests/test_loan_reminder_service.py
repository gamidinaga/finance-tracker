import os
import tempfile
import unittest
from datetime import date, datetime
from unittest.mock import patch

import openpyxl

import loan_reminder_service


class LoanReminderServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir_patch = patch.object(loan_reminder_service, "BASE_DATA_DIR", self.temp_dir.name)
        self.base_dir_patch.start()

    def tearDown(self):
        self.base_dir_patch.stop()
        self.temp_dir.cleanup()

    def _create_workbook(self, rows):
        path = os.path.join(self.temp_dir.name, "Loans.xlsx")
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Loans"
        worksheet.append([
            "Record_No", "Loan_Type", "Lender", "Loan_Amt", "Bal_Principal",
            "Rate_Pct", "EMI_Amt", "Tenure_Mos", "Start_Date", "Last_Paid",
            "EMIs_Paid", "Interest_Paid", "Status", "Next_Due"
        ])
        for row in rows:
            worksheet.append(row)
        workbook.save(path)
        workbook.close()
        return path

    def test_monthly_emi_due_in_six_days_is_returned(self):
        self._create_workbook([[
            "LN-001", "Home Loan", "Bank", 100000, 90000, 12, 5000, 24,
            "2025-11-03", "2026-11-03", "10/24", 1000, "Open"
        ]])

        result = loan_reminder_service.get_loan_reminders(
            today=date(2026, 11, 27), lead_days=7
        )

        self.assertEqual(len(result["reminders"]), 1)
        self.assertEqual(result["reminders"][0]["due_date"], "2026-12-03")
        self.assertEqual(result["reminders"][0]["days_until_due"], 6)

    def test_bullet_due_date_uses_tenure_and_missing_last_paid_needs_attention(self):
        self._create_workbook([
            [
                "LN-002", "Gold Loan", "Lender", 50000, 50000, 10, 0, 12,
                "2025-12-01", "2025-12-01", "0/12", 0, "Open"
            ],
            [
                "LN-003", "Car Loan", "Bank", 100000, 100000, 10, 4000, 36,
                "2026-01-01", "-", "0/36", 0, "Open"
            ],
        ])

        result = loan_reminder_service.get_loan_reminders(
            today=date(2026, 12, 2), lead_days=7
        )

        self.assertEqual(result["reminders"][0]["record_no"], "LN-002")
        self.assertEqual(result["reminders"][0]["due_date"], "2026-12-01")
        self.assertEqual(result["reminders"][0]["days_until_due"], -1)
        self.assertEqual(result["needs_attention"][0]["record_no"], "LN-003")

    def test_manual_bullet_due_date_overrides_tenure_schedule(self):
        self._create_workbook([[
            "LN-006", "Gold Loan", "Lender", 50000, 50000, 10, 0, 12,
            "2025-12-01", "-", "0/12", 0, "Open", "2026-12-08"
        ]])

        result = loan_reminder_service.get_loan_reminders(
            today=date(2026, 12, 2), lead_days=7
        )

        self.assertEqual(len(result["reminders"]), 1)
        self.assertEqual(result["reminders"][0]["due_date"], "2026-12-08")
        self.assertEqual(result["reminders"][0]["days_until_due"], 6)
        self.assertEqual(result["reminders"][0]["last_paid"], "-")

    def test_closed_loans_are_not_reminded(self):
        self._create_workbook([[
            "LN-004", "Personal Loan", "Bank", 10000, 0, 0, 1000, 12,
            "2025-01-01", "2026-11-25", "12/12", 0, "Closed"
        ]])

        result = loan_reminder_service.get_loan_reminders(
            today=date(2026, 11, 27), lead_days=7
        )

        self.assertEqual(result["reminders"], [])

    def test_next_due_date_matches_monthly_and_bullet_reminder_schedules(self):
        monthly = {
            "Status": "Open",
            "Last_Paid": "2026-11-03",
            "EMI_Amt": 5000,
            "Tenure_Mos": 24,
            "EMIs_Paid": "10/24",
        }
        bullet = {
            "Status": "Open",
            "Last_Paid": "2025-12-01",
            "EMI_Amt": 0,
            "Tenure_Mos": 12,
            "EMIs_Paid": "0/12",
        }
        manually_scheduled_bullet = {
            **bullet,
            "Next_Due": "2026-12-08",
        }

        self.assertEqual(
            loan_reminder_service.calculate_next_due_date(monthly),
            date(2026, 12, 3),
        )
        self.assertEqual(
            loan_reminder_service.calculate_next_due_date(bullet),
            date(2026, 12, 1),
        )
        self.assertEqual(
            loan_reminder_service.calculate_next_due_date(manually_scheduled_bullet),
            date(2026, 12, 8),
        )

    def test_next_due_date_is_unavailable_for_closed_completed_or_missing_dates(self):
        closed = {
            "Status": "Closed", "Last_Paid": "2026-11-03",
            "EMI_Amt": 5000, "Tenure_Mos": 24, "EMIs_Paid": "10/24",
        }
        completed = {
            "Status": "Open", "Last_Paid": "2026-11-03",
            "EMI_Amt": 5000, "Tenure_Mos": 24, "EMIs_Paid": "24/24",
        }
        missing_date = {
            "Status": "Open", "Last_Paid": "-",
            "EMI_Amt": 5000, "Tenure_Mos": 24, "EMIs_Paid": "10/24",
        }

        for loan in (closed, completed, missing_date):
            with self.subTest(loan=loan):
                self.assertIsNone(loan_reminder_service.calculate_next_due_date(loan))

    def test_closed_bullet_can_show_its_manually_entered_final_due_date(self):
        closed_bullet = {
            "Status": "Closed",
            "Last_Paid": "2026-11-03",
            "Next_Due": "2026-11-03",
            "EMI_Amt": 0,
            "Tenure_Mos": 12,
        }

        self.assertEqual(
            loan_reminder_service.calculate_next_due_date(closed_bullet),
            date(2026, 11, 3),
        )

    def test_normalize_loan_date_returns_iso_for_excel_date_values(self):
        self.assertEqual(
            loan_reminder_service.normalize_loan_date(datetime(2026, 12, 1, 0, 0)),
            "2026-12-01",
        )
        self.assertEqual(loan_reminder_service.normalize_loan_date("-"), "-")

    def test_month_addition_clamps_to_last_day_of_month(self):
        self.assertEqual(
            loan_reminder_service._add_months(date(2026, 1, 31), 1),
            date(2026, 2, 28),
        )


if __name__ == "__main__":
    unittest.main()
