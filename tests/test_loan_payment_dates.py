import os
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch

import openpyxl

import excel_service


class LoanPaymentDateTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _record_payment(self, name, loan, action_mode=None):
        path = os.path.join(self.temp_dir.name, f"{name}.xlsx")
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Loans"
        worksheet.append(excel_service.LOAN_HEADERS)
        worksheet.append(loan)
        workbook.save(path)
        workbook.close()

        with patch.object(excel_service, "get_loan_excel_path", return_value=path):
            result = excel_service.pay_loan_emi("LN-001", action_mode=action_mode or "settle")

        workbook = openpyxl.load_workbook(path, data_only=True)
        try:
            updated_loan = workbook["Loans"]
            next_due_col = excel_service.LOAN_HEADERS.index("Next_Due") + 1
            return (
                result,
                updated_loan.cell(row=2, column=10).value,
                updated_loan.cell(row=2, column=13).value,
                updated_loan.cell(row=2, column=next_due_col).value,
            )
        finally:
            workbook.close()

    def _loan_row(self, loan_type, emi_amount, tenure, emis_paid):
        return [
            "LN-001", loan_type, "Test Lender", 10000, 10000, 10,
            emi_amount, tenure, "2025-01-01", "2000-01-01",
            emis_paid, 0, "Open", "-", "-", "-", "-",
        ]

    def test_successful_emi_updates_last_paid(self):
        result, last_paid, status, next_due = self._record_payment(
            "monthly",
            self._loan_row("Home Loan", 1000, 12, "0/12"),
            action_mode="settle",
        )

        self.assertEqual(result["mode"], "emi_paid")
        self.assertEqual(last_paid, datetime.now().strftime("%Y-%m-%d"))
        self.assertEqual(status, "Open")
        self.assertEqual(next_due, "-")

    def test_bullet_renewal_and_settlement_update_last_paid(self):
        expected_date = datetime.now().strftime("%Y-%m-%d")
        renewal, renewal_last_paid, renewal_status, renewal_next_due = self._record_payment(
            "bullet-renewal",
            self._loan_row("Gold Loan", 0, 12, "0/12"),
            action_mode="renew",
        )
        settlement, settlement_last_paid, settlement_status, settlement_next_due = self._record_payment(
            "bullet-settlement",
            self._loan_row("Gold Loan", 0, 12, "0/12"),
        )

        self.assertEqual(renewal["mode"], "bullet_renewed")
        self.assertEqual(renewal_last_paid, expected_date)
        self.assertEqual(renewal_status, "Open")
        self.assertEqual(
            renewal_next_due,
            excel_service._add_months(datetime.now().date(), 12).isoformat(),
        )
        self.assertEqual(settlement["mode"], "bullet_settled")
        self.assertEqual(settlement_last_paid, expected_date)
        self.assertEqual(settlement_status, "Closed")
        self.assertEqual(settlement_next_due, expected_date)

    def test_edit_saves_manual_bullet_next_due_date(self):
        path = os.path.join(self.temp_dir.name, "manual-next-due.xlsx")
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Loans"
        worksheet.append(excel_service.LOAN_HEADERS[:-1])
        worksheet.append(self._loan_row("Gold Loan", 0, 12, "0/12")[:-1])
        workbook.save(path)
        workbook.close()

        with patch.object(excel_service, "get_loan_excel_path", return_value=path):
            result = excel_service.update_loan_record(
                "LN-001",
                "Gold Loan",
                "Test Lender",
                10000,
                10000,
                10,
                0,
                12,
                "2025-01-01",
                "2026-01-01",
                0,
                status="Open",
                next_due="2026-11-15",
            )

        workbook = openpyxl.load_workbook(path, data_only=True)
        try:
            next_due_col = excel_service.LOAN_HEADERS.index("Next_Due") + 1
            self.assertEqual(result["record_no"], "LN-001")
            self.assertEqual(
                workbook["Loans"].cell(row=1, column=next_due_col).value,
                "Next_Due",
            )
            self.assertEqual(
                workbook["Loans"].cell(row=2, column=next_due_col).value,
                "2026-11-15",
            )
        finally:
            workbook.close()

    def test_new_bullet_loan_does_not_get_a_manual_next_due_value(self):
        path = os.path.join(self.temp_dir.name, "new-bullet.xlsx")
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Loans"
        worksheet.append(excel_service.LOAN_HEADERS)
        workbook.save(path)
        workbook.close()

        with patch.object(excel_service, "get_loan_excel_path", return_value=path):
            result = excel_service.save_new_loan(
                "Gold Loan",
                "Test Lender",
                10000,
                10000,
                10,
                0,
                12,
                "2026-01-01",
                "-",
                0,
            )

        workbook = openpyxl.load_workbook(path, data_only=True)
        try:
            next_due_col = excel_service.LOAN_HEADERS.index("Next_Due") + 1
            self.assertEqual(result["record_no"], "LN-001")
            self.assertEqual(
                workbook["Loans"].cell(row=2, column=next_due_col).value,
                "-",
            )
        finally:
            workbook.close()


if __name__ == "__main__":
    unittest.main()
