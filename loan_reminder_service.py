import calendar
import math
import os
from datetime import date, datetime

import openpyxl

from excel_service import BASE_DATA_DIR


_LEGACY_HEADERS = {
    "Interest_Rate": "Rate_Pct",
    "Tenure_Months": "Tenure_Mos",
    "Date_Loan_Taken": "Start_Date",
    "Last_Payment_Date": "Last_Paid",
    "EMIs_Paid_Total": "EMIs_Paid",
}


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value or "").strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _add_months(day, months):
    total_month = day.year * 12 + day.month - 1 + months
    year, month_index = divmod(total_month, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def _parse_positive_int(value):
    try:
        parsed = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if parsed > 0 else None


def _parse_emi_amount(value):
    if value is None or str(value).strip() in ("", "-"):
        return 0.0
    try:
        amount = float(value or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    return amount if math.isfinite(amount) and amount >= 0 else None


def normalize_loan_date(value):
    parsed_date = _parse_date(value)
    return parsed_date.isoformat() if parsed_date else "-"


def calculate_due_date(last_paid, emi_amount, tenure_months):
    last_paid_date = _parse_date(last_paid)
    parsed_emi = _parse_emi_amount(emi_amount)
    if not last_paid_date or parsed_emi is None:
        return None

    months_until_due = 1 if parsed_emi > 0 else _parse_positive_int(tenure_months)
    if not months_until_due:
        return None
    return _add_months(last_paid_date, months_until_due)


def calculate_next_due_date(loan):
    emi_amount = _parse_emi_amount(loan.get("EMI_Amt"))
    if emi_amount is None:
        return None
    if emi_amount <= 0:
        manual_due_date = _parse_date(loan.get("Next_Due"))
        if manual_due_date:
            return manual_due_date

    if str(loan.get("Status") or "Open").strip().lower() != "open":
        return None

    if emi_amount > 0:
        emi_progress = str(loan.get("EMIs_Paid") or "0/1")
        paid_text, _, total_text = emi_progress.partition("/")
        paid = int(paid_text) if paid_text.isdigit() else 0
        total = int(total_text) if total_text.isdigit() else _parse_positive_int(loan.get("Tenure_Mos"))
        if total and paid >= total:
            return None

    return calculate_due_date(
        loan.get("Last_Paid"),
        emi_amount,
        loan.get("Tenure_Mos"),
    )


def get_loan_reminders(today=None, lead_days=7):
    try:
        lead_days = int(lead_days)
    except (TypeError, ValueError):
        raise ValueError("Reminder lead time must be a whole number of days.")
    if lead_days < 0 or lead_days > 365:
        raise ValueError("Reminder lead time must be between 0 and 365 days.")

    today = today or date.today()
    if isinstance(today, datetime):
        today = today.date()
    elif isinstance(today, str):
        today = _parse_date(today)
    if not isinstance(today, date):
        raise ValueError("Today must be a valid date.")

    file_path = os.path.join(BASE_DATA_DIR, "Loans.xlsx")
    if not os.path.exists(file_path):
        return {"reminders": [], "needs_attention": [], "file_path": file_path}

    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        if "Loans" not in workbook.sheetnames:
            return {"reminders": [], "needs_attention": [], "file_path": file_path}
        worksheet = workbook["Loans"]
        header_row = next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
        headers = [_LEGACY_HEADERS.get(str(value or "").strip(), str(value or "").strip()) for value in header_row]
        reminders = []
        needs_attention = []

        for row in worksheet.iter_rows(min_row=2, values_only=True):
            if not row or not any(value is not None and str(value).strip() for value in row):
                continue
            loan = dict(zip(headers, row))
            record_no = str(loan.get("Record_No") or "").strip()
            status = str(loan.get("Status") or "Open").strip()
            if not record_no or status.lower() != "open":
                continue

            last_paid = _parse_date(loan.get("Last_Paid"))
            emi_amount = _parse_emi_amount(loan.get("EMI_Amt"))
            manual_bullet_due = _parse_date(loan.get("Next_Due")) if emi_amount == 0 else None
            loan_info = {
                "record_no": record_no,
                "loan_type": str(loan.get("Loan_Type") or "Other"),
                "lender": str(loan.get("Lender") or "-"),
            }
            if emi_amount is None:
                loan_info["reason"] = "Enter a valid EMI amount to calculate the loan schedule."
                needs_attention.append(loan_info)
                continue
            loan_info["emi_amount"] = emi_amount
            if not last_paid and (emi_amount > 0 or not manual_bullet_due):
                loan_info["reason"] = "Enter a valid Last Payment Date to calculate the next due date."
                needs_attention.append(loan_info)
                continue

            if emi_amount > 0:
                due_date = calculate_due_date(last_paid, emi_amount, loan.get("Tenure_Mos"))
                loan_info["payment_type"] = "Monthly EMI"

                emi_progress = str(loan.get("EMIs_Paid") or "0/1")
                paid_text, _, total_text = emi_progress.partition("/")
                paid = int(paid_text) if paid_text.isdigit() else 0
                total = int(total_text) if total_text.isdigit() else _parse_positive_int(loan.get("Tenure_Mos"))
                if total and paid >= total:
                    continue
            else:
                due_date = manual_bullet_due
                if not due_date:
                    term_months = _parse_positive_int(loan.get("Tenure_Mos"))
                    if not term_months:
                        loan_info["reason"] = "Enter a valid loan tenure or Next Due date for this bullet loan."
                        needs_attention.append(loan_info)
                        continue
                    due_date = calculate_due_date(last_paid, emi_amount, term_months)
                loan_info["payment_type"] = "Bullet / renewal"

            days_until_due = (due_date - today).days
            if days_until_due <= lead_days:
                reminders.append({
                    **loan_info,
                    "last_paid": last_paid.isoformat() if last_paid else "-",
                    "due_date": due_date.isoformat(),
                    "days_until_due": days_until_due,
                })

        reminders.sort(key=lambda item: (item["due_date"], item["record_no"]))
        needs_attention.sort(key=lambda item: item["record_no"])
        return {
            "reminders": reminders,
            "needs_attention": needs_attention,
            "lead_days": lead_days,
            "as_of": today.isoformat(),
            "file_path": file_path,
        }
    finally:
        workbook.close()
