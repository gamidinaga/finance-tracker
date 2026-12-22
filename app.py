import os
import time
import threading
import json
import urllib.request
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from flask import Flask, render_template, request, jsonify
from excel_service import (
    BASE_DATA_DIR,
    save_daily_expense,
    update_daily_expense,
    delete_daily_expense,
    get_monthly_expenses_data,
    EXPENSE_CATEGORIES,
    save_income_entry,
    update_income_entry,
    delete_income_entry,
    get_income_summary,
    INCOME_TYPES,
    save_new_loan,
    pay_loan_emi,
    update_loan_record,
    delete_loan_record,
    get_loans_summary,
    LOAN_TYPES,
    get_master_dashboard_data,
    save_land_record,
    update_land_record,
    delete_land_record,
    get_lands_summary,
    LAND_TYPES,
    LAND_ACQUISITION_TYPES,
    save_tax_record,
    update_tax_record,
    delete_tax_record,
    get_taxes_summary,
    validate_tax_payload,
    PROPERTY_TAX_TYPES,
    get_statement_report_data
)
from savings_goals_service import (
    add_savings_adjustment,
    add_savings_contribution,
    create_savings_goal,
    delete_savings_goal,
    list_savings_goals,
    update_savings_goal,
)
from agriculture_service import (
    create_agriculture_activity,
    create_agriculture_harvest_sale,
    create_agriculture_land,
    delete_agriculture_land,
    list_agriculture_activities,
    list_agriculture_lands,
    get_agriculture_season_settlement,
    get_agriculture_year_summary,
    update_agriculture_land,
)
from loan_reminder_service import (
    calculate_next_due_date,
    get_loan_reminders,
    normalize_loan_date,
)


app = Flask(__name__)

FX_CACHE_FILE = os.path.join(BASE_DATA_DIR, "fx_rate_cache.json")
FX_CACHE_LOCK = threading.Lock()
FX_PROVIDER_NAMES = {
    "frankfurter": "Frankfurter v2",
    "exchange_rate_api": "ExchangeRate-API",
}


