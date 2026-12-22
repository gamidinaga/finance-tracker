import json
import os
import re
import shutil
import threading
from datetime import datetime, date
import openpyxl
from openpyxl.styles import Font


# Your active OneDrive Audit directory
BASE_DATA_DIR = r"C:\Users\Nagaraju Gamidi\OneDrive\Desktop\Monthly_Audit"

EXPENSE_CATEGORIES = ["Food", "Transport", "Utilities", "Shopping", "Entertainment", "Gov_Tax","EPF","Other"]
INCOME_TYPES = ["Monthly Salary", "Random / Freelance", "Bonus", "Investment / Dividend", "Other"]

def get_current_excel_path(date_str=None):
    """Returns C:\\...\\Monthly_Audit\\YYYY\\Month.xlsx and creates it if missing."""
    dt = datetime.strptime(date_str, "%Y-%m-%d") if date_str else datetime.now()
    year_folder = os.path.join(BASE_DATA_DIR, str(dt.year))
    os.makedirs(year_folder, exist_ok=True)

    month_name = dt.strftime("%B")
    file_path = os.path.join(year_folder, f"{month_name}.xlsx")

    if not os.path.exists(file_path):
        initialize_workbook(file_path)

    return file_path

def initialize_workbook(file_path):
    """Creates a new monthly workbook with currency-specific Expenses and Incomes tabs."""
    wb = openpyxl.Workbook()

    # Currency-specific expense tabs
    wb.active.title = "expense_MYR"
    ws_exp = wb["expense_MYR"]
    exp_headers = ["Date"] + EXPENSE_CATEGORIES + ["Total_Amt_In_Day", "Total_Aggregated_Amt"]
    ws_exp.append(exp_headers)
    for cell in next(ws_exp.iter_rows(min_row=1, max_row=1)):
        cell.font = Font(bold=True)

    ws_exp_inr = wb.create_sheet(title="expense_INR")
    ws_exp_inr.append(exp_headers)
    for cell in next(ws_exp_inr.iter_rows(min_row=1, max_row=1)):
        cell.font = Font(bold=True)

    # Tab 2 & 3: Separate Incomes tabs by Currency (MYR and INR)
    for sheet_name in ("income_MYR", "income_INR"):
        ws_inc = wb.create_sheet(title=sheet_name)
        ws_inc.append(["Date", "ID", "Source", "Amount", "Currency"])
        for cell in next(ws_inc.iter_rows(min_row=1, max_row=1)):
            cell.font = Font(bold=True)

    wb.save(file_path)

def resolve_period_date_str(year=None, month=None):
    """Converts optional year & month (name like 'November' or number like '11') into 'YYYY-MM-01'."""
    if not year or not month:
        return None
    month_str = str(month).strip()
    if month_str.isdigit():
        return f"{int(year):04d}-{int(month_str):02d}-01"
    dt = datetime.strptime(f"{int(year):04d}-{month_str}-01", "%Y-%B-%d")
    return dt.strftime("%Y-%m-%d")

# ==========================================
# PHASE 1: DAILY EXPENSES MODULE FUNCTIONS
# ==========================================
def _sync_category_columns(ws):
    """Ensures all categories from the master list exist as columns before Total_Amt_In_Day."""
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    updated = False

    for cat in EXPENSE_CATEGORIES:
        if cat not in headers:
            total_col_idx = headers.index("Total_Amt_In_Day") + 1
            ws.insert_cols(total_col_idx)
            ws.cell(row=1, column=total_col_idx).value = cat

            # Fill 0.0 for existing rows that already have a date
            for r in range(2, 33):
                if ws.cell(row=r, column=1).value:
                    ws.cell(row=r, column=total_col_idx).value = 0.0

            headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
            updated = True

    return updated

def _ensure_aggregated_col_and_recalc(ws):
    """Ensures Total_Aggregated_Amt header exists and writes cumulative running totals across rows 2..32."""
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    total_col_idx = headers.index("Total_Amt_In_Day") + 1

    if "Total_Aggregated_Amt" not in headers:
        agg_col_idx = total_col_idx + 1
        ws.cell(row=1, column=agg_col_idx).value = "Total_Aggregated_Amt"
        ws.cell(row=1, column=agg_col_idx).font = Font(bold=True)
    else:
        agg_col_idx = headers.index("Total_Aggregated_Amt") + 1

    running_total = 0.0
    for r_idx in range(2, max(ws.max_row + 1, 33)):
        date_val = ws.cell(row=r_idx, column=1).value
        if date_val is not None and str(date_val).strip() != "":
            day_amt = float(ws.cell(row=r_idx, column=total_col_idx).value or 0.0)
            running_total = round(running_total + day_amt, 2)
            ws.cell(row=r_idx, column=agg_col_idx).value = running_total
        else:
            ws.cell(row=r_idx, column=agg_col_idx).value = None

    return running_total

def _expense_currency(currency):
    return "INR" if str(currency or "MYR").upper() == "INR" else "MYR"


def _ensure_expense_sheet(wb, currency):
    """Returns a currency expense sheet, migrating legacy Expenses to MYR when needed."""
    curr = _expense_currency(currency)
    sheet_name = f"expense_{curr}"
    if sheet_name not in wb.sheetnames:
        if curr == "MYR" and "Expenses" in wb.sheetnames:
            wb["Expenses"].title = sheet_name
        else:
            ws = wb.create_sheet(title=sheet_name)
            exp_headers = ["Date"] + EXPENSE_CATEGORIES + ["Total_Amt_In_Day", "Total_Aggregated_Amt"]
            ws.append(exp_headers)
            for cell in ws[1]:
                cell.font = Font(bold=True)

    ws = wb[sheet_name]
    _sync_category_columns(ws)
    _normalize_expense_sheet_rows(ws)
    if curr == "MYR" and "Expenses" in wb.sheetnames:
        _merge_legacy_expenses_sheet(ws, wb["Expenses"])
        wb.remove(wb["Expenses"])
    return ws, curr