@app.after_request
def disable_fx_api_caching(response):
    if request.path.startswith("/api/fx-rate"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def _load_fx_cache():
    if os.path.exists(FX_CACHE_FILE):
        try:
            with open(FX_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"myr_to_inr": 19.20, "source": "Default Fallback", "updated_at": "-"}

def _save_fx_cache(data):
    os.makedirs(os.path.dirname(FX_CACHE_FILE), exist_ok=True)
    with open(FX_CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _fx_observation_date(provider_date=None):
    if provider_date:
        try:
            return datetime.fromisoformat(provider_date.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            try:
                return parsedate_to_datetime(provider_date).date().isoformat()
            except (TypeError, ValueError, OverflowError):
                pass
    return date.today().isoformat()


def _cached_provider_rate_date(rate_data):
    provider_date = rate_data.get("rate_date")
    if provider_date:
        return provider_date

    source = str(rate_data.get("source") or "")
    opening_paren = source.rfind("(")
    if opening_paren >= 0 and source.endswith(")"):
        return source[opening_paren + 1:-1]
    return None


def _normalise_fx_history(cache):
    history = cache.get("history")
    if not isinstance(history, dict):
        return {}

    provider_history = {}
    for key, value in history.items():
        if not isinstance(value, dict):
            continue
        if key in FX_PROVIDER_NAMES or key in ("manual_override", "legacy_unattributed"):
            provider_history[key] = dict(value)
            continue

        source = str(value.get("source") or "")
        if "ExchangeRate-API" in source:
            provider_key = "exchange_rate_api"
        elif "Frankfurter" in source:
            provider_key = "frankfurter"
        elif source == "Manual Override":
            provider_key = "manual_override"
        else:
            provider_key = "legacy_unattributed"
        provider_history.setdefault(provider_key, {})[key] = value
    return provider_history


def _save_fx_rate(
    rate_data,
    provider_date=None,
    update_current=True,
    provider_key="manual_override",
    update_latest=True,
):
    observed_date = date.today().isoformat()
    provider_date = provider_date or rate_data.get("rate_date")
    rate_date = _fx_observation_date(provider_date) if provider_date else observed_date
    with FX_CACHE_LOCK:
        cached = _load_fx_cache()
        history = _normalise_fx_history(cached)
        history.setdefault(provider_key, {})[observed_date] = {
            "myr_to_inr": rate_data["myr_to_inr"],
            "inr_to_myr": rate_data["inr_to_myr"],
            "source": rate_data["source"],
            "updated_at": rate_data["updated_at"],
            "rate_date": rate_date,
        }
        provider_rates = cached.get("provider_rates")
        if not isinstance(provider_rates, dict):
            provider_rates = {}
        provider_rates = dict(provider_rates)
        if update_latest:
            provider_rates[provider_key] = {
                "myr_to_inr": rate_data["myr_to_inr"],
                "inr_to_myr": rate_data["inr_to_myr"],
                "source": rate_data["source"],
                "updated_at": rate_data["updated_at"],
                "rate_date": rate_data.get("rate_date", rate_date),
                "checked_on": date.today().isoformat(),
            }
        stored = dict(cached)
        stored["history"] = history
        stored["provider_rates"] = provider_rates
        if update_current:
            stored.update(rate_data)
        _save_fx_cache(stored)
    return rate_data


def _public_fx_rate(rate_data):
    return {
        key: rate_data[key]
        for key in ("myr_to_inr", "inr_to_myr", "source", "updated_at")
        if key in rate_data
    }


def _set_current_fx_rate(rate_data):
    with FX_CACHE_LOCK:
        cached = _load_fx_cache()
        cached.update(_public_fx_rate(rate_data))
        _save_fx_cache(cached)


@app.route("/api/fx-rate", methods=["GET", "POST"])
def fx_rate():
    """Fetches live MYR -> INR rate (with local offline cache) or saves a manual override rate."""
    if request.method == "POST":
        payload = request.get_json() or {}
        try:
            rate = round(float(payload.get("myr_to_inr", 0)), 4)
            if rate <= 0:
                return jsonify({"status": "error", "message": "Rate must be greater than 0."}), 400
            cached = {
                "myr_to_inr": rate,
                "inr_to_myr": round(1.0 / rate, 6),
                "source": payload.get("source") or "Manual Override",
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            }
            _save_fx_rate(cached, provider_key="manual_override")
            return jsonify({"status": "success", "data": cached})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 400

    # GET: try live fetch if force=1 or cache missing/not manual
    force_live = request.args.get("force") == "1"
    daily_refresh = request.args.get("daily") == "1"
    background_refresh = request.args.get("background") == "1"
    provider_key = request.args.get("provider", "frankfurter")
    providers = {
        "frankfurter": (
            "Frankfurter v2",
            "https://api.frankfurter.dev/v2/rate/MYR/INR",
            lambda body: body.get("rate"),
            lambda body: body.get("date"),
        ),
        "exchange_rate_api": (
            "ExchangeRate-API",
            "https://open.er-api.com/v6/latest/MYR",
            lambda body: body.get("rates", {}).get("INR"),
            lambda body: body.get("time_last_update_utc"),
        ),
    }
    if provider_key not in FX_PROVIDER_NAMES:
        return jsonify({"status": "error", "message": "Unsupported exchange-rate provider."}), 400

    cached = _load_fx_cache()
    manual_override = not force_live and cached.get("source") == "Manual Override"

    provider_name, url, extractor, date_extractor = providers[provider_key]
    provider_rates = cached.get("provider_rates")
    provider_rate = provider_rates.get(provider_key) if isinstance(provider_rates, dict) else None
    if (
        daily_refresh
        and not force_live
        and isinstance(provider_rate, dict)
        and provider_rate.get("checked_on") == date.today().isoformat()
    ):
        if manual_override:
            return jsonify({"status": "success", "data": _public_fx_rate(cached)})
        if float(provider_rate.get("myr_to_inr") or 0) > 0:
            _save_fx_rate(
                provider_rate,
                provider_date=_cached_provider_rate_date(provider_rate),
                update_current=False,
                provider_key=provider_key,
                update_latest=False,
            )
            if not background_refresh and not manual_override:
                _set_current_fx_rate(provider_rate)
            return jsonify({
                "status": "success",
                "data": {
                    **_public_fx_rate(provider_rate),
                    "source": f"Cached · {provider_name}",
                }
            })

    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "PersonalFinanceApp/1.0", "Cache-Control": "no-cache"}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            rate = extractor(body)
            if rate and float(rate) > 0:
                rate_val = round(float(rate), 4)
                rate_date = date_extractor(body)
                fresh = {
                    "myr_to_inr": rate_val,
                    "inr_to_myr": round(1.0 / rate_val, 6),
                    "source": f"Live · {provider_name}" + (f" ({rate_date})" if rate_date else ""),
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "rate_date": _fx_observation_date(rate_date),
                }
                _save_fx_rate(
                    fresh,
                    rate_date,
                    update_current=not manual_override and not background_refresh,
                    provider_key=provider_key,
                )
                if manual_override:
                    cached["inr_to_myr"] = round(1.0 / float(cached["myr_to_inr"]), 6)
                    return jsonify({"status": "success", "data": _public_fx_rate(cached)})
                return jsonify({"status": "success", "data": fresh})
    except Exception as e:
        print(f"[FX Fetch Error - {provider_name}]: {e}")

    if manual_override:
        return jsonify({"status": "success", "data": _public_fx_rate(cached)})

    provider_rates = cached.get("provider_rates")
    provider_rate = provider_rates.get(provider_key) if isinstance(provider_rates, dict) else None
    if not isinstance(provider_rate, dict):
        observations = _normalise_fx_history(cached).get(provider_key, {})
        provider_rate = observations[max(observations)] if observations else None
    if not isinstance(provider_rate, dict) and provider_name in str(cached.get("source") or ""):
        provider_rate = cached
    if isinstance(provider_rate, dict) and float(provider_rate.get("myr_to_inr") or 0) > 0:
        rate_val = float(provider_rate["myr_to_inr"])
        return jsonify({
            "status": "success",
            "data": {
                "myr_to_inr": rate_val,
                "inr_to_myr": round(1.0 / rate_val, 6),
                "source": f"Cached (Offline) · {provider_name}",
                "updated_at": provider_rate.get("updated_at", "-"),
            }
        })

    return jsonify({
        "status": "success",
        "data": {
            "myr_to_inr": 19.20,
            "inr_to_myr": round(1.0 / 19.20, 6),
            "source": "Default Fallback",
            "updated_at": "-",
        }
    })


@app.route("/api/fx-rate/history")
def fx_rate_history():
    """Returns provider-specific MYR-to-INR observations within an optional date range."""
    provider_key = request.args.get("provider", "frankfurter")
    if provider_key not in FX_PROVIDER_NAMES:
        return jsonify({"status": "error", "message": "Unsupported exchange-rate provider."}), 400

    from_value = request.args.get("from_date")
    to_value = request.args.get("to_date")
    try:
        from_date = date.fromisoformat(from_value) if from_value else None
        to_date = date.fromisoformat(to_value) if to_value else None
        if from_date and to_date and from_date > to_date:
            raise ValueError("Start date must be on or before end date.")
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    if provider_key == "frankfurter" and from_date and to_date:
        _backfill_frankfurter_history(from_date, to_date)

    history = _normalise_fx_history(_load_fx_cache()).get(provider_key, {})
    rates = [
        {"date": observed_date, **observation}
        for observed_date, observation in sorted(history.items())
        if (from_date is None or observed_date >= from_date.isoformat())
        and (to_date is None or observed_date <= to_date.isoformat())
        and isinstance(observation, dict)
        and observation.get("myr_to_inr")
    ]
    return jsonify({"status": "success", "data": rates})


def _backfill_frankfurter_history(from_date, to_date):
    range_key = f"{from_date.isoformat()}:{to_date.isoformat()}"
    checked_on = date.today().isoformat()
    with FX_CACHE_LOCK:
        cache = _load_fx_cache()
        checked_ranges = cache.get("history_backfill_checked")
        frankfurter_ranges = (
            checked_ranges.get("frankfurter")
            if isinstance(checked_ranges, dict)
            else None
        )
        if (
            isinstance(frankfurter_ranges, dict)
            and frankfurter_ranges.get(range_key) == checked_on
        ):
            return

    url = (
        "https://api.frankfurter.dev/v2/rates"
        f"?base=MYR&quotes=INR&from={from_date.isoformat()}&to={to_date.isoformat()}"
    )
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "PersonalFinanceApp/1.0", "Cache-Control": "no-cache"}
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            observations = json.loads(resp.read().decode("utf-8"))
        if not isinstance(observations, list):
            raise ValueError("Frankfurter returned an invalid historical-rate response.")
    except Exception as e:
        print(f"[FX History Backfill Error - Frankfurter v2]: {e}")
        return

    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    with FX_CACHE_LOCK:
        cache = _load_fx_cache()
        history = _normalise_fx_history(cache)
        frankfurter_history = history.setdefault("frankfurter", {})
        for observation in observations:
            try:
                observed_date = date.fromisoformat(observation.get("date", ""))
                rate = float(observation.get("rate", 0))
            except (TypeError, ValueError):
                continue
            if (
                observed_date < from_date
                or observed_date > to_date
                or rate <= 0
                or observed_date.isoformat() in frankfurter_history
            ):
                continue
            observed_date_text = observed_date.isoformat()
            frankfurter_history[observed_date_text] = {
                "myr_to_inr": round(rate, 4),
                "inr_to_myr": round(1.0 / rate, 6),
                "source": f"Historical · Frankfurter v2 ({observed_date_text})",
                "updated_at": updated_at,
                "rate_date": observed_date_text,
            }

        checked_ranges = cache.get("history_backfill_checked")
        if not isinstance(checked_ranges, dict):
            checked_ranges = {}
        frankfurter_ranges = checked_ranges.get("frankfurter")
        if not isinstance(frankfurter_ranges, dict):
            frankfurter_ranges = {}
        frankfurter_ranges[range_key] = checked_on
        checked_ranges["frankfurter"] = frankfurter_ranges
        cache["history"] = history
        cache["history_backfill_checked"] = checked_ranges
        _save_fx_cache(cache)


# ==========================================
# PHASE 1: DAILY EXPENSES ROUTES
# ==========================================

@app.route("/")
def index():
    """Renders the main Daily Expenses page."""
    return render_template("index.html", categories=EXPENSE_CATEGORIES, active_page="expenses")

@app.route("/api/expenses", methods=["GET"])
def fetch_expenses():
    """Fetches selected (or current) month's expenses from Excel for the table and charts."""
    try:
        year = request.args.get("year")
        month = request.args.get("month")
        data = get_monthly_expenses_data(year=year, month=month)
        return jsonify({"status": "success", "data": data})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is currently open or syncing with OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/expenses", methods=["POST"])
def add_expense():
    """Receives a new expense from the UI and saves it to Excel."""
    payload = request.get_json()
    date_str = payload.get("date")
    category = payload.get("category")
    amount = payload.get("amount")
    currency = payload.get("currency", "MYR")

    if not date_str or not category or amount is None or float(amount) <= 0:
        return jsonify({
            "status": "error",
            "message": "Please select a valid date, category, and an amount greater than 0."
        }), 400

    try:
        result = save_daily_expense(date_str, category, float(amount), currency=currency)
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and click Save again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/expenses", methods=["PUT"])
def edit_expense():
    """Overwrites a specific category amount for an existing date in Monthly Expenses."""
    payload = request.get_json()
    date_str = payload.get("date")
    category = payload.get("category")
    amount = payload.get("amount")
    currency = payload.get("currency", "MYR")
    orig_currency = payload.get("orig_currency", currency)

    if not date_str or category not in EXPENSE_CATEGORIES or amount is None:
        return jsonify({"status": "error", "message": "Invalid date, category, or amount."}), 400

    try:
        result = update_daily_expense(
            date_str, category, amount,
            currency=currency,
            orig_currency=orig_currency
        )
        if not result:
            return jsonify({"status": "error", "message": f"No expense row found for {date_str}."}), 404
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "The monthly Excel file is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/expenses/<date_str>", methods=["DELETE"])
def remove_expense(date_str):
    """Clears a date row in-place in the monthly Excel sheet without shifting rows below."""
    try:
        currency = request.args.get("currency", "MYR")
        cleared = delete_daily_expense(date_str, currency=currency)
        if not cleared:
            return jsonify({"status": "error", "message": f"No expense row found for {date_str}."}), 404
        return jsonify({"status": "success", "date": date_str})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "The monthly Excel file is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500



# ==========================================
# PHASE 2: INCOMES ROUTES
# ==========================================

@app.route("/incomes")
def incomes_page():
    """Renders the Incomes Recorder & Summary page."""
    return render_template("incomes.html", income_types=INCOME_TYPES, active_page="incomes")

@app.route("/api/incomes", methods=["GET"])
def fetch_incomes():
    """Fetches selected (or current) monthly and yearly income records and chart totals."""
    try:
        year = request.args.get("year")
        month = request.args.get("month")
        data = get_income_summary(year=year, month=month)
        return jsonify({"status": "success", "data": data})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is currently open or syncing with OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/incomes", methods=["POST"])
def add_income():
    """Saves a new income entry and updates the monthly TOTAL row in Excel."""
    payload = request.get_json()
    income_type = payload.get("income_type")
    currency = payload.get("currency", "MYR")
    amount = payload.get("amount")
    income_month = payload.get("income_month", "")
    date_str = payload.get("date_received")

    if not income_type or not date_str or amount is None or float(amount) <= 0:
        return jsonify({
            "status": "error",
            "message": "Please select an income type, date, and an amount greater than 0."
        }), 400

    try:
        result = save_income_entry(income_type, float(amount), date_str, currency=currency, income_month=income_month)
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and click Save again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/incomes/<record_id>", methods=["PUT"])
def edit_income(record_id):
    """Updates an existing income entry in Excel (handling currency tab or month/year moves)."""
    payload = request.get_json()
    income_type = payload.get("income_type")
    currency = payload.get("currency", "MYR")
    amount = payload.get("amount")
    income_month = payload.get("income_month", "")
    date_str = payload.get("date_received")
    orig_year = payload.get("orig_year")
    orig_month = payload.get("orig_month")
    orig_currency = payload.get("orig_currency")

    if not income_type or not date_str or amount is None or float(amount) <= 0:
        return jsonify({
            "status": "error",
            "message": "Please select an income type, date, and an amount greater than 0."
        }), 400

    try:
        result = update_income_entry(
            record_id, income_type, float(amount), date_str,
            currency=currency, income_month=income_month, orig_year=orig_year, orig_month=orig_month, orig_currency=orig_currency
        )
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/incomes/<record_id>", methods=["DELETE"])
def remove_income(record_id):
    """Deletes a specific income entry from income_MYR or income_INR in Excel."""
    try:
        year = request.args.get("year")
        month = request.args.get("month")
        currency = request.args.get("currency", "MYR")
        result = delete_income_entry(record_id, year=year, month=month, currency=currency)
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# PHASE 3: LOANS ROUTES
# ==========================================