def _merge_legacy_expenses_sheet(target_ws, legacy_ws):
    """Adds legacy-only expense dates to the MYR sheet; raises on conflicting amounts."""
    target_headers = list(next(target_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    legacy_headers = list(next(legacy_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    target_dates = {}
    for row_idx in range(2, target_ws.max_row + 1):
        date_val = target_ws.cell(row=row_idx, column=1).value
        if date_val:
            date_text = date_val.strftime("%Y-%m-%d") if hasattr(date_val, "strftime") else str(date_val).strip()[:10]
            target_dates[date_text] = row_idx

    legacy_records = []
    for row in legacy_ws.iter_rows(min_row=2, values_only=True):
        row_data = dict(zip(legacy_headers, row))
        date_val = row_data.get("Date")
        if not date_val:
            continue
        date_text = date_val.strftime("%Y-%m-%d") if hasattr(date_val, "strftime") else str(date_val).strip()[:10]
        try:
            date_obj = datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            continue
        legacy_records.append((date_text, date_obj.day, row_data))

    for date_text, day, row_data in legacy_records:
        target_row = target_dates.get(date_text)
        if target_row is None:
            target_row = day + 1
            existing_date = target_ws.cell(row=target_row, column=1).value
            if existing_date:
                existing_text = existing_date.strftime("%Y-%m-%d") if hasattr(existing_date, "strftime") else str(existing_date).strip()[:10]
                if existing_text != date_text:
                    raise ValueError(
                        f"Cannot migrate legacy expense {date_text}: row {target_row} contains {existing_text}."
                    )
            target_ws.cell(row=target_row, column=1).value = date_text
            target_dates[date_text] = target_row

        for category in EXPENSE_CATEGORIES:
            if category not in target_headers or category not in legacy_headers:
                continue
            legacy_amount = round(float(row_data.get(category) or 0.0), 2)
            target_col = target_headers.index(category) + 1
            target_amount = round(float(target_ws.cell(row=target_row, column=target_col).value or 0.0), 2)
            if legacy_amount and target_amount and legacy_amount != target_amount:
                raise ValueError(
                    f"Cannot migrate legacy expense {date_text} ({category}): "
                    f"MYR sheet has {target_amount}, legacy sheet has {legacy_amount}."
                )
            if legacy_amount and not target_amount:
                target_ws.cell(row=target_row, column=target_col).value = legacy_amount

    headers = list(next(target_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    total_col_idx = headers.index("Total_Amt_In_Day") + 1
    for row_idx in range(2, max(target_ws.max_row + 1, 33)):
        if not target_ws.cell(row=row_idx, column=1).value:
            continue
        row_total = round(sum(
            float(target_ws.cell(row=row_idx, column=headers.index(category) + 1).value or 0.0)
            for category in EXPENSE_CATEGORIES
        ), 2)
        target_ws.cell(row=row_idx, column=total_col_idx).value = row_total
    _ensure_aggregated_col_and_recalc(target_ws)


def _normalize_expense_sheet_rows(ws):
    """Places each dated expense on its calendar-day row and recalculates chronological totals."""
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    categories = [category for category in EXPENSE_CATEGORIES if category in headers]
    records_by_date = {}

    for row in ws.iter_rows(min_row=2, values_only=True):
        row_data = dict(zip(headers, row))
        raw_date = row_data.get("Date")
        if not raw_date:
            continue
        date_text = raw_date.strftime("%Y-%m-%d") if hasattr(raw_date, "strftime") else str(raw_date).strip()[:10]
        try:
            expense_date = datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            continue
        if expense_date.day > 31:
            continue

        amounts = records_by_date.setdefault(date_text, {category: 0.0 for category in categories})
        for category in categories:
            amounts[category] = round(amounts[category] + float(row_data.get(category) or 0.0), 2)

    for row_idx in range(2, max(ws.max_row + 1, 33)):
        for col_idx in range(1, ws.max_column + 1):
            ws.cell(row=row_idx, column=col_idx).value = None

    total_col_idx = headers.index("Total_Amt_In_Day") + 1
    agg_col_idx = headers.index("Total_Aggregated_Amt") + 1
    for date_text, amounts in records_by_date.items():
        target_row = datetime.strptime(date_text, "%Y-%m-%d").day + 1
        ws.cell(row=target_row, column=1).value = date_text
        for category, amount in amounts.items():
            ws.cell(row=target_row, column=headers.index(category) + 1).value = amount
        row_total = round(sum(amounts.values()), 2)
        ws.cell(row=target_row, column=total_col_idx).value = row_total

    _ensure_aggregated_col_and_recalc(ws)


def _get_both_expense_totals(wb):
    """Returns (MYR total, INR total) across the currency-specific expense sheets."""
    totals = []
    for sheet_name, curr in (("expense_MYR", "MYR"), ("expense_INR", "INR")):
        total = 0.0
        if sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
            if "Total_Amt_In_Day" in headers:
                total_col = headers.index("Total_Amt_In_Day")
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if row and len(row) > total_col:
                        total = round(total + float(row[total_col] or 0.0), 2)
        totals.append(total)
    return totals[0], totals[1]


def save_daily_expense(date_str, category, amount, currency="MYR"):
    """Adds an expense to expense_MYR or expense_INR in a monthly workbook."""
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path)
    ws, curr = _ensure_expense_sheet(wb, currency)

    _sync_category_columns(ws)
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    cat_col_idx = headers.index(category) + 1
    total_col_idx = headers.index("Total_Amt_In_Day") + 1

    dt = datetime.strptime(date_str, "%Y-%m-%d")
    target_row = dt.day + 1
    if not ws.cell(row=target_row, column=1).value:
        ws.cell(row=target_row, column=1).value = date_str
        for c_idx in range(2, total_col_idx + 1):
            ws.cell(row=target_row, column=c_idx).value = 0.0

    updated_val = round(float(ws.cell(row=target_row, column=cat_col_idx).value or 0.0) + float(amount), 2)
    ws.cell(row=target_row, column=cat_col_idx).value = updated_val
    row_total = round(sum(float(ws.cell(row=target_row, column=c_idx).value or 0.0)
                          for c_idx in range(2, total_col_idx)), 2)
    ws.cell(row=target_row, column=total_col_idx).value = row_total

    running_total = _ensure_aggregated_col_and_recalc(ws)
    monthly_myr, monthly_inr = _get_both_expense_totals(wb)
    wb.save(file_path)
    return {
        "date": date_str,
        "category": category,
        "currency": curr,
        "updated_category_total": updated_val,
        "total_amt_in_day": row_total,
        "total_aggregated_amt": running_total,
        "monthly_total_myr": monthly_myr,
        "monthly_total_inr": monthly_inr
    }


def update_daily_expense(date_str, category, amount, currency="MYR", orig_currency=None):
    """Updates an expense, moving it between currency sheets when currency changes."""
    curr = _expense_currency(currency)
    old_curr = _expense_currency(orig_currency or curr)
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path)

    if curr != old_curr:
        old_ws, _ = _ensure_expense_sheet(wb, old_curr)
        old_headers = list(next(old_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
        if category in old_headers:
            old_row = datetime.strptime(date_str, "%Y-%m-%d").day + 1
            old_cat_col = old_headers.index(category) + 1
            old_ws.cell(row=old_row, column=old_cat_col).value = 0.0
            old_total_col = old_headers.index("Total_Amt_In_Day") + 1
            old_row_total = round(sum(float(old_ws.cell(row=old_row, column=c_idx).value or 0.0)
                                      for c_idx in range(2, old_total_col)), 2)
            old_ws.cell(row=old_row, column=old_total_col).value = old_row_total
            _ensure_aggregated_col_and_recalc(old_ws)

    ws, curr = _ensure_expense_sheet(wb, curr)
    _sync_category_columns(ws)
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    cat_col_idx = headers.index(category) + 1
    total_col_idx = headers.index("Total_Amt_In_Day") + 1
    target_row = datetime.strptime(date_str, "%Y-%m-%d").day + 1

    if not ws.cell(row=target_row, column=1).value:
        ws.cell(row=target_row, column=1).value = date_str
        for c_idx in range(2, total_col_idx + 1):
            ws.cell(row=target_row, column=c_idx).value = 0.0

    updated_val = round(float(amount), 2)
    ws.cell(row=target_row, column=cat_col_idx).value = updated_val
    row_total = round(sum(float(ws.cell(row=target_row, column=c_idx).value or 0.0)
                          for c_idx in range(2, total_col_idx)), 2)
    ws.cell(row=target_row, column=total_col_idx).value = row_total
    running_total = _ensure_aggregated_col_and_recalc(ws)

    monthly_myr, monthly_inr = _get_both_expense_totals(wb)
    wb.save(file_path)
    return {
        "date": date_str,
        "category": category,
        "currency": curr,
        "updated_category_total": updated_val,
        "total_amt_in_day": row_total,
        "total_aggregated_amt": running_total,
        "monthly_total_myr": monthly_myr,
        "monthly_total_inr": monthly_inr
    }


def delete_daily_expense(date_str, currency="MYR"):
    """Clears a date in the selected currency expense sheet."""
    curr = _expense_currency(currency)
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path)
    ws, curr = _ensure_expense_sheet(wb, curr)
    target_row = datetime.strptime(date_str, "%Y-%m-%d").day + 1
    for col_idx in range(1, ws.max_column + 1):
        ws.cell(row=target_row, column=col_idx).value = None
    _ensure_aggregated_col_and_recalc(ws)
    wb.save(file_path)
    return True


def get_monthly_expenses_data(year=None, month=None):
    """Reads expense_MYR and expense_INR tabs for the UI table and charts."""
    date_str = resolve_period_date_str(year, month)
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path, read_only=True)
    daily_records = []
    category_totals = {cat: 0.0 for cat in EXPENSE_CATEGORIES}
    category_totals_inr = {cat: 0.0 for cat in EXPENSE_CATEGORIES}

    for sheet_name, curr in (("expense_MYR", "MYR"), ("expense_INR", "INR")):
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
        running_agg = 0.0
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or all(v is None or str(v).strip() == "" for v in row):
                continue
            row_dict = dict(zip(headers, row))
            raw_date = row_dict.get("Date")
            if hasattr(raw_date, "strftime"):
                row_dict["Date"] = raw_date.strftime("%Y-%m-%d")
            else:
                row_dict["Date"] = next(iter(str(raw_date or "").strip().split(" ")), "")
            if not row_dict["Date"]:
                continue
            row_dict["Currency"] = curr
            running_agg = round(running_agg + float(row_dict.get("Total_Amt_In_Day") or 0.0), 2)
            if row_dict.get("Total_Aggregated_Amt") is None:
                row_dict["Total_Aggregated_Amt"] = running_agg
            daily_records.append(row_dict)

            totals = category_totals_inr if curr == "INR" else category_totals
            for cat in EXPENSE_CATEGORIES:
                totals[cat] = round(totals[cat] + float(row_dict.get(cat) or 0.0), 2)

    # Backward compatibility: read legacy Expenses only when currency-specific sheets are absent.
    if "expense_MYR" not in wb.sheetnames and "Expenses" in wb.sheetnames:
        ws = wb["Expenses"]
        headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
        for row in ws.iter_rows(min_row=2, values_only=True):
            rd = dict(zip(headers, row))
            raw_date = rd.get("Date")
            date_text = raw_date.strftime("%Y-%m-%d") if hasattr(raw_date, "strftime") else str(raw_date or "").strip()
            if not date_text:
                continue
            rd["Date"] = date_text
            rd["Currency"] = "MYR"
            daily_records.append(rd)
            for cat in EXPENSE_CATEGORIES:
                category_totals[cat] = round(category_totals[cat] + float(rd.get(cat) or 0.0), 2)

    wb.close()
    daily_records.sort(key=lambda r: (r["Date"], r["Currency"]))
    running_totals = {"MYR": 0.0, "INR": 0.0}
    for record in daily_records:
        currency = record["Currency"]
        row_total = round(sum(float(record.get(category) or 0.0) for category in EXPENSE_CATEGORIES), 2)
        running_totals[currency] = round(running_totals[currency] + row_total, 2)
        record["Total_Amt_In_Day"] = row_total
        record["Total_Aggregated_Amt"] = running_totals[currency]
    monthly_total_myr = round(sum(float(r.get("Total_Amt_In_Day") or 0.0)
                                  for r in daily_records if r.get("Currency") == "MYR"), 2)
    monthly_total_inr = round(sum(float(r.get("Total_Amt_In_Day") or 0.0)
                                  for r in daily_records if r.get("Currency") == "INR"), 2)
    return {
        "file_path": file_path,
        "categories": EXPENSE_CATEGORIES,
        "daily_records": daily_records,
        "category_totals": category_totals,
        "category_totals_inr": category_totals_inr,
        "monthly_total": monthly_total_myr,
        "monthly_total_myr": monthly_total_myr,
        "monthly_total_inr": monthly_total_inr
    }



# ==========================================
# PHASE 2: INCOMES MODULE FUNCTIONS
# ==========================================
INCOME_HEADERS = ["Date", "ID", "Source", "Amount", "Currency", "Income_Month"]


def _ensure_income_sheet(wb, currency):
    """Returns 'income_MYR' or 'income_INR' worksheet, creating it with standard headers if missing."""
    curr = "INR" if str(currency or "MYR").upper() == "INR" else "MYR"
    sheet_name = f"income_{curr}"
    if sheet_name not in wb.sheetnames:
        ws = wb.create_sheet(title=sheet_name)
        ws.append(INCOME_HEADERS)
        for cell in ws[1]:
            cell.font = Font(bold=True)
    return wb[sheet_name], curr


def _read_income_tab_rows(ws, default_currency="MYR"):
    """Reads non-TOTAL rows from an income_MYR or income_INR sheet normalized to [Date, ID, Source, Amount, Currency]."""
    first_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
    if not first_row:
        return []
    headers = [str(h or "").strip() for h in first_row]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r or all(v is None or str(v).strip() == "" for v in r):
            continue
        rd = dict(zip(headers, r))
        d_val = str(rd.get("Date") or rd.get("Date_Received") or "").strip()
        id_val = str(rd.get("ID") or "").strip()
        if not d_val or d_val.upper().startswith("TOTAL") or id_val.upper().startswith("TOTAL"):
            continue
        src_val = str(rd.get("Source") or rd.get("Income_Type") or "Other").strip()
        amt_val = round(float(rd.get("Amount") or 0.0), 2)
        curr_val = str(rd.get("Currency") or default_currency).strip().upper()
        inc_month_val = str(rd.get("Income_Month") or "").strip()
        rows.append([d_val, id_val, src_val, amt_val, curr_val, inc_month_val])
    return rows


def _get_both_income_totals(wb):
    """Returns (myr_total, inr_total) across income_MYR and income_INR tabs."""
    myr_rows = _read_income_tab_rows(wb["income_MYR"], "MYR") if "income_MYR" in wb.sheetnames else []
    inr_rows = _read_income_tab_rows(wb["income_INR"], "INR") if "income_INR" in wb.sheetnames else []
    myr_tot = round(sum(float(r[3] or 0.0) for r in myr_rows), 2)
    inr_tot = round(sum(float(r[3] or 0.0) for r in inr_rows), 2)
    return myr_tot, inr_tot


def _next_income_id(rows, currency="MYR"):
    """Generates permanent currency-specific IDs (MYR-001 or INR-001) without renumbering existing records."""
    curr = "INR" if str(currency or "MYR").upper() == "INR" else "MYR"
    prefix = f"{curr}-"
    max_num = 0
    for r in rows:
        id_str = str(r or "").strip().upper()
        if id_str.startswith(prefix) or id_str.startswith("INC-"):
            try:
                num = int(id_str.split("-")[-1])
                if num > max_num:
                    max_num = num
            except (IndexError, ValueError):
                pass
    return f"{prefix}{max_num + 1:03d}"


def _rewrite_single_income_tab(ws, rows, currency):
    """Sorts rows chronologically by Date (index 0) while preserving permanent INC-001 IDs."""
    curr = "INR" if str(currency).upper() == "INR" else "MYR"
    rows.sort(key=lambda r: str(r[0] or ""))

    total_amt = round(sum(float(r[3] or 0.0) for r in rows), 2)

    ws.delete_rows(1, ws.max_row)
    ws.append(INCOME_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for r in rows:
        r[4] = curr
        ws.append(r)

    ws.append(["TOTAL", "-", f"Monthly Total ({curr})", total_amt, curr,"-"])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)

    return total_amt


def save_income_entry(income_type, amount, date_str, currency="MYR", income_month=""):
    """Saves a new income entry chronologically into income_MYR or income_INR with a permanent ID."""
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path)
    ws, curr = _ensure_income_sheet(wb, currency)

    rows = _read_income_tab_rows(ws, curr)
    assigned_id = _next_income_id(rows, curr)
    inc_month = str(income_month or "").strip()
    new_row = [date_str, assigned_id, income_type, round(float(amount), 2), curr, inc_month]
    rows.append(new_row)

    _rewrite_single_income_tab(ws, rows, curr)
    myr_total, inr_total = _get_both_income_totals(wb)
    wb.save(file_path)

    return {
        "id": assigned_id,
        "income_type": income_type,
        "currency": curr,
        "amount": round(float(amount), 2),
        "income_month": inc_month,
        "date_received": date_str,
        "monthly_total_myr": myr_total,
        "monthly_total_inr": inr_total,
    }


def update_income_entry(record_id, income_type, amount, date_str, currency="MYR", income_month="", orig_year=None, orig_month=None, orig_currency=None):
    """Updates an existing income entry (handling date, currency tab, or month/year folder changes)."""
    orig_date_str = resolve_period_date_str(orig_year, orig_month) if (orig_year and orig_month) else date_str
    orig_file = get_current_excel_path(orig_date_str)
    target_file = get_current_excel_path(date_str)
    new_curr = "INR" if str(currency or "MYR").upper() == "INR" else "MYR"
    old_curr = "INR" if str(orig_currency or new_curr).upper() == "INR" else "MYR"
    inc_month = str(income_month or "").strip()

    if os.path.normpath(orig_file) == os.path.normpath(target_file) and old_curr == new_curr:
        wb = openpyxl.load_workbook(target_file)
        ws, _ = _ensure_income_sheet(wb, new_curr)
        rows = _read_income_tab_rows(ws, new_curr)

        updated = False
        for r in rows:
            if r[1] == record_id:
                r[0] = date_str
                r[2] = income_type
                r[3] = round(float(amount), 2)
                r[4] = new_curr
                if len(r) < 6:
                    r.append(inc_month)
                else:
                    r[5] = inc_month
                updated = True
                break

        if not updated:
            raise ValueError(f"Income record {record_id} not found in income_{new_curr}.")

        _rewrite_single_income_tab(ws, rows, new_curr)
        myr_total, inr_total = _get_both_income_totals(wb)
        wb.save(target_file)
    else:
        delete_income_entry(record_id, year=orig_year, month=orig_month, currency=old_curr)
        res = save_income_entry(income_type, amount, date_str, currency=new_curr, income_month=inc_month)
        myr_total = res["monthly_total_myr"]
        inr_total = res["monthly_total_inr"]

    return {
        "id": record_id,
        "income_type": income_type,
        "currency": new_curr,
        "amount": round(float(amount), 2),
        "income_month": inc_month,
        "date_received": date_str,
        "monthly_total_myr": myr_total,
        "monthly_total_inr": inr_total,
    }


def delete_income_entry(record_id, year=None, month=None, currency="MYR"):
    """Deletes a specific income entry from income_MYR or income_INR and recalculates totals."""
    date_str = resolve_period_date_str(year, month)
    file_path = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(file_path)

    curr = "INR" if str(currency or "MYR").upper() == "INR" else "MYR"
    sheet_name = f"income_{curr}"
    if sheet_name not in wb.sheetnames:
        raise ValueError(f"Sheet {sheet_name} not found.")

    ws = wb[sheet_name]
    rows = _read_income_tab_rows(ws, curr)
    filtered = [r for r in rows if r[1] != record_id]
    if len(filtered) == len(rows):
        raise ValueError(f"Income record {record_id} not found in {sheet_name}.")

    _rewrite_single_income_tab(ws, filtered, curr)
    myr_total, inr_total = _get_both_income_totals(wb)
    wb.save(file_path)

    return {
        "deleted_id": record_id,
        "monthly_total_myr": myr_total,
        "monthly_total_inr": inr_total,
    }

def get_income_summary(year=None, month=None):
    """Reads selected (or current) monthly Incomes from income_MYR & income_INR tabs and scans that year's folder."""
    date_str = resolve_period_date_str(year, month)
    current_file = get_current_excel_path(date_str)
    wb = openpyxl.load_workbook(current_file, read_only=True)

    records = []
    type_totals = {}
    type_totals_inr = {}
    monthly_total_myr = 0.0
    monthly_total_inr = 0.0

    for sheet_name, default_curr in (("income_MYR", "MYR"), ("income_INR", "INR")):
        if sheet_name not in wb.sheetnames:
            continue
        for r in _read_income_tab_rows(wb[sheet_name], default_curr):
            d_val, id_val, src_val, amt_val, curr, inc_month_val = r
            records.append({
                "ID": id_val,
                "Income_Type": src_val,
                "Currency": curr,
                "Amount": amt_val,
                "Income_Month": inc_month_val,
                "Date_Received": d_val
            })
            if curr == "INR":
                monthly_total_inr = round(monthly_total_inr + amt_val, 2)
                type_totals_inr[src_val] = round(type_totals_inr.get(src_val, 0.0) + amt_val, 2)
            else:
                monthly_total_myr = round(monthly_total_myr + amt_val, 2)
                type_totals[src_val] = round(type_totals.get(src_val, 0.0) + amt_val, 2)
    wb.close()

    records.sort(key=lambda x: x["Date_Received"])

    target_year = int(year) if year else datetime.now().year
    year_folder = os.path.join(BASE_DATA_DIR, str(target_year))
    months_order = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ]
    yearly_breakdown = {m: 0.0 for m in months_order}
    yearly_breakdown_inr = {m: 0.0 for m in months_order}
    yearly_total_myr = 0.0
    yearly_total_inr = 0.0

    if os.path.exists(year_folder):
        for month_name in months_order:
            m_path = os.path.join(year_folder, f"{month_name}.xlsx")
            if os.path.exists(m_path):
                m_wb = openpyxl.load_workbook(m_path, read_only=True)
                if "income_MYR" in m_wb.sheetnames:
                    m_sum_myr = round(sum(float(amt or 0.0) for _, _, _, amt, _, _ in _read_income_tab_rows(m_wb["income_MYR"], "MYR")), 2)
                    yearly_breakdown[month_name] = m_sum_myr
                    yearly_total_myr = round(yearly_total_myr + m_sum_myr, 2)
                if "income_INR" in m_wb.sheetnames:
                    m_sum_inr = round(sum(float(amt or 0.0) for _, _, _, amt, _, _ in _read_income_tab_rows(m_wb["income_INR"], "INR")), 2)
                    yearly_breakdown_inr[month_name] = m_sum_inr
                    yearly_total_inr = round(yearly_total_inr + m_sum_inr, 2)
                m_wb.close()


    return {
        "file_path": current_file,
        "income_types": INCOME_TYPES,
        "records": records,
        "monthly_total": monthly_total_myr,
        "monthly_total_inr": monthly_total_inr,
        "type_totals": type_totals,
        "type_totals_inr": type_totals_inr,
        "yearly_total": yearly_total_myr,
        "yearly_total_inr": yearly_total_inr,
        "yearly_year": target_year,
        "yearly_breakdown": yearly_breakdown,
        "yearly_breakdown_inr": yearly_breakdown_inr,
    }


# ==========================================
# PHASE 3: LOANS MODULE FUNCTIONS
# ==========================================

LOAN_TYPES = [
    "Home Loan",
    "Car Loan",
    "Gold Loan",
    "Agriculture Loan",
    "Personal Loan",
    "Education Loan",
    "Credit Card",
    "Other"
]

LOAN_HEADERS = [
    "Record_No", "Loan_Type", "Lender", "Loan_Amt", "Bal_Principal",
    "Rate_Pct", "EMI_Amt", "Tenure_Mos",
    "Start_Date", "Last_Paid", "EMIs_Paid",
    "Interest_Paid", "Status",
    "Gold_Items", "Gold_Grams", "Land_Doc", "Next_Due"
]

LOAN_HISTORY_HEADERS = [
    "Payment_ID", "Record_No", "Loan_Type", "Lender",
    "Payment_Date", "Year", "Month", "Mode",
    "Principal_Paid", "Interest_Paid", "Remaining_Balance",
    "Foreclosure_Fee", "Foreclosure_GST", "Other_Charges"
]

def get_loan_excel_path():
    """Returns C:\\...\\Monthly_Audit\\Loans.xlsx as a clean, standalone multi-year master register."""
    os.makedirs(BASE_DATA_DIR, exist_ok=True)
    file_path = os.path.join(BASE_DATA_DIR, "Loans.xlsx")

    if not os.path.exists(file_path):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Loans"
        ws.append(LOAN_HEADERS)
        for cell in next(ws.iter_rows(min_row=1, max_row=1)):
            cell.font = Font(bold=True)

        ws_hist = wb.create_sheet(title="EMI_History")
        ws_hist.append(LOAN_HISTORY_HEADERS)
        for cell in next(ws_hist.iter_rows(min_row=1, max_row=1)):
            cell.font = Font(bold=True)

        wb.save(file_path)
    return file_path

def _compute_reducing_interest_and_balance(loan_amt, annual_rate, emi_amt, emis_paid):
    """Computes exact reducing-balance remaining principal and cumulative interest paid across emis_paid months."""
    rem = float(loan_amt or 0.0)
    tot_int = 0.0
    m_rate = (float(annual_rate or 0.0) / 100.0) / 12.0
    for _ in range(max(int(emis_paid or 0), 0)):
        m_int = rem * m_rate
        m_prin = max(float(emi_amt or 0.0) - m_int, 0.0)
        tot_int += m_int
        rem = max(rem - m_prin, 0.0)
    return round(rem, 2), round(tot_int, 2)

def _add_months(dt, months):
    """Safely adds `months` calendar months to a date object."""
    year = dt.year + (dt.month - 1 + months) // 12
    month = (dt.month - 1 + months) % 12 + 1
    max_day = [
        31, 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28,
        31, 30, 31, 30, 31, 31, 30, 31, 30, 31
    ][month - 1]
    return date(year, month, min(dt.day, max_day))

def _parse_date_safe(val):
    """Parses YYYY-MM-DD string or date/datetime into a date object, or returns None."""
    if not val or str(val).strip() in ("-", ""):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        return datetime.strptime(str(val).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None

def _remove_loan_history(wb, record_no, only_initial=False):
    """Removes rows for `record_no` from EMI_History (all rows on delete, or only backfilled rows on edit)."""
    if "EMI_History" not in wb.sheetnames:
        return
    ws_hist = wb["EMI_History"]
    for row_idx in range(ws_hist.max_row, 1, -1):
        rec_val = str(ws_hist.cell(row=row_idx, column=2).value or "")
        mode_val = str(ws_hist.cell(row=row_idx, column=8).value or "")
        if rec_val == str(record_no):
            if not only_initial or mode_val.startswith("initial_"):
                ws_hist.delete_rows(row_idx, 1)

def _log_initial_loan_history(
    wb, record_no, loan_type, lender, loan_amt, bal_principal, rate_pct,
    emi_amt, paid, final_interest_paid, status, start_date, last_paid
):
    """Logs historical paid EMIs (EMI loans) or prior interest (Gold/Agri bullet loans) into EMI_History."""
    if "EMI_History" not in wb.sheetnames:
        ws_hist = wb.create_sheet(title="EMI_History")
        ws_hist.append(LOAN_HISTORY_HEADERS)
        for cell in next(ws_hist.iter_rows(min_row=1, max_row=1)):
            cell.font = Font(bold=True)
    else:
        ws_hist = wb["EMI_History"]

    # Skip if this loan already has entries in EMI_History (Column B = Record_No)
    for row in ws_hist.iter_rows(min_row=2, values_only=True):
        if row and len(row) > 1:
            _, existing_rec_no, *_ = row
            if str(existing_rec_no) == str(record_no):
                return

    s_dt = _parse_date_safe(start_date)
    l_dt = _parse_date_safe(last_paid)
    base_dt = s_dt or l_dt or datetime.now().date()
    existing_hist_count = max(ws_hist.max_row - 1, 0)

    # Case 1: Standard Monthly Reducing-Balance EMI Loan
    if float(emi_amt or 0.0) > 0 and int(paid or 0) > 0:
        rem = float(loan_amt or 0.0)
        m_rate = (float(rate_pct or 0.0) / 100.0) / 12.0
        for idx in range(int(paid)):
            m_int = round(rem * m_rate, 2)
            m_prin = round(max(float(emi_amt) - m_int, 0.0), 2)
            rem = round(max(rem - m_prin, 0.0), 2)
            pay_dt = l_dt if (idx == int(paid) - 1 and l_dt) else _add_months(base_dt, idx + 1)

            existing_hist_count += 1
            ws_hist.append([
                f"PAY-{existing_hist_count:04d}",
                record_no,
                loan_type,
                lender,
                pay_dt.strftime("%Y-%m-%d"),
                pay_dt.year,
                pay_dt.strftime("%B"),
                "initial_emi",
                m_prin,
                m_int,
                rem
            ])

    # Case 2: Year-to-Year Bullet / Renewal Loan (Gold / Agriculture Loan)
    elif float(emi_amt or 0.0) <= 0 and (float(final_interest_paid or 0.0) > 0 or str(status) == "Closed"):
        pay_dt = l_dt or base_dt
        is_closed = str(status) == "Closed"
        prin_paid = round(float(loan_amt or 0.0), 2) if is_closed else 0.0
        rem_bal = 0.0 if is_closed else round(float(bal_principal or loan_amt or 0.0), 2)
        mode_label = "initial_bullet_settled" if is_closed else "initial_bullet_renewed"

        existing_hist_count += 1
        ws_hist.append([
            f"PAY-{existing_hist_count:04d}",
            record_no,
            loan_type,
            lender,
            pay_dt.strftime("%Y-%m-%d"),
            pay_dt.year,
            pay_dt.strftime("%B"),
            mode_label,
            prin_paid,
            round(float(final_interest_paid or 0.0), 2),
            rem_bal
        ])

def sync_missing_loan_history():
    """One-time auto-sync for existing Loans.xlsx records that have prior paid EMIs/interest but no EMI_History rows."""
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb["Loans"]
    headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]

    modified = False
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not any(row):
            continue
        rd = dict(zip(headers, row))
        if not rd.get("Record_No"):
            continue
        rec_no = str(rd.get("Record_No"))
        emi_str = str(rd.get("EMIs_Paid") or "0/1")
        paid_str, _, _ = emi_str.partition("/")
        paid = int(paid_str) if paid_str.isdigit() else 0
        int_paid = float(rd.get("Interest_Paid") or 0.0)
        status = str(rd.get("Status") or "Open")

        if paid > 0 or int_paid > 0 or status == "Closed":
            before_rows = wb["EMI_History"].max_row if "EMI_History" in wb.sheetnames else 1
            _log_initial_loan_history(
                wb,
                rec_no,
                rd.get("Loan_Type", "Other"),
                rd.get("Lender", "-"),
                rd.get("Loan_Amt", 0.0),
                rd.get("Bal_Principal", 0.0),
                rd.get("Rate_Pct", 0.0),
                rd.get("EMI_Amt", 0.0),
                paid,
                int_paid,
                status,
                rd.get("Start_Date"),
                rd.get("Last_Paid")
            )
            if wb["EMI_History"].max_row > before_rows:
                modified = True

    if modified:
        wb.save(file_path)
    wb.close()

def pay_loan_emi(record_no, action_mode="settle", extra_data=None):
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb["Loans"]
    next_due_col = LOAN_HEADERS.index("Next_Due") + 1
    if ws.cell(row=1, column=next_due_col).value != "Next_Due":
        ws.cell(row=1, column=next_due_col, value="Next_Due").font = Font(bold=True)

    today_str = datetime.now().strftime("%Y-%m-%d")
    updated_info = None
    prin_paid_this_txn = 0.0
    loan_type_val = "-"
    lender_val = "-"

    for row_idx in range(2, ws.max_row + 1):
        if str(ws.cell(row=row_idx, column=1).value) == record_no:
            loan_type_val = str(ws.cell(row=row_idx, column=2).value or "-")
            lender_val = str(ws.cell(row=row_idx, column=3).value or "-")
            loan_amt = float(ws.cell(row=row_idx, column=4).value or 0.0)
            rem_principal = float(ws.cell(row=row_idx, column=5).value or 0.0)
            annual_rate = float(ws.cell(row=row_idx, column=6).value or 0.0)
            emi_amt = float(ws.cell(row=row_idx, column=7).value or 0.0)
            tenure_mos = int(ws.cell(row=row_idx, column=8).value or 1)
            current_emi_str = str(ws.cell(row=row_idx, column=11).value or "0/1")
            total_interest_so_far = float(ws.cell(row=row_idx, column=12).value or 0.0)
            last_paid_raw = ws.cell(row=row_idx, column=10).value
            status_val = str(ws.cell(row=row_idx, column=13).value or "Open")

            parts = current_emi_str.split("/")
            paid = int(parts[0]) if parts[0].isdigit() else 0
            total = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else tenure_mos

            if status_val == "Closed" or (emi_amt > 0 and paid >= total):
                break

            # Pre-Closure of an Active Monthly EMI Loan
            if emi_amt > 0 and action_mode == "preclose":
                extra = extra_data or {}
                closure_date_str = str(extra.get("closure_date") or today_str)[:10]
                accrued_interest = round(float(extra.get("accrued_interest", 0.0)), 2)
                foreclosure_fee = round(float(extra.get("foreclosure_fee", 0.0)), 2)
                foreclosure_gst = round(float(extra.get("foreclosure_gst", 0.0)), 2)
                other_charges = round(float(extra.get("other_charges", 0.0)), 2)

                prin_paid_this_txn = rem_principal
                updated_total_interest = round(total_interest_so_far + accrued_interest, 2)
                new_emi_str = f"{paid}/{total} (Pre-Closed)"

                ws.cell(row=row_idx, column=5, value=0.0)
                ws.cell(row=row_idx, column=10, value=closure_date_str)
                ws.cell(row=row_idx, column=11, value=new_emi_str)
                ws.cell(row=row_idx, column=12, value=updated_total_interest)
                ws.cell(row=row_idx, column=13, value="Closed")
                ws.cell(row=row_idx, column=next_due_col, value="-")

                updated_info = {
                    "record_no": record_no,
                    "mode": "preclosed",
                    "last_paid": closure_date_str,
                    "emis_paid": new_emi_str,
                    "interest_added": accrued_interest,
                    "foreclosure_fee": foreclosure_fee,
                    "foreclosure_gst": foreclosure_gst,
                    "other_charges": other_charges,
                    "interest_paid": updated_total_interest,
                    "bal_principal": 0.0,
                    "status": "Closed"
                }
                break

            paid_this_month = False
            if last_paid_raw:
                if isinstance(last_paid_raw, (datetime, date)):
                    last_paid_date = last_paid_raw
                else:
                    try:
                        last_paid_date = datetime.strptime(str(last_paid_raw)[:10], "%Y-%m-%d")
                    except ValueError:
                        last_paid_date = None

                if last_paid_date:
                    now = datetime.now()
                    paid_this_month = (
                        last_paid_date.year == now.year
                        and last_paid_date.month == now.month
                    )

            if paid_this_month:
                updated_info = {
                    "status": "error",
                    "message": f"Payment already recorded for {record_no} in {datetime.now().strftime('%B %Y')}."
                }
                break
            # Case B: Standard Reducing-Balance Monthly EMI Loan
            if paid >= total:
                break

            first_emi_amt = emi_amt
            if "First_EMI_Amt" in LOAN_HEADERS:
                first_emi_col = LOAN_HEADERS.index("First_EMI_Amt") + 1
                raw_first_emi = ws.cell(row=row_idx, column=first_emi_col).value
                if raw_first_emi is not None and float(raw_first_emi) > 0:
                    first_emi_amt = float(raw_first_emi)

            next_paid = paid + 1
            monthly_rate = (annual_rate / 100.0) / 12.0
            base_interest = float(int((rem_principal * monthly_rate) + 0.5))

            if next_paid == 1 and first_emi_amt > emi_amt:
                broken_period_interest = first_emi_amt - emi_amt
                next_month_interest = base_interest + broken_period_interest
                prin_paid_this_txn = max(first_emi_amt - next_month_interest, 0.0)
                new_rem_principal = max(rem_principal - prin_paid_this_txn, 0.0)
                new_status = "Open"
            elif next_paid >= total:
                next_month_interest = base_interest
                prin_paid_this_txn = rem_principal
                new_rem_principal = 0.0
                new_status = "Closed"
            else:
                next_month_interest = base_interest
                prin_paid_this_txn = max(emi_amt - next_month_interest, 0.0)
                new_rem_principal = max(rem_principal - prin_paid_this_txn, 0.0)
                new_status = "Open"

            updated_total_interest = round(total_interest_so_far + next_month_interest, 2)
            new_emi_str = f"{next_paid}/{total}"

            ws.cell(row=row_idx, column=5, value=new_rem_principal)
            ws.cell(row=row_idx, column=10, value=today_str)
            ws.cell(row=row_idx, column=11, value=new_emi_str)
            ws.cell(row=row_idx, column=12, value=updated_total_interest)
            ws.cell(row=row_idx, column=13, value=new_status)
            ws.cell(row=row_idx, column=next_due_col, value="-")

            updated_info = {
                "record_no": record_no,
                "mode": "emi_paid",
                "last_paid": today_str,
                "emis_paid": new_emi_str,
                "interest_added": next_month_interest,
                "interest_paid": updated_total_interest,
                "bal_principal": new_rem_principal,
                "status": new_status
            }
            break

    # Append single 14-column transaction log to EMI_History tab
    if updated_info and updated_info.get("status") != "error":
        if "EMI_History" not in wb.sheetnames:
            ws_h = wb.create_sheet(title="EMI_History")
            ws_h.append(LOAN_HISTORY_HEADERS)
            for cell in next(ws_h.iter_rows(min_row=1, max_row=1)):
                cell.font = Font(bold=True)
        else:
            ws_h = wb["EMI_History"]
            for col_idx, h_text in enumerate(LOAN_HISTORY_HEADERS, start=1):
                if ws_h.cell(row=1, column=col_idx).value != h_text:
                    ws_h.cell(row=1, column=col_idx, value=h_text).font = Font(bold=True)

        logged_date_str = updated_info.get("last_paid", today_str)
        try:
            logged_dt = datetime.strptime(logged_date_str[:10], "%Y-%m-%d")
        except ValueError:
            logged_dt = datetime.now()

        pay_id = f"PAY-{max(ws_h.max_row, 1):04d}"
        ws_h.append([
            pay_id,
            record_no,
            loan_type_val,
            lender_val,
            logged_date_str,
            logged_dt.year,
            logged_dt.strftime("%B"),
            updated_info["mode"],
            prin_paid_this_txn,
            updated_info["interest_added"],
            updated_info["bal_principal"],
            float(updated_info.get("foreclosure_fee", 0.0)),
            float(updated_info.get("foreclosure_gst", 0.0)),
            float(updated_info.get("other_charges", 0.0)),
        ])

    wb.save(file_path)
    return updated_info

def save_new_loan(
    loan_type, lender, loan_amt, bal_principal, rate_pct,
    emi_amt, tenure_mos, start_date, last_paid,
    emis_paid, interest_paid=0.0, status="Open",
    gold_items="-", gold_grams="-", land_doc="-"
):
    """Appends a clean 17-column loan record to the 'Loans' tab."""
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb["Loans"]

    for col_idx, header_text in enumerate(LOAN_HEADERS, start=1):
        if ws.cell(row=1, column=col_idx).value != header_text:
            ws.cell(row=1, column=col_idx, value=header_text).font = Font(bold=True)

    existing_count = max(ws.max_row - 1, 0)
    record_no = f"LN-{existing_count + 1:03d}"

    tenure = max(int(tenure_mos or 1), 1)
    paid = int(emis_paid or 0)
    emi_progress = f"{paid}/{tenure}"

    rem_prin = float(bal_principal) if bal_principal is not None and str(bal_principal) != "" else float(loan_amt)
    if paid >= tenure or status == "Closed":
        rem_prin = 0.0
        final_status = "Closed"
    else:
        final_status = "Open"

    g_items = str(gold_items).strip() if loan_type == "Gold Loan" and gold_items else "-"
    g_grams = str(gold_grams).strip() if loan_type == "Gold Loan" and gold_grams else "-"
    l_doc = str(land_doc).strip() if loan_type == "Agriculture Loan" and land_doc else "-"
    calc_bal, calc_int = _compute_reducing_interest_and_balance(loan_amt, rate_pct, emi_amt, paid)
    final_interest_paid = float(interest_paid or 0.0)
    if final_interest_paid <= 0 and float(emi_amt or 0.0) > 0 and paid > 0:
        final_interest_paid = calc_int


    new_row = [
        record_no,
        loan_type,
        lender,
        round(float(loan_amt), 2),
        round(rem_prin, 2),
        round(float(rate_pct or 0), 2),
        round(float(emi_amt or 0), 2),
        tenure,
        start_date,
        last_paid or "-",
        emi_progress,
        round(float(final_interest_paid or 0), 2),
        final_status,
        g_items,
        g_grams,
        l_doc,
        "-"
    ]
    ws.append(new_row)
    _log_initial_loan_history(
        wb, record_no, loan_type, lender, loan_amt, rem_prin, rate_pct,
        emi_amt, paid, final_interest_paid, final_status, start_date, last_paid
    )

    wb.save(file_path)

    return {
        "record_no": record_no,
        "loan_type": loan_type,
        "lender": lender,
        "loan_amt": round(float(loan_amt), 2),
        "bal_principal": round(rem_prin, 2),
        "emis_paid": emi_progress,
        "status": final_status
    }

def update_loan_record(
    record_no, loan_type, lender, loan_amt, bal_principal, rate_pct,
    emi_amt, tenure_mos, start_date, last_paid,
    emis_paid, interest_paid=0.0, status="Open",
    gold_items="-", gold_grams="-", land_doc="-", next_due=None
):
    """Updates an existing 17-column loan row in the 'Loans' tab."""
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb["Loans"]

    for col_idx, header_text in enumerate(LOAN_HEADERS, start=1):
        if ws.cell(row=1, column=col_idx).value != header_text:
            ws.cell(row=1, column=col_idx, value=header_text).font = Font(bold=True)

    tenure = max(int(tenure_mos or 1), 1)
    paid = int(emis_paid or 0)
    is_emi_loan = float(emi_amt or 0) > 0

    rem_prin = float(bal_principal) if bal_principal is not None and str(bal_principal) != "" else float(loan_amt)
    if paid >= tenure or status == "Closed":
        rem_prin = 0.0
        final_status = "Closed"
    else:
        final_status = "Open"

    if is_emi_loan and final_status == "Closed" and paid < tenure:
        emi_progress = f"{paid}/{tenure} (Pre-Closed)"
    else:
        emi_progress = f"{paid}/{tenure}"

    g_items = str(gold_items).strip() if loan_type == "Gold Loan" and gold_items else "-"
    g_grams = str(gold_grams).strip() if loan_type == "Gold Loan" and gold_grams else "-"
    l_doc = str(land_doc).strip() if loan_type == "Agriculture Loan" and land_doc else "-"
    calc_bal, calc_int = _compute_reducing_interest_and_balance(loan_amt, rate_pct, emi_amt, paid)
    final_interest_paid = float(interest_paid or 0.0)
    if final_interest_paid <= 0 and is_emi_loan and paid > 0:
        final_interest_paid = calc_int

    updated_row_data = [
        record_no,
        loan_type,
        lender,
        round(float(loan_amt), 2),
        round(rem_prin, 2),
        round(float(rate_pct or 0), 5),
        round(float(emi_amt or 0), 2),
        tenure,
        start_date,
        last_paid or "-",
        emi_progress,
        round(float(final_interest_paid or 0), 2),
        final_status,
        g_items,
        g_grams,
        l_doc,
        "-"
    ]

    found = False
    for row_idx in range(2, ws.max_row + 1):
        if str(ws.cell(row=row_idx, column=1).value) == record_no:
            if float(emi_amt or 0) <= 0:
                if next_due is None:
                    updated_row_data[-1] = ws.cell(
                        row=row_idx,
                        column=len(LOAN_HEADERS),
                    ).value or "-"
                else:
                    updated_row_data[-1] = next_due or "-"
            for col_idx, val in enumerate(updated_row_data, start=1):
                ws.cell(row=row_idx, column=col_idx, value=val)
            found = True
            break
    
    if found:
      _remove_loan_history(wb, record_no, only_initial=True)
      _log_initial_loan_history(
          wb, record_no, loan_type, lender, loan_amt, rem_prin, rate_pct,
          emi_amt, paid, final_interest_paid, final_status, start_date, last_paid
      )

    wb.save(file_path)
    if not found:
        return None

    return {
        "record_no": record_no,
        "loan_type": loan_type,
        "lender": lender,
        "bal_principal": round(rem_prin, 2),
        "emis_paid": emi_progress,
        "status": final_status
    }

def delete_loan_record(record_no):
    """Deletes a loan row by Record_No from Loans.xlsx."""
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb["Loans"]

    deleted = False
    for row_idx in range(2, ws.max_row + 1):
        if str(ws.cell(row=row_idx, column=1).value) == str(record_no):
            ws.delete_rows(row_idx, 1)
            deleted = True
            break
    if deleted:
      _remove_loan_history(wb, record_no, only_initial=False)

    wb.save(file_path)
    return deleted

def get_loans_summary(year=None):
    """Reads the 'Loans' tab (supporting both old and new short headers) and computes totals."""
    sync_missing_loan_history()
    file_path = get_loan_excel_path()
    wb = openpyxl.load_workbook(file_path, read_only=True)
    ws = wb["Loans"]

    raw_headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
    loans = []
    category_totals = {}
    total_loan_amt = 0.0

    legacy_map = {
        "Interest_Rate": "Rate_Pct",
        "Tenure_Months": "Tenure_Mos",
        "Date_Loan_Taken": "Start_Date",
        "Last_Payment_Date": "Last_Paid",
        "EMIs_Paid_Total": "EMIs_Paid",
        "Total_Interest_Paid": "Interest_Paid",
        "Land_Area_Doc": "Land_Doc"
    }
    normalized_headers = [legacy_map.get(h, h) for h in raw_headers]

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not any(row):
            continue
        row_dict = dict(zip(normalized_headers, row))
        if not row_dict.get("Record_No"):
            continue

        defaults = {
            "Bal_Principal": row_dict.get("Loan_Amt", 0.0),
            "Rate_Pct": 0.0,
            "EMI_Amt": 0.0,
            "Tenure_Mos": 1,
            "Start_Date": "-",
            "Last_Paid": "-",
            "EMIs_Paid": "0/1",
            "Interest_Paid": 0.0,
            "Status": "Open",
            "Gold_Items": "-",
            "Gold_Grams": "-",
            "Land_Doc": "-",
            "Next_Due": "-"
        }
        for k, v in defaults.items():
            if k not in row_dict or row_dict[k] is None:
                row_dict[k] = v

        amt = float(row_dict.get("Loan_Amt") or 0.0)
        ltype = str(row_dict.get("Loan_Type") or "Other")

        emi_str = str(row_dict.get("EMIs_Paid") or "0/1")
        paid_str, _, total_str = emi_str.partition("/")
        paid_clean = paid_str.strip()
        total_clean = total_str.split()[0].strip() if total_str else ""
        paid = int(paid_clean) if paid_clean.isdigit() else 0
        total = int(total_clean) if total_clean.isdigit() else int(row_dict.get("Tenure_Mos") or 1)
        pct_complete = round((paid / max(total, 1)) * 100, 1)

        row_dict["pct_complete"] = pct_complete
        loans.append(row_dict)

        total_loan_amt = round(total_loan_amt + amt, 2)
        category_totals[ltype] = round(category_totals.get(ltype, 0.0) + amt, 2)

    # Runs ONCE after the Loans loop finishes
    yearly_interest_paid = 0.0
    yearly_foreclosure_fee = 0.0
    yearly_foreclosure_gst = 0.0
    yearly_other_charges = 0.0
    yearly_principal_paid = 0.0
    yearly_payment_count = 0

    if year is not None and "EMI_History" in wb.sheetnames:
        ws_hist = wb["EMI_History"]
        hist_headers = [cell.value for cell in next(ws_hist.iter_rows(min_row=1, max_row=1))]
        target_year = int(year)

        for h_row in ws_hist.iter_rows(min_row=2, values_only=True):
            if not h_row or not any(h_row):
                continue
            h_dict = dict(zip(hist_headers, h_row))
            row_year = h_dict.get("Year")
            if row_year is not None and int(float(row_year)) == target_year:
                yearly_interest_paid = round(yearly_interest_paid + float(h_dict.get("Interest_Paid") or 0.0), 2)
                yearly_foreclosure_fee = round(yearly_foreclosure_fee + float(h_dict.get("Foreclosure_Fee") or 0.0), 2)
                yearly_foreclosure_gst = round(yearly_foreclosure_gst + float(h_dict.get("Foreclosure_GST") or 0.0), 2)
                yearly_other_charges = round(yearly_other_charges + float(h_dict.get("Other_Charges") or 0.0), 2)
                yearly_principal_paid = round(yearly_principal_paid + float(h_dict.get("Principal_Paid") or 0.0), 2)
                yearly_payment_count += 1

    yearly_total_charges = round(yearly_foreclosure_fee + yearly_foreclosure_gst + yearly_other_charges, 2)

    wb.close()
    return {
        "file_path": file_path,
        "loan_types": LOAN_TYPES,
        "loans": loans,
        "total_loan_amt": total_loan_amt,
        "category_totals": category_totals,
        "yearly_interest_paid": yearly_interest_paid,
        "yearly_foreclosure_fee": yearly_foreclosure_fee,
        "yearly_foreclosure_gst": yearly_foreclosure_gst,
        "yearly_other_charges": yearly_other_charges,
        "yearly_total_charges": yearly_total_charges,
        "yearly_principal_paid": yearly_principal_paid,
        "yearly_payment_count": yearly_payment_count
    }


# ==========================================
# PHASE 4: MASTER OVERVIEW DASHBOARD DATA
# ==========================================

def get_master_dashboard_data(year=None, month=None):
    """Reads all 12 monthly files in Monthly_Audit/<selected_year>/ for MYR cashflow + INR assets/loans/taxes."""
    now = datetime.now()
    sel_year = int(year) if year else now.year
    months_order = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ]
    sel_month = month if month in months_order else now.strftime("%B")

    year_folder = os.path.join(BASE_DATA_DIR, str(sel_year))
    yearly_monthly_rows = []
    yearly_income = {m: 0.0 for m in months_order}
    yearly_income_inr_map = {m: 0.0 for m in months_order}
    yearly_expenses = {m: 0.0 for m in months_order}
    selected_month_categories = {cat: 0.0 for cat in EXPENSE_CATEGORIES}
    yearly_expense_categories = {cat: 0.0 for cat in EXPENSE_CATEGORIES}
    running_yearly_savings = 0.0

    for m_name in months_order:
        m_path = os.path.join(year_folder, f"{m_name}.xlsx")
        m_inc = 0.0
        m_inc_inr = 0.0
        m_exp = 0.0

        if os.path.exists(m_path):
            m_wb = openpyxl.load_workbook(m_path, read_only=True)

            # 1. Read MYR expenses (currency-specific, with legacy fallback)
            expense_sheet_names = ["expense_MYR"] if "expense_MYR" in m_wb.sheetnames else (["Expenses"] if "Expenses" in m_wb.sheetnames else [])
            for expense_sheet_name in expense_sheet_names:
                ws_e = m_wb[expense_sheet_name]
                e_headers = list(next(ws_e.iter_rows(min_row=1, max_row=1, values_only=True)))
                for r in ws_e.iter_rows(min_row=2, values_only=True):
                    if not r or all(v is None or str(v).strip() == "" for v in r):
                        continue
                    rd = dict(zip(e_headers, r))
                    for cat in EXPENSE_CATEGORIES:
                        val = float(rd.get(cat) or 0.0)
                        m_exp = round(m_exp + val, 2)
                        yearly_expense_categories[cat] = round(yearly_expense_categories[cat] + val, 2)
                        if m_name == sel_month:
                            selected_month_categories[cat] = round(selected_month_categories[cat] + val, 2)

            
            # 2. Read Separate Incomes tabs (income_MYR and income_INR)
            if "income_MYR" in m_wb.sheetnames:
                m_inc = round(sum(float(amt or 0.0) for _, _, _, amt, _ in _read_income_tab_rows(m_wb["income_MYR"], "MYR")), 2)
            if "income_INR" in m_wb.sheetnames:
                m_inc_inr = round(sum(float(amt or 0.0) for _, _, _, amt, _ in _read_income_tab_rows(m_wb["income_INR"], "INR")), 2)

            m_wb.close()



        m_net = round(m_inc - m_exp, 2)
        running_yearly_savings = round(running_yearly_savings + m_net, 2)

        yearly_income[m_name] = m_inc
        yearly_income_inr_map[m_name] = m_inc_inr
        yearly_expenses[m_name] = m_exp
        yearly_monthly_rows.append({
            "month": m_name,
            "earnings": m_inc,
            "expenses": m_exp,
            "net_savings": m_net,
            "running_savings": running_yearly_savings
        })

    yearly_monthly_rows_inr = []
    running_yearly_savings_inr = 0.0
    for m_name in months_order:
        m_inc_i = yearly_income_inr_map.get(m_name, 0.0)
        running_yearly_savings_inr = round(running_yearly_savings_inr + m_inc_i, 2)
        yearly_monthly_rows_inr.append({
            "month": m_name,
            "earnings": m_inc_i,
            "expenses": 0.0,
            "net_savings": m_inc_i,
            "running_savings": running_yearly_savings_inr
        })

    # Selected month summary (MYR & INR separated)
    monthly_income = yearly_income.get(sel_month, 0.0)
    monthly_income_inr = yearly_income_inr_map.get(sel_month, 0.0)
    monthly_expenses = yearly_expenses.get(sel_month, 0.0)
    net_cashflow = round(monthly_income - monthly_expenses, 2)
    savings_rate_pct = round((net_cashflow / monthly_income) * 100, 1) if monthly_income > 0 else 0.0

    # Yearly totals (MYR & INR separated)
    yearly_total_income = round(sum(r["earnings"] for r in yearly_monthly_rows), 2)
    yearly_total_income_inr = round(sum(yearly_income_inr_map.values()), 2)
    yearly_total_expenses = round(sum(r["expenses"] for r in yearly_monthly_rows), 2)
    yearly_net_savings = round(sum(r["net_savings"] for r in yearly_monthly_rows), 2)

    # INR Assets, Loans & Taxes
    loan_data = get_loans_summary(year=sel_year)
    open_loans = [l for l in loan_data.get("loans", []) if str(l.get("Status", "Open")) == "Open"]
    total_active_debt = round(sum(float(l.get("Bal_Principal") or 0.0) for l in open_loans), 2)
    total_original_debt = round(sum(float(l.get("Loan_Amt") or 0.0) for l in open_loans), 2)
    monthly_emi_commitment = round(sum(float(l.get("EMI_Amt") or 0.0) for l in open_loans), 2)
    yearly_interest_paid = loan_data.get("yearly_interest_paid", 0.0)
    yearly_principal_paid = loan_data.get("yearly_principal_paid", 0.0)
    yearly_payment_count = loan_data.get("yearly_payment_count", 0)
    yearly_foreclosure_fee = loan_data.get("yearly_foreclosure_fee", 0.0)
    yearly_foreclosure_gst = loan_data.get("yearly_foreclosure_gst", 0.0)
    yearly_other_charges = loan_data.get("yearly_other_charges", 0.0)
    yearly_total_charges = loan_data.get("yearly_total_charges", 0.0)

    
    land_data = get_lands_summary()
    land_records = land_data.get("records", [])
    total_land_cost_inr = round(sum(float(l.get("Total_Cost") or 0.0) for l in land_records), 2)
    total_land_acres = round(sum(float(l.get("Land_Area_Acres") or 0.0) for l in land_records), 4)
    total_land_cents = round(total_land_acres * 100.0, 2)
    purchased_count = sum(1 for l in land_records if str(l.get("Acquisition_Type", "")) == "Purchased (New)")
    inherited_count = sum(1 for l in land_records if str(l.get("Acquisition_Type", "")) == "Inherited")

    tax_data = get_taxes_summary()
    total_tax_paid_inr = round(float(tax_data.get("grand_total_paid") or 0.0), 2)
    yearly_tax_type_totals = tax_data.get("yearly_type_totals") or {}  # <-- Add this

    available_years = sorted(
        [int(d) for d in os.listdir(BASE_DATA_DIR) if d.isdigit() and os.path.isdir(os.path.join(BASE_DATA_DIR, d))],
        reverse=True
    ) if os.path.exists(BASE_DATA_DIR) else [now.year]
    if sel_year not in available_years:
        available_years.insert(0, sel_year)

    return {
        "file_path": year_folder,
        "selected_year": sel_year,
        "selected_month": sel_month,
        "available_years": available_years,
        "months_order": months_order,
        "current_month": f"{sel_month} {sel_year}",
        # Monthly MYR
        "monthly_income": monthly_income,
        "monthly_expenses": monthly_expenses,
        "net_cashflow": net_cashflow,
        "savings_rate_pct": savings_rate_pct,
        "expense_categories": selected_month_categories,
        "yearly_expense_categories": yearly_expense_categories,
        # Yearly MYR Breakdown & Tally
        "yearly_year": sel_year,
        "yearly_income": yearly_income,
        "yearly_expenses": yearly_expenses,
        "yearly_monthly_rows": yearly_monthly_rows,
        "yearly_total_income": yearly_total_income,
        "yearly_total_expenses": yearly_total_expenses,
        "yearly_net_savings": yearly_net_savings,
        "monthly_income_inr": monthly_income_inr,
        "yearly_income_inr": yearly_income_inr_map,
        "yearly_monthly_rows_inr": yearly_monthly_rows_inr,
        "yearly_total_income_inr": yearly_total_income_inr,
        # INR Assets, Loans & Taxes
        "monthly_emi_commitment": monthly_emi_commitment,
        "total_active_debt": total_active_debt,
        "total_original_debt": total_original_debt,
        "open_loans": open_loans,
        "total_land_cost_inr": total_land_cost_inr,
        "total_land_acres": total_land_acres,
        "total_land_cents": total_land_cents,
        "land_count": len(land_records),
        "purchased_count": purchased_count,
        "inherited_count": inherited_count,
        "total_tax_paid_inr": total_tax_paid_inr,
        "yearly_tax_type_totals": yearly_tax_type_totals,
        "yearly_interest_paid": yearly_interest_paid,
        "yearly_principal_paid": yearly_principal_paid,
        "yearly_payment_count": yearly_payment_count,
        "yearly_interest_paid": yearly_interest_paid,
        "yearly_foreclosure_fee": yearly_foreclosure_fee,
        "yearly_foreclosure_gst": yearly_foreclosure_gst,
        "yearly_other_charges": yearly_other_charges,
        "yearly_total_charges": yearly_total_charges,

    }

# ==========================================
# MODULE 5: FIXED LAND DETAILS MASTER FILE (WITH SAFE MIGRATION)
# ==========================================

LAND_FILE_PATH = os.path.join(BASE_DATA_DIR, "Land_Details.xlsx")

LAND_TYPES = [
    "Agricultural Land",
    "Commercial Land",
    "Residential Land",
    "Other"
]
LAND_ACQUISITION_TYPES = [
    "Purchased (New)",
    "Inherited"
]

LAND_HEADERS = [
    "Land_ID",
    "Land_Type",
    "Acquisition_Type",
    "Land_Seller_Old_Owner",
    "Land_Buyer_New_Owner",
    "Land_Area_Acres",
    "Acct_No_Act",
    "Acct_No_Changed",
    "Survey_No",
    "Register_Date",
    "Register_Charges",
    "Cost_Of_Land_Alone",
    "Cost_Per_Cent",
    "Witness_At_Time_Of_Buy",
    "Register_Office",
    "Land_Value_As_Per_Gov",
    "Reg_Charges_Pct",
    "Other_Expenses",
    "Total_Cost"
]

def _safe_float(val):
    """Extracts the first valid number even from strings like '1.10 Acre (actual 1.08)'."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    match = re.search(r"-?\d+(?:\.\d+)?", str(val).replace(",", ""))
    return float(match.group(0)) if match else 0.0


def _normalize_legacy_land_key(raw_header):
    """Maps your existing yellow Excel headers cleanly to our standard column keys."""
    h = str(raw_header or "").strip().lower()
    if "seller" in h or "old owner" in h:
        return "Land_Seller_Old_Owner"
    if "buyer" in h or "new owner" in h:
        return "Land_Buyer_New_Owner"
    if "area" in h or "acrs" in h or "acres" in h:
        return "Land_Area_Acres"
    if "act" in h:
        return "Acct_No_Act"
    if "change" in h:
        return "Acct_No_Changed"
    if "servey" in h or "survey" in h:
        return "Survey_No"
    if "date" in h:
        return "Register_Date"
    if "register charge" in h and "pct" not in h and "%" not in h:
        return "Register_Charges"
    if "cost of land" in h or "alone" in h:
        return "Cost_Of_Land_Alone"
    if "witness" in h:
        return "Witness_At_Time_Of_Buy"
    if "offcie" in h or "office" in h:
        return "Register_Office"
    if "gov" in h:
        return "Land_Value_As_Per_Gov"
    if h == "charges" or "pct" in h or "%" in h:
        return "Reg_Charges_Pct"
    if "other" in h:
        return "Other_Expenses"
    if "total" in h:
        return "Total_Cost"
    if "per_cent" in h:
        return "Cost_Per_Cent"
    if "type" in h:
        return "Land_Type"
    if "id" in h:
        return "Land_ID"
    return str(raw_header).strip()

def get_land_excel_path():
    
    """Creates Land_Details.xlsx if missing, or safely migrates an existing sheet once."""
    os.makedirs(BASE_DATA_DIR, exist_ok=True)
    if not os.path.exists(LAND_FILE_PATH):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Land_Records"
        ws.append(LAND_HEADERS)
        for cell in ws.iter_rows(min_row=1, max_row=1):
            for c in cell:
                c.font = Font(bold=True)
        wb.save(LAND_FILE_PATH)
        return LAND_FILE_PATH

    # Check if existing workbook needs one-time column alignment migration
    wb = openpyxl.load_workbook(LAND_FILE_PATH)
    ws = wb.active
    current_headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]

    if current_headers != LAND_HEADERS:
        mapped_keys = [_normalize_legacy_land_key(h) for h in current_headers]
        migrated_rows = []

        for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=1):
            if not row or all(v is None or str(v).strip() == "" for v in row):
                continue
            raw_dict = dict(zip(mapped_keys, row))

            acres = round(_safe_float(raw_dict.get("Land_Area_Acres")), 4)
            total_cents = round(acres * 100.0, 4)
            cost_alone = round(_safe_float(raw_dict.get("Cost_Of_Land_Alone")), 2)
            cost_per_cent = round(cost_alone / total_cents, 2) if total_cents > 0 else 0.0
            gov_val = round(_safe_float(raw_dict.get("Land_Value_As_Per_Gov")), 2)
            reg_pct = round(_safe_float(raw_dict.get("Reg_Charges_Pct")), 2)
            reg_chg = round(_safe_float(raw_dict.get("Register_Charges")), 2)
            if reg_chg <= 0 and gov_val > 0 and reg_pct > 0:
                reg_chg = round(gov_val * (reg_pct / 100.0), 2)
            other_exp = round(_safe_float(raw_dict.get("Other_Expenses")), 2)
            total_cost = round(cost_alone + reg_chg + other_exp, 2)


            reg_date_val = raw_dict.get("Register_Date")
            if hasattr(reg_date_val, "strftime"):
                reg_date_str = reg_date_val.strftime("%Y-%m-%d")
            else:
                reg_date_str = str(reg_date_val or "-").split(" ").at(0) if hasattr(str(reg_date_val), "at") else str(reg_date_val or "-").split(" ")[0]

            migrated_rows.append([
                str(raw_dict.get("Land_ID") or f"LND-{idx:03d}"),
                str(raw_dict.get("Land_Type") or "Agricultural Land"),
                str(raw_dict.get("Acquisition_Type") or "Purchased (New)"),
                str(raw_dict.get("Land_Seller_Old_Owner") or "-"),
                str(raw_dict.get("Land_Buyer_New_Owner") or "-"),
                acres,
                str(raw_dict.get("Acct_No_Act") or "-"),
                str(raw_dict.get("Acct_No_Changed") or "-"),
                str(raw_dict.get("Survey_No") or "-"),
                reg_date_str,
                reg_chg,
                cost_alone,
                cost_per_cent,
                str(raw_dict.get("Witness_At_Time_Of_Buy") or "-"),
                str(raw_dict.get("Register_Office") or "-"),
                gov_val,
                reg_pct,
                other_exp,
                total_cost
            ])

        ws.delete_rows(1, ws.max_row)
        ws.append(LAND_HEADERS)
        for cell in ws.iter_rows(min_row=1, max_row=1):
            for c in cell:
                c.font = Font(bold=True)
        for m_row in migrated_rows:
            ws.append(m_row)
        wb.save(LAND_FILE_PATH)

    wb.close()
    return LAND_FILE_PATH

def _build_land_row(land_id, data):
    """
    - Total_Cents = Land_Area_Acres * 100 (1 Acre = 100 Cents)
    - Cost_Per_Cent = Cost_Of_Land_Alone / Total_Cents [excludes reg & other expenses]
    - Register_Charges = entered directly OR auto-calculated from Land_Value_As_Per_Gov * Reg_Charges_Pct%
    - Total_Cost = Cost_Of_Land_Alone + Register_Charges + Other_Expenses
    """
    acres = round(_safe_float(data.get("land_area_acres")), 4)
    total_cents = round(acres * 100.0, 4)

    cost_alone = round(_safe_float(data.get("cost_of_land_alone")), 2)
    cost_per_cent = round(cost_alone / total_cents, 2) if total_cents > 0 else 0.0

    gov_value = round(_safe_float(data.get("land_value_as_per_gov")), 2)
    reg_pct = round(_safe_float(data.get("reg_charges_pct")), 2)
    other_expenses = round(_safe_float(data.get("other_expenses")), 2)

    raw_reg = data.get("register_charges")
    if raw_reg is not None and str(raw_reg) != "" and _safe_float(raw_reg) > 0:
        reg_charges = round(_safe_float(raw_reg), 2)
    else:
        reg_charges = round(gov_value * (reg_pct / 100.0), 2)

    total_cost = round(cost_alone + reg_charges + other_expenses, 2)
    return [
        land_id,
        data.get("land_type", "Agricultural Land"),
        data.get("acquisition_type", "Purchased (New)"),
        data.get("land_seller", "-"),
        data.get("land_buyer", "-"),
        acres,
        data.get("acct_no_act", "-"),
        data.get("acct_no_changed", "-"),
        data.get("survey_no", "-"),
        data.get("register_date", "-"),
        reg_charges,
        cost_alone,
        cost_per_cent,
        data.get("witness", "-"),
        data.get("register_office", "-"),
        gov_value,
        reg_pct,
        other_expenses,
        total_cost
    ], total_cost, cost_per_cent


def save_land_record(data):
    """Appends a new land record to the permanent Land_Details.xlsx file."""
    file_path = get_land_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    for col_idx, header_text in enumerate(LAND_HEADERS, start=1):
        if ws.cell(row=1, column=col_idx).value != header_text:
            ws.cell(row=1, column=col_idx, value=header_text).font = Font(bold=True)

    existing_count = max(ws.max_row - 1, 0)
    land_id = f"LND-{existing_count + 1:03d}"

    new_row, total_cost, cost_per_cent = _build_land_row(land_id, data)
    ws.append(new_row)
    wb.save(file_path)

    return {
        "land_id": land_id,
        "land_type": data.get("land_type"),
        "total_cost": total_cost,
        "cost_per_cent": cost_per_cent
    }

def update_land_record(data):
    """Updates an existing land record in Land_Details.xlsx by Land_ID."""
    file_path = get_land_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    land_id = data.get("land_id")
    updated_row, total_cost, cost_per_cent = _build_land_row(land_id, data)

    found = False
    for row_idx in range(2, ws.max_row + 1):
        if str(ws.cell(row=row_idx, column=1).value) == land_id:
            for col_idx, val in enumerate(updated_row, start=1):
                ws.cell(row=row_idx, column=col_idx, value=val)
            found = True
            break

    wb.save(file_path)
    return {"land_id": land_id, "total_cost": total_cost, "cost_per_cent": cost_per_cent} if found else None

def get_lands_summary():
    
    """Reads all records from Land_Details.xlsx and computes totals by Land_Type."""
    file_path = get_land_excel_path()
    wb = openpyxl.load_workbook(file_path, read_only=True)
    ws = wb.active

    headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
    records = []
    type_totals = {}
    type_acres = {}
    grand_total_cost = 0.0
    grand_gov_value = 0.0
    grand_total_acres = 0.0

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or all(v is None or str(v).strip() == "" for v in row):
            continue
        row_dict = dict(zip(headers, row))
        acres = _safe_float(row_dict.get("Land_Area_Acres"))
        row_dict["Land_Area_Acres"] = acres
        row_dict["Total_Cents"] = round(acres * 100.0, 2)
        records.append(row_dict)

        ltype = str(row_dict.get("Land_Type") or "Other")
        t_cost = _safe_float(row_dict.get("Total_Cost"))
        g_val = _safe_float(row_dict.get("Land_Value_As_Per_Gov"))

        type_totals[ltype] = round(type_totals.get(ltype, 0.0) + t_cost, 2)
        type_acres[ltype] = round(type_acres.get(ltype, 0.0) + acres, 4)
        grand_total_cost = round(grand_total_cost + t_cost, 2)
        grand_gov_value = round(grand_gov_value + g_val, 2)
        grand_total_acres = round(grand_total_acres + acres, 4)

    wb.close()
    return {
        "file_path": file_path,
        "land_types": LAND_TYPES,
        "records": records,
        "type_totals": type_totals,
        "type_acres": type_acres,
        "grand_total_cost": grand_total_cost,
        "grand_gov_value": grand_gov_value,
        "grand_total_acres": grand_total_acres
    }

def delete_land_record(land_id):
    """Deletes a land record row from Land_Details.xlsx by Land_ID."""
    file_path = get_land_excel_path()
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    deleted = False
    for row_idx in range(2, ws.max_row + 1):
        if str(ws.cell(row=row_idx, column=1).value) == str(land_id):
            ws.delete_rows(row_idx, 1)
            deleted = True
            break

    wb.save(file_path)
    return deleted

# ==========================================
# MODULE 6: FIXED PROPERTY TAXES MASTER FILE
# ==========================================

TAX_FILE_PATH = os.path.join(BASE_DATA_DIR, "Property_Taxes.xlsx")
PROPERTY_TAX_TYPES = [
    "Agricultural Land",
    "Commercial Land",
    "Residential / House",
    "Vacant Plot",
    "Other"
]

TAX_HEADERS = [
    "Record_No",
    "Property_Type",
    "Property",
    "Area",
    "From_Date",
    "To_Date",
    "Location",
    "Amt_Paid",
    "Date_Paid",
    "Comments",
    "Due_Date",
    "Assessed_Amt",
    "Penalty_Amt",
    "Outstanding_Amt",
    "Receipt_No",
    "Payment_Channel"
]

_tax_lock = threading.RLock()

def validate_tax_payload(data, is_update=False):
    """Validates API tax input before it reaches Property_Taxes.xlsx."""
    if not isinstance(data, dict):
        raise ValueError("Invalid property tax payload.")

    property_name = str(data.get("property") or "").strip()
    if not is_update and not property_name:
        raise ValueError("Please enter at least the Property Name or Survey No.")

    property_type = str(data.get("property_type") or "").strip()
    if property_type and property_type not in PROPERTY_TAX_TYPES:
        raise ValueError("Please select a valid property type.")

    if "from_date" in data or "to_date" in data:
        from_date = str(data.get("from_date") or "").strip()
        to_date = str(data.get("to_date") or "").strip()
        if from_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", from_date):
            raise ValueError("From Date must use YYYY-MM-DD format.")
        if to_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", to_date):
            raise ValueError("To Date must use YYYY-MM-DD format.")
        if from_date and to_date:
            parsed_from = _parse_date_safe(from_date)
            parsed_to = _parse_date_safe(to_date)
            if not parsed_from or not parsed_to:
                raise ValueError("Please enter valid From and To dates.")
            if parsed_from > parsed_to:
                raise ValueError("From Date cannot be later than To Date.")

    if "date_paid" in data:
        date_paid = str(data.get("date_paid") or "").strip()
        if date_paid and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_paid):
            raise ValueError("Date Paid must use YYYY-MM-DD format.")
        if date_paid and not _parse_date_safe(date_paid):
            raise ValueError("Please enter a valid Date Paid.")

    if "amt_paid" in data:
        raw_amt = str(data.get("amt_paid") or "").strip()
        if raw_amt:
            amount = _parse_tax_amount(raw_amt)
            if amount < 0:
                raise ValueError("Amount Paid cannot be negative.")

    if "due_date" in data:
        due_date = str(data.get("due_date") or "").strip()
        if due_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_date):
            raise ValueError("Due Date must use YYYY-MM-DD format.")
        if due_date and not _parse_date_safe(due_date):
            raise ValueError("Please enter a valid Due Date.")

    for key, label in (
        ("assessed_amt", "Assessed Amount"),
        ("penalty_amt", "Penalty Amount"),
        ("outstanding_amt", "Outstanding Amount"),
    ):
        if key in data:
            raw_value = str(data.get(key) or "").strip()
            if raw_value and _parse_tax_amount(raw_value) < 0:
                raise ValueError(f"{label} cannot be negative.")

    return True

def _normalize_legacy_tax_key(raw_header):
    """Maps existing yellow Excel headers cleanly to our standard tax column keys."""
    h = str(raw_header or "").strip().lower()
    if h in ("id", "record_no", "record no", "sno", "s.no"):
        return "Record_No"
    if "type" in h:
        return "Property_Type"
    if h == "property" or "prop" in h:
        return "Property"
    if "area" in h:
        return "Area"
    if "from" in h:
        return "From_Date"
    if "to" in h:
        return "To_Date"
    if "loc" in h:
        return "Location"
    if "amt" in h or "amount" in h:
        return "Amt_Paid"
    if "date" in h and "paid" in h:
        return "Date_Paid"
    if "comment" in h or "remark" in h:
        return "Comments"
    if "due" in h:
        return "Due_Date"
    if "assess" in h:
        return "Assessed_Amt"
    if "penalty" in h or "interest" in h:
        return "Penalty_Amt"
    if "outstanding" in h or "balance" in h:
        return "Outstanding_Amt"
    if "receipt" in h or "challan" in h:
        return "Receipt_No"
    if "channel" in h or "payment mode" in h:
        return "Payment_Channel"
    return str(raw_header).strip()

def _format_excel_date_str(val):
    if val is None or str(val).strip() == "":
        return "-"
    if hasattr(val, "strftime"):
        return val.strftime("%Y-%m-%d")
    return next(iter(str(val).strip().split(" ")), "-")

def _parse_tax_amount(val):
    """Handles plain numbers (6755), text ('N/A' -> 0.0), and sums ('860+140' -> 1000.0)."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if "+" in text:
        return round(sum(_safe_float(part) for part in text.split("+")), 2)
    return round(_safe_float(text), 2)

def get_tax_excel_path():
    """Returns permanent Property_Taxes.xlsx path, creating or safely migrating it once."""
    with _tax_lock:
        os.makedirs(BASE_DATA_DIR, exist_ok=True)
        if not os.path.exists(TAX_FILE_PATH):
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "TAX_Paid"
            ws.append(TAX_HEADERS)
            for cell in ws.iter_rows(min_row=1, max_row=1):
                for c in cell:
                    c.font = Font(bold=True)
            wb.save(TAX_FILE_PATH)
            return TAX_FILE_PATH

        wb = openpyxl.load_workbook(TAX_FILE_PATH)
        ws = wb.active
        raw_header_tuple = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
        current_headers = [h for h in raw_header_tuple if h is not None and str(h).strip() != ""]

        if current_headers != TAX_HEADERS:
            backup_path = TAX_FILE_PATH + ".pre-tax-migration.bak.xlsx"
            shutil.copy2(TAX_FILE_PATH, backup_path)
            mapped_keys = [_normalize_legacy_tax_key(h) for h in current_headers]
            migrated_rows = []

            for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=1):
                if not row or all(v is None or str(v).strip() == "" for v in row):
                    continue
                raw_dict = dict(zip(mapped_keys, row))
                existing_record_no = str(raw_dict.get("Record_No") or "").strip()
                record_no = existing_record_no if existing_record_no and existing_record_no.lower() not in ("-", "none") else f"TAX-{idx:03d}"
                migrated_rows.append([
                    record_no,
                    str(raw_dict.get("Property_Type") or "Agricultural Land"),
                    str(raw_dict.get("Property") or "-").strip(),
                    str(raw_dict.get("Area") or "-").strip(),
                    _format_excel_date_str(raw_dict.get("From_Date")),
                    _format_excel_date_str(raw_dict.get("To_Date")),
                    str(raw_dict.get("Location") or "-").strip(),
                    _parse_tax_amount(raw_dict.get("Amt_Paid")),
                    _format_excel_date_str(raw_dict.get("Date_Paid")),
                    str(raw_dict.get("Comments") or "-").strip(),
                    _format_excel_date_str(raw_dict.get("Due_Date")),
                    _parse_tax_amount(raw_dict.get("Assessed_Amt")),
                    _parse_tax_amount(raw_dict.get("Penalty_Amt")),
                    _parse_tax_amount(raw_dict.get("Outstanding_Amt")),
                    str(raw_dict.get("Receipt_No") or "-").strip(),
                    str(raw_dict.get("Payment_Channel") or "-").strip()
                ])

            sheet_title = ws.title
            wb.remove(ws)
            new_ws = wb.create_sheet(title=sheet_title)
            new_ws.append(TAX_HEADERS)
            for cell in new_ws.iter_rows(min_row=1, max_row=1):
                for c in cell:
                    c.font = Font(bold=True)
            for m_row in migrated_rows:
                new_ws.append(m_row)
            wb.save(TAX_FILE_PATH)

        wb.close()
        return TAX_FILE_PATH

def _build_tax_row(record_no, data, existing_row=None):
    """Builds a tax row, preserving existing_row values when an optional field is left blank on Edit."""
    old = existing_row or [record_no, "Agricultural Land", "-", "-", "-", "-", "-", 0.0, "-", "-", "-", 0.0, 0.0, 0.0, "-", "-"]

    def pick_str(key, col_idx, default="-"):
        val = str(data.get(key) or "").strip()
        if key in data:
            if key == "property" and not val and existing_row:
                return str(old[col_idx]) if old[col_idx] not in (None, "") else default
            if val and val != "-":
                return val
            return default
        return str(old[col_idx]) if existing_row and old[col_idx] not in (None, "") else default

    raw_amt = data.get("amt_paid")
    if raw_amt is not None and str(raw_amt).strip() != "":
        amt_paid = _parse_tax_amount(raw_amt)
    else:
        amt_paid = 0.0 if existing_row else 0.0

    def pick_amount(key, col_idx):
        raw_value = data.get(key)
        if raw_value is not None and str(raw_value).strip() != "":
            return round(_parse_tax_amount(raw_value), 2)
        if existing_row:
            return round(_safe_float(old[col_idx]), 2)
        return 0.0

    assessed_amt = pick_amount("assessed_amt", 11)
    penalty_amt = pick_amount("penalty_amt", 12)
    outstanding_amt = pick_amount("outstanding_amt", 13)
    if "outstanding_amt" not in data and assessed_amt:
        outstanding_amt = round(max(assessed_amt - amt_paid + penalty_amt, 0), 2)

    return [
        record_no,
        pick_str("property_type", 1, "Agricultural Land"),
        pick_str("property", 2, "-"),
        pick_str("area", 3, "-"),
        pick_str("from_date", 4, "-"),
        pick_str("to_date", 5, "-"),
        pick_str("location", 6, "-"),
        amt_paid,
        pick_str("date_paid", 8, "-"),
        pick_str("comments", 9, "-"),
        pick_str("due_date", 10, "-"),
        assessed_amt,
        penalty_amt,
        outstanding_amt,
        pick_str("receipt_no", 14, "-"),
        pick_str("payment_channel", 15, "-")
    ], amt_paid