@app.route("/loans")
def loans_page():
    """Renders the Loans Tracker & EMI Status page."""
    return render_template("loans.html", loan_types=LOAN_TYPES, active_page="loans")

@app.route("/api/loans", methods=["GET"])
def fetch_loans():
    """Fetches all loans, category totals, and EMI progress."""
    try:
        data = get_loans_summary()
        for loan in data.get("loans", []):
            loan["Last_Paid"] = normalize_loan_date(loan.get("Last_Paid"))
            loan["Next_Due"] = normalize_loan_date(loan.get("Next_Due"))
            next_due = calculate_next_due_date(loan)
            loan["Next_Due"] = next_due.isoformat() if next_due else "-"
        return jsonify({"status": "success", "data": data})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is currently open or syncing with OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/loans", methods=["POST"])
def add_loan():
    """Saves a complete 17-column loan record (including Bal_Principal) to Excel."""
    payload = request.get_json()
    loan_type = payload.get("loan_type")
    lender = payload.get("lender")
    loan_amt = payload.get("loan_amt")
    bal_principal = payload.get("bal_principal")
    rate_pct = payload.get("rate_pct", 0)
    emi_amt = payload.get("emi_amt", 0)
    tenure_mos = payload.get("tenure_mos", 1)
    start_date = payload.get("start_date")
    last_paid = payload.get("last_paid", "-")
    emis_paid = payload.get("emis_paid", 0)
    interest_paid = payload.get("interest_paid", 0)
    status = payload.get("status", "Open")
    gold_items = payload.get("gold_items", "-")
    gold_grams = payload.get("gold_grams", "-")
    land_doc = payload.get("land_doc", "-")

    if not loan_type or not lender or not start_date or loan_amt is None or float(loan_amt) <= 0:
        return jsonify({
            "status": "error",
            "message": "Please fill in Loan Type, Lender, Start Date, and a valid Loan Amount."
        }), 400

    try:
        result = save_new_loan(
            loan_type, lender, float(loan_amt), bal_principal, float(rate_pct or 0),
            float(emi_amt or 0), int(tenure_mos or 1), start_date, last_paid,
            int(emis_paid or 0), float(interest_paid or 0), status,
            gold_items, gold_grams, land_doc
        )
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/loans", methods=["PUT"])
def edit_loan():
    """Updates an existing 17-column loan record in Excel."""
    payload = request.get_json()
    record_no = payload.get("record_no")
    loan_type = payload.get("loan_type")
    lender = payload.get("lender")
    loan_amt = payload.get("loan_amt")
    bal_principal = payload.get("bal_principal")
    rate_pct = payload.get("rate_pct", 0)
    emi_amt = payload.get("emi_amt", 0)
    tenure_mos = payload.get("tenure_mos", 1)
    start_date = payload.get("start_date")
    last_paid = payload.get("last_paid", "-")
    emis_paid = payload.get("emis_paid", 0)
    interest_paid = payload.get("interest_paid", 0)
    status = payload.get("status", "Open")
    gold_items = payload.get("gold_items", "-")
    gold_grams = payload.get("gold_grams", "-")
    land_doc = payload.get("land_doc", "-")
    next_due = payload.get("next_due")

    if not record_no or not loan_type or not lender or not start_date or loan_amt is None or float(loan_amt) <= 0:
        return jsonify({
            "status": "error",
            "message": "Missing required fields to update this loan record."
        }), 400
    try:
        is_bullet_loan = float(emi_amt or 0) <= 0
    except (TypeError, ValueError, OverflowError):
        is_bullet_loan = False
    if is_bullet_loan and next_due not in (None, "", "-"):
        try:
            datetime.strptime(str(next_due), "%Y-%m-%d")
        except ValueError:
            return jsonify({
                "status": "error",
                "message": "Next Due must be a valid date."
            }), 400

    try:
        result = update_loan_record(
            record_no, loan_type, lender, float(loan_amt), bal_principal, float(rate_pct or 0),
            float(emi_amt or 0), int(tenure_mos or 1), start_date, last_paid,
            int(emis_paid or 0), float(interest_paid or 0), status,
            gold_items, gold_grams, land_doc, next_due
        )
        if not result:
            return jsonify({"status": "error", "message": f"Loan {record_no} not found."}), 404
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Excel file is locked (open in Excel or syncing in OneDrive). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/loans/pay", methods=["POST"])
def update_loan_emi():
    """Records +1 EMI payment, EMI loan pre-closure, 1-year bullet settlement, or 1-year bullet interest renewal."""
    payload = request.get_json()
    record_no = payload.get("record_no")
    action_mode = payload.get("action_mode", "settle")

    if not record_no:
        return jsonify({"status": "error", "message": "Missing loan Record_No."}), 400

    try:
        result = pay_loan_emi(record_no, action_mode=action_mode, extra_data=payload)
        if result and result.get("status") == "error":
            return jsonify(result), 409
        if not result:
            return jsonify({"status": "error", "message": "Loan not found or already closed."}), 404
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Loans.xlsx is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/loans/<record_no>", methods=["DELETE"])
def remove_loan(record_no):
    """Deletes a loan record from Loans.xlsx."""
    try:
        deleted = delete_loan_record(record_no)
        if not deleted:
            return jsonify({"status": "error", "message": f"Loan {record_no} not found."}), 404
        return jsonify({"status": "success", "record_no": record_no})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Loans.xlsx is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ==========================================