def _reject_duplicate_or_overlap(ws, candidate_row, exclude_record_no=None):
    """Rejects exact duplicate payments and overlapping periods for the same property."""
    candidate_record_no = str(candidate_row[0] or "")
    candidate_property = str(candidate_row[2] or "-").strip().lower()
    candidate_type = str(candidate_row[1] or "-").strip().lower()
    candidate_from = _parse_date_safe(candidate_row[4])
    candidate_to = _parse_date_safe(candidate_row[5])
    candidate_paid = _parse_date_safe(candidate_row[8])
    candidate_amount = round(_safe_float(candidate_row[7]), 2)

    for row_idx in range(2, ws.max_row + 1):
        existing_record_no = str(ws.cell(row=row_idx, column=1).value or "")
        if exclude_record_no and existing_record_no == str(exclude_record_no):
            continue
        if not existing_record_no:
            continue

        existing_property = str(ws.cell(row=row_idx, column=3).value or "-").strip().lower()
        existing_type = str(ws.cell(row=row_idx, column=2).value or "-").strip().lower()
        existing_amount = round(_safe_float(ws.cell(row=row_idx, column=8).value), 2)
        existing_from = _parse_date_safe(ws.cell(row=row_idx, column=5).value)
        existing_to = _parse_date_safe(ws.cell(row=row_idx, column=6).value)
        existing_paid = _parse_date_safe(ws.cell(row=row_idx, column=9).value)

        same_property = candidate_property == existing_property
        same_type = candidate_type == existing_type
        if not same_property:
            continue

        exact_duplicate = (
            same_type
            and candidate_amount == existing_amount
            and candidate_paid == existing_paid
            and candidate_from == existing_from
            and candidate_to == existing_to
        )
        if exact_duplicate:
            raise ValueError(f"A tax payment already exists for this property and period ({existing_record_no}).")

        if candidate_from and candidate_to and existing_from and existing_to:
            periods_overlap = candidate_from <= existing_to and existing_from <= candidate_to
            if periods_overlap:
                raise ValueError(f"This period overlaps an existing tax payment ({existing_record_no}).")