# PHASE 4: MASTER OVERVIEW DASHBOARD ROUTES
# ==========================================

@app.route("/dashboard")
def dashboard_page():
    """Renders the Master Financial Overview Dashboard."""
    return render_template("dashboard.html", active_page="dashboard", current_year=datetime.now().year)

@app.route("/agriculture")
def agriculture_page():
    """Renders the agriculture season selector and records view."""
    current_year = datetime.now().year
    years = range(current_year, current_year - 11, -1)
    return render_template(
        "agriculture.html",
        active_page="agriculture",
        current_year=current_year,
        years=years,
    )

@app.route("/api/agriculture/lands", methods=["GET"])
def fetch_agriculture_lands():
    try:
        return jsonify({"status": "success", "data": list_agriculture_lands()})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/lands", methods=["POST"])
def add_agriculture_land():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "A valid JSON object is required."}), 400
    try:
        land = create_agriculture_land(
            payload.get("name"),
            payload.get("area_acres"),
            payload.get("location", ""),
            payload.get("acquisition_type", "Purchased by me"),
        )
        return jsonify({"status": "success", "data": land}), 201
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/lands/<int:land_id>", methods=["PUT", "DELETE"])
def edit_or_remove_agriculture_land(land_id):
    if request.method == "DELETE":
        try:
            delete_agriculture_land(land_id)
            return jsonify({"status": "success"})
        except ValueError as e:
            status = 404 if str(e) == "Agriculture land not found." else 409
            return jsonify({"status": "error", "message": str(e)}), status
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "A valid JSON object is required."}), 400
    try:
        land = update_agriculture_land(
            land_id,
            payload.get("name"),
            payload.get("area_acres"),
            payload.get("location", ""),
            payload.get("acquisition_type", "Purchased by me"),
        )
        return jsonify({"status": "success", "data": land})
    except ValueError as e:
        status = 404 if str(e) == "Agriculture land not found." else 400
        return jsonify({"status": "error", "message": str(e)}), status
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/activities", methods=["GET"])
def fetch_agriculture_activities():
    try:
        activities = list_agriculture_activities(
            request.args.get("year"),
            request.args.get("season"),
        )
        return jsonify({"status": "success", "data": activities})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/activities", methods=["POST"])