def _log_tax_history(wb, action, record_no, previous_row=None, new_row=None):
    """Appends a workbook change-history entry for tax creates, updates, and deletes."""
    sheet_name = "Tax_History"
    ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.create_sheet(title=sheet_name)
    if ws.max_row == 1 and ws.max_column == 1 and ws["A1"].value is None:
        ws.append(["Timestamp", "Action", "Record_No", "Previous_Row", "New_Row"])
        for cell in next(ws.iter_rows(min_row=1, max_row=1)):
            cell.font = Font(bold=True)
    ws.append([
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        action,
        str(record_no),
        json.dumps(previous_row, ensure_ascii=False) if previous_row is not None else "",
        json.dumps(new_row, ensure_ascii=False) if new_row is not None else ""
    ])

def save_tax_record(data):
    """Appends a new property tax record to Property_Taxes.xlsx."""
    validate_tax_payload(data)
    with _tax_lock:
        file_path = get_tax_excel_path()
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active

        existing_nums = []
        occupied_ids = set()
        for r in range(2, ws.max_row + 1):
            val = str(ws.cell(row=r, column=1).value or "")
            occupied_ids.add(val)
            if val.startswith("TAX-"):
                try:
                    existing_nums.append(int(val.removeprefix("TAX-")))
                except ValueError:
                    pass

        next_num = (max(existing_nums) + 1) if existing_nums else 1
        record_no = f"TAX-{next_num:03d}"
        while record_no in occupied_ids:
            next_num += 1
            record_no = f"TAX-{next_num:03d}"

        new_row, amt_paid = _build_tax_row(record_no, data)
        _reject_duplicate_or_overlap(ws, new_row)
        ws.append(new_row)
        _log_tax_history(wb, "CREATE", record_no, new_row=new_row)
        wb.save(file_path)
        wb.close()

        return {"record_no": record_no, "property": data.get("property"), "amt_paid": amt_paid}