def add_agriculture_activity():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "A valid JSON object is required."}), 400
    try:
        activity = create_agriculture_activity(
            payload.get("land_id"),
            payload.get("year"),
            payload.get("season"),
            payload.get("date"),
            payload.get("type"),
            payload.get("details"),
            payload.get("amount_inr"),
        )
        return jsonify({"status": "success", "data": activity}), 201
    except ValueError as e:
        status = 404 if str(e) == "Agriculture land not found." else 400
        return jsonify({"status": "error", "message": str(e)}), status
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/settlement", methods=["GET"])
def fetch_agriculture_settlement():
    try:
        result = get_agriculture_season_settlement(
            request.args.get("year"),
            request.args.get("season"),
        )
        return jsonify({"status": "success", "data": result})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/year-summary", methods=["GET"])
def fetch_agriculture_year_summary():
    try:
        result = get_agriculture_year_summary(request.args.get("year"))
        return jsonify({"status": "success", "data": result})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/agriculture/harvest-sales", methods=["POST"])
def add_agriculture_harvest_sale():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "A valid JSON object is required."}), 400
    try:
        sale = create_agriculture_harvest_sale(
            payload.get("land_id"),
            payload.get("year"),
            payload.get("season"),
            payload.get("date"),
            payload.get("crop_name"),
            payload.get("unit_type"),
            payload.get("quantity"),
            payload.get("unit_size_kg", ""),
            payload.get("rate_per_unit"),
        )
        return jsonify({"status": "success", "data": sale}), 201
    except ValueError as e:
        status = 404 if str(e) == "Agriculture land not found." else 400
        return jsonify({"status": "error", "message": str(e)}), status
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/statement")
def view_statement():
    """Renders the standardized A4 print-to-PDF statement for the selected module and period range."""
    module = request.args.get("module", "expenses")
    year = request.args.get("year")
    month = request.args.get("month")
    range_type = request.args.get("range_type", "month")
    from_date = request.args.get("from_date")
    to_date = request.args.get("to_date")
    auto_print = request.args.get("print") == "1"

    report = get_statement_report_data(
        module=module,
        year=year,
        month=month,
        range_type=range_type,
        from_date=from_date,
        to_date=to_date,
    )
    return render_template("statement.html", report=report, auto_print=auto_print)