def update_tax_record(data):
    """Updates an existing property tax record in Property_Taxes.xlsx without overwriting blank optional fields."""
    validate_tax_payload(data, is_update=True)
    with _tax_lock:
        file_path = get_tax_excel_path()
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active

        record_no = data.get("record_no")
        found = False
        amt_paid = 0.0

        for row_idx in range(2, ws.max_row + 1):
            if str(ws.cell(row=row_idx, column=1).value) == str(record_no):
                existing_row = [ws.cell(row=row_idx, column=c).value for c in range(1, len(TAX_HEADERS) + 1)]
                updated_row, amt_paid = _build_tax_row(record_no, data, existing_row=existing_row)
                _reject_duplicate_or_overlap(ws, updated_row, exclude_record_no=str(record_no))
                for col_idx, val in enumerate(updated_row, start=1):
                    ws.cell(row=row_idx, column=col_idx, value=val)
                _log_tax_history(wb, "UPDATE", record_no, previous_row=existing_row, new_row=updated_row)
                found = True
                break

        if found:
            wb.save(file_path)
        wb.close()
        return {"record_no": record_no, "amt_paid": amt_paid} if found else None
    
def delete_tax_record(record_no):
    """Deletes a property tax record row from Property_Taxes.xlsx by Record_No."""
    with _tax_lock:
        file_path = get_tax_excel_path()
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active

        deleted = False
        for row_idx in range(2, ws.max_row + 1):
            if str(ws.cell(row=row_idx, column=1).value) == str(record_no):
                deleted_row = [ws.cell(row=row_idx, column=c).value for c in range(1, len(TAX_HEADERS) + 1)]
                ws.delete_rows(row_idx, 1)
                _log_tax_history(wb, "DELETE", record_no, previous_row=deleted_row)
                deleted = True
                break

        if deleted:
            wb.save(file_path)
        wb.close()
        return deleted