@app.route("/api/dashboard", methods=["GET"])
def fetch_dashboard_data():
    """Returns Master Overview metrics for the selected year and month."""
    try:
        year = request.args.get("year")
        month = request.args.get("month")
        data = get_master_dashboard_data(year=year, month=month)
        return jsonify({"status": "success", "data": data})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ==========================================
# MODULE 5: FIXED LAND DETAILS ROUTES
# ==========================================

@app.route("/lands")
def lands_page():
    """Renders Module 4: Fixed Land & Property Details Manager."""
    return render_template("lands.html", land_types=LAND_TYPES, land_acquisition_types=LAND_ACQUISITION_TYPES, active_page="loans" if False else "lands")

@app.route("/api/lands", methods=["GET"])
def fetch_lands():
    """Fetches all land records from Land_Details.xlsx."""
    try:
        data = get_lands_summary()
        return jsonify({"status": "success", "data": data})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Land_Details.xlsx is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/lands", methods=["POST"])
def add_land():
    """Appends a new land record to Land_Details.xlsx."""
    payload = request.get_json()
    if not payload.get("land_seller") or not payload.get("land_buyer") or not payload.get("register_date"):
        return jsonify({
            "status": "error",
            "message": "Please fill in Seller/Old Owner, Buyer/New Owner, and Register Date."
        }), 400

    try:
        result = save_land_record(payload)
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Land_Details.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/lands", methods=["PUT"])
def edit_land():
    """Updates an existing land record in Land_Details.xlsx."""
    payload = request.get_json()
    if not payload.get("land_id"):
        return jsonify({"status": "error", "message": "Missing Land ID to update."}), 400

    try:
        result = update_land_record(payload)
        if not result:
            return jsonify({"status": "error", "message": "Land record not found."}), 404
        return jsonify({"status": "success", "result": result})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Land_Details.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
        
@app.route("/api/lands/<land_id>", methods=["DELETE"])
def remove_land(land_id):
    """Deletes a land record row from Land_Details.xlsx."""
    try:
        deleted = delete_land_record(land_id)
        if not deleted:
            return jsonify({"status": "error", "message": f"Record {land_id} not found."}), 404
        return jsonify({"status": "success", "land_id": land_id})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Land_Details.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# MODULE 6: FIXED PROPERTY TAXES ROUTES
# ==========================================

@app.route("/taxes")
def taxes_page():
    """Renders Module 5: Fixed Property & Land Taxes Tracker."""
    return render_template("taxes.html", property_tax_types=PROPERTY_TAX_TYPES, active_page="taxes")

@app.route("/api/taxes", methods=["GET"])
def fetch_taxes():
    """Fetches all property tax records from Property_Taxes.xlsx."""
    try:
        data = get_taxes_summary()
        return jsonify({"status": "success", "data": data})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Property_Taxes.xlsx is open in Excel or syncing in OneDrive. Close it and try again!"
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/taxes", methods=["POST"])
def add_tax():
    """Appends a new tax record to Property_Taxes.xlsx (allows partial/pending details)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid property tax payload."}), 400

    try:
        result = save_tax_record(payload)
        return jsonify({"status": "success", "result": result})
    except ValueError as e:
        message = str(e)
        status_code = 409 if "already exists" in message or "overlaps" in message else 400
        return jsonify({"status": "error", "message": message}), status_code
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Property_Taxes.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/taxes", methods=["PUT"])
def edit_tax():
    """Updates an existing property tax record in Property_Taxes.xlsx."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid property tax payload."}), 400
    if not payload.get("record_no"):
        return jsonify({"status": "error", "message": "Missing Record No to update."}), 400

    try:
        result = update_tax_record(payload)
        if not result:
            return jsonify({"status": "error", "message": "Tax record not found."}), 404
        return jsonify({"status": "success", "result": result})
    except ValueError as e:
        message = str(e)
        status_code = 409 if "already exists" in message or "overlaps" in message else 400
        return jsonify({"status": "error", "message": message}), status_code
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Property_Taxes.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/taxes/<record_no>", methods=["DELETE"])
def remove_tax(record_no):
    """Deletes a property tax record row from Property_Taxes.xlsx."""
    try:
        deleted = delete_tax_record(record_no)
        if not deleted:
            return jsonify({"status": "error", "message": f"Record {record_no} not found."}), 404
        return jsonify({"status": "success", "record_no": record_no})
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Property_Taxes.xlsx is locked (open in Excel). Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# AUTO-SHUTDOWN HEARTBEAT & BEACON WATCHDOG
# ==========================================
last_heartbeat_time = time.time()

@app.route("/api/heartbeat", methods=["POST"])
def heartbeat():
    """Resets the inactivity timer while any app tab is open in the browser."""
    global last_heartbeat_time
    last_heartbeat_time = time.time()
    return jsonify({"status": "alive"})

@app.route("/api/shutdown", methods=["POST"])
def shutdown_beacon():
    """Called via navigator.sendBeacon when the browser window/tab is closed."""
    global last_heartbeat_time
    # Set heartbeat 170s in the past so if no other tab pings within 10s, server exits cleanly
    last_heartbeat_time = time.time() - 170
    return jsonify({"status": "shutting_down"})

def monitor_browser_heartbeat():
    """Exits pythonw safely after 180s of zero pings (immune to Chrome background tab throttling)."""
    time.sleep(15)
    while True:
        time.sleep(5)
        if time.time() - last_heartbeat_time > 180:
            os._exit(0)

# ==========================================
# MODULE 7: INVESTMENTS & PROTECTION ROUTES
# ==========================================


@app.route("/investments")
def investments_page():
    """Renders the Investments & Protection UI page."""
    return render_template("investments.html", active_page="investments")


# ==========================================
# SAVINGS GOALS & LOAN REMINDERS
# ==========================================

@app.route("/savings-goals")
def savings_goals_page():
    return render_template("savings_goals.html", active_page="savings_goals")


@app.route("/api/savings-goals", methods=["GET"])
def fetch_savings_goals():
    try:
        return jsonify({"status": "success", "data": list_savings_goals()})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/savings-goals", methods=["POST"])
def add_savings_goal():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid savings goal payload."}), 400
    try:
        goal = create_savings_goal(
            payload.get("name"),
            payload.get("target_amount"),
            currency=payload.get("currency", "MYR"),
            target_date=payload.get("target_date", ""),
        )
        return jsonify({"status": "success", "result": goal}), 201
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/savings-goals/<int:goal_id>", methods=["PUT", "DELETE"])
def edit_or_remove_savings_goal(goal_id):
    if request.method == "DELETE":
        try:
            deleted = delete_savings_goal(goal_id)
            if not deleted:
                return jsonify({"status": "error", "message": "Savings goal not found."}), 404
            return jsonify({"status": "success", "goal_id": goal_id})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid savings goal payload."}), 400
    try:
        goal = update_savings_goal(
            goal_id,
            payload.get("name"),
            payload.get("target_amount"),
            payload.get("currency"),
            target_date=payload.get("target_date", ""),
        )
        if not goal:
            return jsonify({"status": "error", "message": "Savings goal not found."}), 404
        return jsonify({"status": "success", "result": goal})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/savings-goals/<int:goal_id>/contributions", methods=["POST"])
def add_savings_goal_contribution(goal_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid contribution payload."}), 400
    try:
        goal = add_savings_contribution(
            goal_id,
            payload.get("amount"),
            payload.get("date"),
            note=payload.get("note", ""),
            source=payload.get("source"),
        )
        return jsonify({"status": "success", "result": goal}), 201
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/savings-goals/<int:goal_id>/adjustments", methods=["POST"])
def add_savings_goal_adjustment(goal_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid adjustment payload."}), 400
    try:
        goal = add_savings_adjustment(
            goal_id,
            payload.get("amount"),
            payload.get("date"),
            payload.get("reason"),
        )
        return jsonify({"status": "success", "result": goal}), 201
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/loan-reminders", methods=["GET"])
def fetch_loan_reminders():
    try:
        lead_days = request.args.get("lead_days", "7")
        return jsonify({"status": "success", "data": get_loan_reminders(lead_days=lead_days)})
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Loans.xlsx is open in Excel or syncing with OneDrive. Close it and try again."
        }), 423
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


if __name__ == "__main__":
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=monitor_browser_heartbeat, daemon=True).start()
    app.run(host="127.0.0.1", port=5000, debug=True)