def get_taxes_summary():
    """Reads all records from Property_Taxes.xlsx and computes totals by Property_Type and Year."""
    with _tax_lock:
        file_path = get_tax_excel_path()
        wb = openpyxl.load_workbook(file_path, read_only=True)
        ws = wb.active

        headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        records = []
        type_totals = {}
        yearly_totals = {}
        yearly_type_totals = {}
        grand_total_paid = 0.0

        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or all(v is None or str(v).strip() == "" for v in row):
                continue
            row_dict = dict(zip(headers, row))
            amt = _safe_float(row_dict.get("Amt_Paid"))
            row_dict["Amt_Paid"] = amt
            paid_date = _parse_date_safe(row_dict.get("Date_Paid"))
            row_dict["Date_Paid"] = paid_date.strftime("%Y-%m-%d") if paid_date else "-"
            for date_key in ("From_Date", "To_Date", "Due_Date"):
                parsed_date = _parse_date_safe(row_dict.get(date_key))
                row_dict[date_key] = parsed_date.strftime("%Y-%m-%d") if parsed_date else "-"
            for amount_key in ("Amt_Paid", "Assessed_Amt", "Penalty_Amt", "Outstanding_Amt"):
                row_dict[amount_key] = round(_parse_tax_amount(row_dict.get(amount_key)), 2)
            records.append(row_dict)

            ptype = str(row_dict.get("Property_Type") or "Other")
            type_totals[ptype] = round(type_totals.get(ptype, 0.0) + amt, 2)

            yr = paid_date.strftime("%Y") if paid_date else "Other"
            yearly_totals[yr] = round(yearly_totals.get(yr, 0.0) + amt, 2)
            if yr not in yearly_type_totals:
                yearly_type_totals[yr] = {}
            yearly_type_totals[yr][ptype] = round(yearly_type_totals[yr].get(ptype, 0.0) + amt, 2)
            grand_total_paid = round(grand_total_paid + amt, 2)

        wb.close()
        return {
            "file_path": file_path,
            "property_tax_types": PROPERTY_TAX_TYPES,
            "records": records,
            "type_totals": type_totals,
            "yearly_totals": yearly_totals,
            "yearly_type_totals": yearly_type_totals,
            "grand_total_paid": grand_total_paid
        }

# ==========================================================
# MODULE : PDF / EXCEL STATEMENT GENERATOR
# ==========================================================

def _resolve_statement_periods(year=None, month=None, range_type="month", from_date=None, to_date=None):
    """Resolves (year, month_name) list, exact [start_date, end_date] filter bounds, and human label."""
    now = datetime.now()
    sel_year = int(year) if year else now.year
    months_order = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ]
    sel_month = month if month in months_order else now.strftime("%B")
    sel_m_idx = months_order.index(sel_month)
    rtype = (range_type or "month").strip().lower()

    target_periods = []
    start_dt = None
    end_dt = None

    if rtype == "custom" and from_date and to_date:
        d1 = datetime.strptime(from_date[:10], "%Y-%m-%d").date()
        d2 = datetime.strptime(to_date[:10], "%Y-%m-%d").date()
        if d1 > d2:
            d1, d2 = d2, d1
        start_dt, end_dt = d1, d2
        cur_y, cur_m = d1.year, d1.month
        while (cur_y, cur_m) <= (d2.year, d2.month):
            target_periods.append((cur_y, months_order[cur_m - 1]))
            cur_m += 1
            if cur_m > 12:
                cur_m = 1
                cur_y += 1
        period_label = f"Custom Range: {d1.strftime('%d %b %Y')} – {d2.strftime('%d %b %Y')}"
    elif rtype == "2m":
        for offset in (-1, 0):
            total_m = (sel_year * 12 + sel_m_idx) + offset
            target_periods.append((total_m // 12, months_order[total_m % 12]))
        first_y, first_m = target_periods[0]
        period_label = f"Last 2 Months ({first_m} {first_y} – {sel_month} {sel_year})"
    elif rtype == "3m":
        for offset in (-2, -1, 0):
            total_m = (sel_year * 12 + sel_m_idx) + offset
            target_periods.append((total_m // 12, months_order[total_m % 12]))
        first_y, first_m = target_periods[0]
        period_label = f"Last 3 Months ({first_m} {first_y} – {sel_month} {sel_year})"
    elif rtype == "quarter":
        q_num = (sel_m_idx // 3) + 1
        q_start = (q_num - 1) * 3
        for m_i in range(q_start, q_start + 3):
            target_periods.append((sel_year, months_order[m_i]))
        period_label = f"Q{q_num} {sel_year} ({months_order[q_start]} – {months_order[q_start + 2]} {sel_year})"
    elif rtype == "year":
        for m_name in months_order:
            target_periods.append((sel_year, m_name))
        period_label = f"Full Year {sel_year} (January – December {sel_year})"
    else:
        target_periods.append((sel_year, sel_month))
        period_label = f"{sel_month} {sel_year}"

    return target_periods, start_dt, end_dt, period_label

def get_statement_report_data(module="expenses", year=None, month=None, range_type="month", from_date=None, to_date=None):
    """Generates standardized A4 statements for supported finance modules."""
    now = datetime.now()
    mod = (module or "expenses").strip().lower()
    target_periods, start_dt, end_dt, period_label = _resolve_statement_periods(
        year=year, month=month, range_type=range_type, from_date=from_date, to_date=to_date
    )

    month_count = len(target_periods)
    is_compact_rollup = month_count > 2
    years_spanned = sorted(list({yr for yr, _ in target_periods}))
    is_multi_year = len(years_spanned) > 1

    base_payload = {
        "module": mod,
        "period_label": period_label,
        "generated_at": now.strftime("%d %b %Y, %I:%M %p"),
        "month_count": month_count,
        "is_compact_rollup": is_compact_rollup,
        "is_multi_year": is_multi_year,
    }

    # ==========================================================
    # MODULE 1: DAILY EXPENSES (MYR)
    # ==========================================================
    if mod == "expenses":
        category_totals = {cat: 0.0 for cat in EXPENSE_CATEGORIES}
        daily_rows = []
        monthly_rollup = []
        yearly_rollup_map = {yr: {"year": yr, "total": 0.0, "active_months": 0} for yr in years_spanned}
        cumulative_total = 0.0

        for yr, m_name in target_periods:
            date_str = resolve_period_date_str(yr, m_name)
            file_path = get_current_excel_path(date_str)
            m_total = 0.0

            if os.path.exists(file_path):
                wb = openpyxl.load_workbook(file_path, read_only=True)
                expense_sheet_name = "expense_MYR" if "expense_MYR" in wb.sheetnames else ("Expenses" if "Expenses" in wb.sheetnames else None)
                if expense_sheet_name:
                    ws_e = wb[expense_sheet_name]
                    e_headers = list(next(ws_e.iter_rows(min_row=1, max_row=1, values_only=True)))
                    for r in ws_e.iter_rows(min_row=2, values_only=True):
                        if not r or all(v is None or str(v).strip() == "" for v in r):
                            continue
                        rd = dict(zip(e_headers, r))
                        row_date_str = str(rd.get("Date") or "").strip()
                        if not row_date_str or row_date_str.upper().startswith("TOTAL"):
                            continue

                        if start_dt and end_dt:
                            try:
                                row_dt = datetime.strptime(row_date_str[:10], "%Y-%m-%d").date()
                                if row_dt < start_dt or row_dt > end_dt:
                                    continue
                            except ValueError:
                                continue

                        day_cats = {}
                        day_sum = 0.0
                        for cat in EXPENSE_CATEGORIES:
                            val = round(float(rd.get(cat) or 0.0), 2)
                            day_cats[cat] = val
                            day_sum = round(day_sum + val, 2)
                            category_totals[cat] = round(category_totals[cat] + val, 2)

                        if day_sum > 0:
                            m_total = round(m_total + day_sum, 2)
                            cumulative_total = round(cumulative_total + day_sum, 2)
                            daily_rows.append({
                                "period": f"{m_name[:3]} {yr}",
                                "date": row_date_str,
                                "categories": day_cats,
                                "day_total": day_sum,
                                "cumulative_total": cumulative_total,
                            })
                wb.close()

            monthly_rollup.append({
                "period": f"{m_name} {yr}",
                "year": yr,
                "month_total": m_total,
                "cumulative_total": cumulative_total,
            })
            yearly_rollup_map[yr]["total"] = round(yearly_rollup_map[yr]["total"] + m_total, 2)
            if m_total > 0:
                yearly_rollup_map[yr]["active_months"] += 1

        yearly_rollup = []
        cum_yr = 0.0
        for yr in years_spanned:
            info = yearly_rollup_map[yr]
            cum_yr = round(cum_yr + info["total"], 2)
            avg_m = round(info["total"] / max(info["active_months"], 1), 2)
            yearly_rollup.append({
                "year": yr,
                "year_total": info["total"],
                "active_months": info["active_months"],
                "monthly_avg": avg_m,
                "cumulative_total": cum_yr,
            })

        active_categories = [c for c in EXPENSE_CATEGORIES if category_totals.get(c, 0.0) > 0]
        if not active_categories:
            active_categories = list(EXPENSE_CATEGORIES)

        # Find Top Spending Category for KPI Box 3
        sorted_cats = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)
        top_cat_name, top_cat_amt = sorted_cats[0] if sorted_cats and sorted_cats[0][1] > 0 else ("None", 0.0)
        top_cat_pct = round((top_cat_amt / cumulative_total) * 100, 1) if cumulative_total > 0 else 0.0


        

        base_payload.update({
            "module_title": "1. DAILY EXPENSES STATEMENT",
            "currency_label": "MYR (RM)",
            "grand_total_myr": cumulative_total,
            "avg_per_month_myr": round(cumulative_total / max(month_count, 1), 2),
            "top_cat_name": top_cat_name,
            "top_cat_amt": top_cat_amt,
            "top_cat_pct": top_cat_pct,
            "active_categories": active_categories,
            "category_totals": category_totals,
            "daily_rows": daily_rows,
            "monthly_rollup": monthly_rollup,
            "yearly_rollup": yearly_rollup,
        })
        return base_payload
    
    # ==========================================================
    # MODULE 2: INCOMES (MYR & INR)
    # ==========================================================
    elif mod == "incomes":
        source_map = {}  # key: (income_type, currency)
        ledger_rows = []
        monthly_rollup = []
        yearly_rollup_map = {
            yr: {"year": yr, "myr": 0.0, "inr": 0.0, "count": 0}
            for yr in years_spanned
        }

        cum_myr = 0.0
        cum_inr = 0.0

        for yr, m_name in target_periods:
            date_str = resolve_period_date_str(yr, m_name)
            file_path = get_current_excel_path(date_str)
            m_myr = 0.0
            m_inr = 0.0

            if os.path.exists(file_path):
                wb = openpyxl.load_workbook(file_path, read_only=True)
                for sheet_name, default_curr in (("income_MYR", "MYR"), ("income_INR", "INR")):
                    if sheet_name not in wb.sheetnames:
                        continue
                    for r in _read_income_tab_rows(wb[sheet_name], default_curr):
                        recv_date_str, row_id, inc_type, amt, curr = r
                        if start_dt and end_dt:
                            try:
                                recv_dt = datetime.strptime(recv_date_str[:10], "%Y-%m-%d").date()
                                if recv_dt < start_dt or recv_dt > end_dt:
                                    continue
                            except ValueError:
                                continue

                        if curr == "INR":
                            m_inr = round(m_inr + amt, 2)
                            cum_inr = round(cum_inr + amt, 2)
                        else:
                            curr = "MYR"
                            m_myr = round(m_myr + amt, 2)
                            cum_myr = round(cum_myr + amt, 2)

                        key = (inc_type, curr)
                        if key not in source_map:
                            source_map[key] = {
                                "income_type": inc_type,
                                "currency": curr,
                                "count": 0,
                                "total": 0.0,
                            }
                        source_map[key]["count"] += 1
                        source_map[key]["total"] = round(source_map[key]["total"] + amt, 2)

                        yearly_rollup_map[yr]["count"] += 1
                        ledger_rows.append({
                            "period": f"{m_name[:3]} {yr}",
                            "id": row_id,
                            "income_type": inc_type,
                            "currency": curr,
                            "amount": amt,
                            "date_received": recv_date_str,
                            "cum_myr": cum_myr,
                            "cum_inr": cum_inr,
                        })
                wb.close()

            monthly_rollup.append({
                "period": f"{m_name} {yr}",
                "year": yr,
                "month_myr": m_myr,
                "cum_myr": cum_myr,
                "month_inr": m_inr,
                "cum_inr": cum_inr,
            })
            yearly_rollup_map[yr]["myr"] = round(yearly_rollup_map[yr]["myr"] + m_myr, 2)
            yearly_rollup_map[yr]["inr"] = round(yearly_rollup_map[yr]["inr"] + m_inr, 2)

        # Sort combined MYR + INR ledger rows chronologically and compute true running cumulative totals
        ledger_rows.sort(key=lambda x: (x["date_received"], x["id"]))
        run_myr = 0.0
        run_inr = 0.0
        for row in ledger_rows:
            if row["currency"] == "INR":
                run_inr = round(run_inr + row["amount"], 2)
            else:
                run_myr = round(run_myr + row["amount"], 2)
            row["cum_myr"] = run_myr
            row["cum_inr"] = run_inr

        # Sort source breakdown: MYR first (descending), then INR (descending)
        source_breakdown = sorted(
            source_map.values(),
            key=lambda x: (0 if x["currency"] == "MYR" else 1, -x["total"])
        )
        for item in source_breakdown:
            denom = cum_myr if item["currency"] == "MYR" else cum_inr
            item["share_pct"] = round((item["total"] / denom) * 100, 1) if denom > 0 else 0.0

        # Top source (by entry count, tie-broken by amount)
        if source_breakdown:
            top_src = max(source_breakdown, key=lambda x: (x["count"], x["total"]))
            top_source_label = f"{top_src['income_type']} ({top_src['currency']})"
            top_source_note = (
                f"{'RM' if top_src['currency'] == 'MYR' else '₹'} {top_src['total']:,.2f} · "
                f"{top_src['count']} entr{'y' if top_src['count'] == 1 else 'ies'}"
            )
        else:
            top_source_label = "None"
            top_source_note = "No entries in range"

        yearly_rollup = []
        cum_yr_myr = 0.0
        cum_yr_inr = 0.0
        for yr in years_spanned:
            info = yearly_rollup_map[yr]
            cum_yr_myr = round(cum_yr_myr + info["myr"], 2)
            cum_yr_inr = round(cum_yr_inr + info["inr"], 2)
            yearly_rollup.append({
                "year": yr,
                "count": info["count"],
                "year_myr": info["myr"],
                "cum_myr": cum_yr_myr,
                "year_inr": info["inr"],
                "cum_inr": cum_yr_inr,
            })

        # Read active FX rate from fx_rate_cache.json for optional reference note
        fx_rate = 22.54
        fx_path = os.path.join(BASE_DATA_DIR, "fx_rate_cache.json")
        if os.path.exists(fx_path):
            try:
                import json
                with open(fx_path, "r", encoding="utf-8") as f:
                    fx_data = json.load(f)
                    if float(fx_data.get("myr_to_inr") or 0) > 0:
                        fx_rate = float(fx_data["myr_to_inr"])
            except Exception:
                pass

        combined_equiv_myr = round(cum_myr + (cum_inr / fx_rate), 2)
        combined_equiv_inr = round(cum_inr + (cum_myr * fx_rate), 2)

        base_payload.update({
            "module_title": "2. INCOMES STATEMENT (MYR & INR)",
            "currency_label": "MYR (RM) & INR (₹)",
            "grand_total_myr": cum_myr,
            "grand_total_inr": cum_inr,
            "total_entries": len(ledger_rows),
            "top_source_label": top_source_label,
            "top_source_note": top_source_note,
            "fx_rate": fx_rate,
            "combined_equiv_myr": combined_equiv_myr,
            "combined_equiv_inr": combined_equiv_inr,
            "source_breakdown": source_breakdown,
            "ledger_rows": ledger_rows,
            "monthly_rollup": monthly_rollup,
            "yearly_rollup": yearly_rollup,
        })
        return base_payload

    elif mod == "loans":
        loan_summary = get_loans_summary()
        file_path = loan_summary["file_path"]
        months_order = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ]
        target_period_keys = set(target_periods)
        history_rows = []
        monthly_totals = {
            (yr, month_name): {
                "year": yr,
                "month": month_name,
                "count": 0,
                "principal_paid": 0.0,
                "interest_paid": 0.0,
                "total_paid": 0.0,
            }
            for yr, month_name in target_periods
        }

        wb = openpyxl.load_workbook(file_path, read_only=True)
        try:
            if "EMI_History" in wb.sheetnames:
                ws_history = wb["EMI_History"]
                headers = list(next(ws_history.iter_rows(min_row=1, max_row=1, values_only=True)))

                for values in ws_history.iter_rows(min_row=2, values_only=True):
                    if not values or not any(value is not None for value in values):
                        continue

                    row = dict(zip(headers, values))
                    payment_date = _parse_date_safe(row.get("Payment_Date"))
                    if not payment_date:
                        continue

                    if start_dt and end_dt:
                        if payment_date < start_dt or payment_date > end_dt:
                            continue
                    elif (payment_date.year, months_order[payment_date.month - 1]) not in target_period_keys:
                        continue

                    month_key = (payment_date.year, months_order[payment_date.month - 1])
                    principal_paid = round(float(row.get("Principal_Paid") or 0.0), 2)
                    interest_paid = round(float(row.get("Interest_Paid") or 0.0), 2)
                    total_paid = round(principal_paid + interest_paid, 2)
                    raw_mode = str(row.get("Mode") or "payment")
                    mode_labels = {
                        "emi_paid": "EMI Payment",
                        "bullet_settled": "Bullet Settlement",
                        "bullet_renewed": "Bullet Renewal",
                        "initial_emi": "Prior EMI (Backfilled)",
                        "initial_bullet_settled": "Prior Bullet Settlement (Backfilled)",
                        "initial_bullet_renewed": "Prior Bullet Renewal (Backfilled)",
                    }

                    history_rows.append({
                        "payment_date": payment_date.strftime("%Y-%m-%d"),
                        "payment_id": str(row.get("Payment_ID") or "-"),
                        "record_no": str(row.get("Record_No") or "-"),
                        "loan_type": str(row.get("Loan_Type") or "-"),
                        "lender": str(row.get("Lender") or "-"),
                        "mode": mode_labels.get(raw_mode, raw_mode.replace("_", " ").title()),
                        "principal_paid": principal_paid,
                        "interest_paid": interest_paid,
                        "total_paid": total_paid,
                        "remaining_balance": round(float(row.get("Remaining_Balance") or 0.0), 2),
                        "is_backfilled": raw_mode.startswith("initial_"),
                    })

                    monthly = monthly_totals[month_key]
                    monthly["count"] += 1
                    monthly["principal_paid"] = round(monthly["principal_paid"] + principal_paid, 2)
                    monthly["interest_paid"] = round(monthly["interest_paid"] + interest_paid, 2)
                    monthly["total_paid"] = round(monthly["total_paid"] + total_paid, 2)
        finally:
            wb.close()

        history_rows.sort(key=lambda row: (row["payment_date"], row["payment_id"]))
        total_principal_paid = round(sum(row["principal_paid"] for row in history_rows), 2)
        total_interest_paid = round(sum(row["interest_paid"] for row in history_rows), 2)
        total_paid = round(total_principal_paid + total_interest_paid, 2)

        monthly_rollup = []
        cumulative_paid = 0.0
        yearly_totals = {}
        for (yr, month_name), monthly in monthly_totals.items():
            cumulative_paid = round(cumulative_paid + monthly["total_paid"], 2)
            monthly_rollup.append({
                **monthly,
                "period": f"{month_name} {yr}",
                "cumulative_paid": cumulative_paid,
            })

            yearly = yearly_totals.setdefault(yr, {
                "year": yr,
                "count": 0,
                "principal_paid": 0.0,
                "interest_paid": 0.0,
                "total_paid": 0.0,
            })
            yearly["count"] += monthly["count"]
            yearly["principal_paid"] = round(yearly["principal_paid"] + monthly["principal_paid"], 2)
            yearly["interest_paid"] = round(yearly["interest_paid"] + monthly["interest_paid"], 2)
            yearly["total_paid"] = round(yearly["total_paid"] + monthly["total_paid"], 2)

        yearly_rollup = []
        cumulative_yearly_paid = 0.0
        for year_row in (yearly_totals[yr] for yr in sorted(yearly_totals)):
            cumulative_yearly_paid = round(cumulative_yearly_paid + year_row["total_paid"], 2)
            yearly_rollup.append({
                **year_row,
                "cumulative_paid": cumulative_yearly_paid,
            })

        snapshot_loans = []
        total_borrowed = 0.0
        current_balance = 0.0
        open_loan_count = 0
        closed_loan_count = 0
        for loan in loan_summary["loans"]:
            loan_amount = round(float(loan.get("Loan_Amt") or 0.0), 2)
            status = str(loan.get("Status") or "Open")
            is_closed = status == "Closed"
            balance_value = loan.get("Bal_Principal")
            balance = 0.0 if is_closed else round(
                float(loan_amount if balance_value is None or str(balance_value).strip() == "" else balance_value), 2
            )
            total_borrowed = round(total_borrowed + loan_amount, 2)
            if is_closed:
                closed_loan_count += 1
            else:
                open_loan_count += 1
                current_balance = round(current_balance + balance, 2)

            snapshot_loans.append({
                "record_no": str(loan.get("Record_No") or "-"),
                "loan_type": str(loan.get("Loan_Type") or "-"),
                "lender": str(loan.get("Lender") or "-"),
                "loan_amount": loan_amount,
                "remaining_principal": balance,
                "emi_amount": round(float(loan.get("EMI_Amt") or 0.0), 2),
                "emis_paid": str(loan.get("EMIs_Paid") or "-"),
                "status": status,
            })

        base_payload.update({
            "module_title": "3. LOANS & EMI STATEMENT (INR)",
            "currency_label": "INR (₹)",
            "total_paid": total_paid,
            "total_principal_paid": total_principal_paid,
            "total_interest_paid": total_interest_paid,
            "payment_count": len(history_rows),
            "history_rows": history_rows,
            "monthly_rollup": monthly_rollup,
            "yearly_rollup": yearly_rollup,
            "snapshot_date": now.strftime("%d %b %Y"),
            "snapshot_loans": snapshot_loans,
            "snapshot_total_borrowed": total_borrowed,
            "snapshot_current_balance": current_balance,
            "snapshot_open_count": open_loan_count,
            "snapshot_closed_count": closed_loan_count,
            "has_backfilled_rows": any(row["is_backfilled"] for row in history_rows),
        })
        return base_payload

    elif mod == "land_taxes":
        months_order = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ]
        target_period_keys = set(target_periods)
        land_summary = get_lands_summary()
        tax_summary = get_taxes_summary()
        snapshot_land_records = []
        land_activity_rows = []
        tax_activity_rows = []
        monthly_totals = {
            (yr, month_name): {
                "year": yr,
                "month": month_name,
                "land_count": 0,
                "land_acres": 0.0,
                "land_cost": 0.0,
                "tax_count": 0,
                "tax_paid": 0.0,
            }
            for yr, month_name in target_periods
        }

        def date_is_in_period(parsed_date):
            if start_dt and end_dt:
                return start_dt <= parsed_date <= end_dt
            return (parsed_date.year, months_order[parsed_date.month - 1]) in target_period_keys

        snapshot_land_acres = 0.0
        snapshot_land_cost = 0.0
        snapshot_land_gov_value = 0.0
        undated_land_count = 0
        undated_land_cost = 0.0
        for record in land_summary["records"]:
            registered_date = _parse_date_safe(record.get("Register_Date"))
            land_id = str(record.get("Land_ID") or "-")
            land_type = str(record.get("Land_Type") or "Other")
            acquisition_type = str(record.get("Acquisition_Type") or "-")
            area_acres = round(_safe_float(record.get("Land_Area_Acres")), 4)
            total_cost = round(_safe_float(record.get("Total_Cost")), 2)
            gov_value = round(_safe_float(record.get("Land_Value_As_Per_Gov")), 2)
            register_office = str(record.get("Register_Office") or "-")

            snapshot_land_acres = round(snapshot_land_acres + area_acres, 4)
            snapshot_land_cost = round(snapshot_land_cost + total_cost, 2)
            snapshot_land_gov_value = round(snapshot_land_gov_value + gov_value, 2)
            snapshot_land_records.append({
                "land_id": land_id,
                "land_type": land_type,
                "acquisition_type": acquisition_type,
                "register_date": registered_date.strftime("%Y-%m-%d") if registered_date else "-",
                "area_acres": area_acres,
                "total_cost": total_cost,
                "gov_value": gov_value,
                "register_office": register_office,
            })

            if not registered_date:
                undated_land_count += 1
                undated_land_cost = round(undated_land_cost + total_cost, 2)
                continue
            if not date_is_in_period(registered_date):
                continue

            month_key = (registered_date.year, months_order[registered_date.month - 1])
            land_activity_rows.append({
                "register_date": registered_date.strftime("%Y-%m-%d"),
                "land_id": land_id,
                "land_type": land_type,
                "acquisition_type": acquisition_type,
                "area_acres": area_acres,
                "total_cost": total_cost,
                "gov_value": gov_value,
                "register_office": register_office,
            })
            monthly = monthly_totals[month_key]
            monthly["land_count"] += 1
            monthly["land_acres"] = round(monthly["land_acres"] + area_acres, 4)
            monthly["land_cost"] = round(monthly["land_cost"] + total_cost, 2)

        snapshot_tax_total = 0.0
        undated_tax_count = 0
        undated_tax_total = 0.0
        for record in tax_summary["records"]:
            amount = round(_safe_float(record.get("Amt_Paid")), 2)
            snapshot_tax_total = round(snapshot_tax_total + amount, 2)
            paid_date = _parse_date_safe(record.get("Date_Paid"))
            if not paid_date:
                undated_tax_count += 1
                undated_tax_total = round(undated_tax_total + amount, 2)
                continue
            if not date_is_in_period(paid_date):
                continue

            month_key = (paid_date.year, months_order[paid_date.month - 1])
            tax_activity_rows.append({
                "date_paid": paid_date.strftime("%Y-%m-%d"),
                "record_no": str(record.get("Record_No") or "-"),
                "property_type": str(record.get("Property_Type") or "Other"),
                "property": str(record.get("Property") or "-"),
                "period": f"{_format_excel_date_str(record.get('From_Date'))} – {_format_excel_date_str(record.get('To_Date'))}",
                "location": str(record.get("Location") or "-"),
                "amount": amount,
                "comments": str(record.get("Comments") or "-"),
            })
            monthly = monthly_totals[month_key]
            monthly["tax_count"] += 1
            monthly["tax_paid"] = round(monthly["tax_paid"] + amount, 2)

        land_activity_rows.sort(key=lambda row: (row["register_date"], row["land_id"]))
        tax_activity_rows.sort(key=lambda row: (row["date_paid"], row["record_no"]))
        total_land_cost = round(sum(row["total_cost"] for row in land_activity_rows), 2)
        total_land_acres = round(sum(row["area_acres"] for row in land_activity_rows), 4)
        total_tax_paid = round(sum(row["amount"] for row in tax_activity_rows), 2)

        monthly_rollup = []
        yearly_totals = {}
        for (yr, month_name), monthly in monthly_totals.items():
            monthly_rollup.append({
                **monthly,
                "period": f"{month_name} {yr}",
            })
            yearly = yearly_totals.setdefault(yr, {
                "year": yr,
                "land_count": 0,
                "land_acres": 0.0,
                "land_cost": 0.0,
                "tax_count": 0,
                "tax_paid": 0.0,
            })
            yearly["land_count"] += monthly["land_count"]
            yearly["land_acres"] = round(yearly["land_acres"] + monthly["land_acres"], 4)
            yearly["land_cost"] = round(yearly["land_cost"] + monthly["land_cost"], 2)
            yearly["tax_count"] += monthly["tax_count"]
            yearly["tax_paid"] = round(yearly["tax_paid"] + monthly["tax_paid"], 2)

        yearly_rollup = [yearly_totals[yr] for yr in sorted(yearly_totals)]
        base_payload.update({
            "module_title": "4. LAND & PROPERTY TAXES STATEMENT (INR)",
            "currency_label": "INR (₹)",
            "total_land_cost": total_land_cost,
            "total_land_acres": total_land_acres,
            "land_record_count": len(land_activity_rows),
            "total_tax_paid": total_tax_paid,
            "tax_record_count": len(tax_activity_rows),
            "snapshot_date": now.strftime("%d %b %Y"),
            "snapshot_land_records": snapshot_land_records,
            "snapshot_land_count": len(snapshot_land_records),
            "snapshot_land_acres": snapshot_land_acres,
            "snapshot_land_cost": snapshot_land_cost,
            "snapshot_land_gov_value": snapshot_land_gov_value,
            "snapshot_tax_count": len(tax_summary["records"]),
            "snapshot_tax_total": snapshot_tax_total,
            "undated_land_count": undated_land_count,
            "undated_land_cost": undated_land_cost,
            "undated_tax_count": undated_tax_count,
            "undated_tax_total": undated_tax_total,
            "land_activity_rows": land_activity_rows,
            "tax_activity_rows": tax_activity_rows,
            "monthly_rollup": monthly_rollup,
            "yearly_rollup": yearly_rollup,
        })
        return base_payload

    elif mod == "summary":
        range_args = {
            "year": year,
            "month": month,
            "range_type": range_type,
            "from_date": from_date,
            "to_date": to_date,
        }
        expenses_report = get_statement_report_data(module="expenses", **range_args)
        incomes_report = get_statement_report_data(module="incomes", **range_args)
        loans_report = get_statement_report_data(module="loans", **range_args)
        land_taxes_report = get_statement_report_data(module="land_taxes", **range_args)

        base_payload.update({
            "module_title": "5. EXECUTIVE SUMMARY",
            "currency_label": "MYR (RM) and INR (₹), shown separately",
            "period_myr": {
                "income": incomes_report["grand_total_myr"],
                "expenses": expenses_report["grand_total_myr"],
                "net": round(
                    incomes_report["grand_total_myr"] - expenses_report["grand_total_myr"], 2
                ),
            },
            "period_inr": {
                "income": incomes_report["grand_total_inr"],
                "loan_payments": loans_report["total_paid"],
                "property_taxes": land_taxes_report["total_tax_paid"],
                "land_cost": land_taxes_report["total_land_cost"],
            },
            "position": {
                "as_of": now.strftime("%d %b %Y"),
                "open_loan_count": loans_report["snapshot_open_count"],
                "total_original_loan_amount": loans_report["snapshot_total_borrowed"],
                "outstanding_loan_principal": loans_report["snapshot_current_balance"],
                "land_record_count": land_taxes_report["snapshot_land_count"],
                "land_acres": land_taxes_report["snapshot_land_acres"],
                "land_recorded_cost": land_taxes_report["snapshot_land_cost"],
                "land_government_value": land_taxes_report["snapshot_land_gov_value"],
            },
        })
        return base_payload

    base_payload.update({
        "module_title": f"MODULE '{mod.upper()}' (COMING NEXT)",
        "currency_label": "MYR / INR",
        "not_implemented_yet": True,
    })
    return base_payload
