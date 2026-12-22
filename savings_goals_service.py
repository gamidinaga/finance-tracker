import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from excel_service import BASE_DATA_DIR


_db_lock = threading.RLock()
_CENT = Decimal("0.01")


def _database_path():
    return os.path.join(BASE_DATA_DIR, "Savings_Goals.db")


@contextmanager
def _connection():
    os.makedirs(BASE_DATA_DIR, exist_ok=True)
    with _db_lock:
        connection = sqlite3.connect(_database_path(), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS savings_goals (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        target_amount TEXT NOT NULL,
                        currency TEXT NOT NULL CHECK (currency IN ('MYR', 'INR')),
                        target_date TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS savings_goal_contributions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        goal_id INTEGER NOT NULL REFERENCES savings_goals(id) ON DELETE CASCADE,
                        amount TEXT NOT NULL,
                        contribution_date TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        source TEXT NOT NULL DEFAULT ''
                    );
                    CREATE TABLE IF NOT EXISTS savings_goal_adjustments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        goal_id INTEGER NOT NULL REFERENCES savings_goals(id) ON DELETE CASCADE,
                        amount TEXT NOT NULL,
                        adjustment_date TEXT NOT NULL,
                        reason TEXT NOT NULL
                    );
                    """
                )
                contribution_columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(savings_goal_contributions)"
                    ).fetchall()
                }
                if "source" not in contribution_columns:
                    connection.execute(
                        """
                        ALTER TABLE savings_goal_contributions
                        ADD COLUMN source TEXT NOT NULL DEFAULT ''
                        """
                    )
                yield connection
        finally:
            connection.close()


def _parse_money(value, field_name):
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"{field_name} must be a valid amount.")
    if not amount.is_finite() or amount <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return amount.quantize(_CENT, rounding=ROUND_HALF_UP)


def _parse_adjustment(value):
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Adjustment amount must be a valid number.")
    if not amount.is_finite():
        raise ValueError("Adjustment amount must be a valid number.")
    amount = amount.quantize(_CENT, rounding=ROUND_HALF_UP)
    if amount == 0:
        raise ValueError("Adjustment amount must not be zero.")
    return amount


def _validate_date(value, field_name, optional=False):
    date_text = str(value or "").strip()
    if not date_text and optional:
        return ""
    try:
        return datetime.strptime(date_text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.")


def _goal_payload(row, contribution_rows, adjustment_rows):
    target = Decimal(row["target_amount"])
    saved = sum((Decimal(item["amount"]) for item in contribution_rows), Decimal("0.00"))
    saved += sum((Decimal(item["amount"]) for item in adjustment_rows), Decimal("0.00"))
    remaining = max(target - saved, Decimal("0.00"))
    progress = min(saved / target * 100, Decimal("100")) if target else Decimal("0")
    return {
        "id": row["id"],
        "name": row["name"],
        "target_amount": float(target),
        "currency": row["currency"],
        "target_date": row["target_date"],
        "saved_amount": float(saved),
        "remaining_amount": float(remaining),
        "progress_pct": round(float(progress), 1),
        "contributions": [
            {
                "id": item["id"],
                "amount": float(Decimal(item["amount"])),
                "date": item["contribution_date"],
                "note": item["note"],
                "source": item["source"],
            }
            for item in contribution_rows
        ],
        "adjustments": [
            {
                "id": item["id"],
                "amount": float(Decimal(item["amount"])),
                "date": item["adjustment_date"],
                "reason": item["reason"],
            }
            for item in adjustment_rows
        ],
    }


def list_savings_goals():
    with _connection() as connection:
        goals = connection.execute(
            "SELECT id, name, target_amount, currency, target_date FROM savings_goals ORDER BY id DESC"
        ).fetchall()
        result = []
        for goal in goals:
            contributions = connection.execute(
                """
                SELECT id, amount, contribution_date, note, source
                FROM savings_goal_contributions
                WHERE goal_id = ?
                ORDER BY contribution_date DESC, id DESC
                """,
                (goal["id"],),
            ).fetchall()
            adjustments = connection.execute(
                """
                SELECT id, amount, adjustment_date, reason
                FROM savings_goal_adjustments
                WHERE goal_id = ?
                ORDER BY adjustment_date DESC, id DESC
                """,
                (goal["id"],),
            ).fetchall()
            result.append(_goal_payload(goal, contributions, adjustments))
        return result


def create_savings_goal(name, target_amount, currency="MYR", target_date=""):
    goal_name = str(name or "").strip()
    if not goal_name or len(goal_name) > 120:
        raise ValueError("Goal name is required and must be 120 characters or fewer.")
    curr = str(currency or "MYR").strip().upper()
    if curr not in ("MYR", "INR"):
        raise ValueError("Currency must be MYR or INR.")
    target = _parse_money(target_amount, "Target amount")
    due_date = _validate_date(target_date, "Target date", optional=True)

    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO savings_goals (name, target_amount, currency, target_date, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                goal_name,
                str(target),
                curr,
                due_date,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        goal_id = cursor.lastrowid
    return next(goal for goal in list_savings_goals() if goal["id"] == goal_id)


def add_savings_contribution(goal_id, amount, contribution_date, note="", source=""):
    contribution = _parse_money(amount, "Contribution")
    date_text = _validate_date(contribution_date, "Contribution date")
    note_text = str(note or "").strip()
    source_text = str(source or "").strip()
    if len(note_text) > 300:
        raise ValueError("Contribution note must be 300 characters or fewer.")
    if not source_text:
        raise ValueError("Contribution source is required.")
    if len(source_text) > 120:
        raise ValueError("Contribution source must be 120 characters or fewer.")

    with _connection() as connection:
        exists = connection.execute(
            "SELECT 1 FROM savings_goals WHERE id = ?", (goal_id,)
        ).fetchone()
        if not exists:
            raise ValueError("Savings goal not found.")
        connection.execute(
            """
            INSERT INTO savings_goal_contributions
                (goal_id, amount, contribution_date, note, source)
            VALUES (?, ?, ?, ?, ?)
            """,
            (goal_id, str(contribution), date_text, note_text, source_text),
        )
    return next(goal for goal in list_savings_goals() if goal["id"] == goal_id)


def add_savings_adjustment(goal_id, amount, adjustment_date, reason):
    adjustment = _parse_adjustment(amount)
    date_text = _validate_date(adjustment_date, "Adjustment date")
    reason_text = str(reason or "").strip()
    if not reason_text:
        raise ValueError("Adjustment reason is required.")
    if len(reason_text) > 300:
        raise ValueError("Adjustment reason must be 300 characters or fewer.")

    with _connection() as connection:
        exists = connection.execute(
            "SELECT 1 FROM savings_goals WHERE id = ?", (goal_id,)
        ).fetchone()
        if not exists:
            raise ValueError("Savings goal not found.")
        saved_rows = connection.execute(
            """
            SELECT amount FROM savings_goal_contributions WHERE goal_id = ?
            UNION ALL
            SELECT amount FROM savings_goal_adjustments WHERE goal_id = ?
            """,
            (goal_id, goal_id),
        ).fetchall()
        saved_amount = sum(
            (Decimal(row["amount"]) for row in saved_rows), Decimal("0.00")
        )
        if saved_amount + adjustment < 0:
            raise ValueError("Adjustment cannot reduce the saved amount below zero.")
        connection.execute(
            """
            INSERT INTO savings_goal_adjustments
                (goal_id, amount, adjustment_date, reason)
            VALUES (?, ?, ?, ?)
            """,
            (goal_id, str(adjustment), date_text, reason_text),
        )
    return next(goal for goal in list_savings_goals() if goal["id"] == goal_id)


def update_savings_goal(goal_id, name, target_amount, currency, target_date=""):
    goal_name = str(name or "").strip()
    if not goal_name or len(goal_name) > 120:
        raise ValueError("Goal name is required and must be 120 characters or fewer.")
    curr = str(currency or "").strip().upper()
    if curr not in ("MYR", "INR"):
        raise ValueError("Currency must be MYR or INR.")
    target = _parse_money(target_amount, "Target amount")
    due_date = _validate_date(target_date, "Target date", optional=True)

    with _connection() as connection:
        existing = connection.execute(
            "SELECT currency FROM savings_goals WHERE id = ?", (goal_id,)
        ).fetchone()
        if not existing:
            return None
        contribution_count = connection.execute(
            "SELECT COUNT(*) FROM savings_goal_contributions WHERE goal_id = ?",
            (goal_id,),
        ).fetchone()[0]
        adjustment_count = connection.execute(
            "SELECT COUNT(*) FROM savings_goal_adjustments WHERE goal_id = ?",
            (goal_id,),
        ).fetchone()[0]
        if (contribution_count or adjustment_count) and curr != existing["currency"]:
            raise ValueError(
                "Currency cannot be changed after contributions or adjustments have been recorded."
            )
        connection.execute(
            """
            UPDATE savings_goals
            SET name = ?, target_amount = ?, currency = ?, target_date = ?
            WHERE id = ?
            """,
            (goal_name, str(target), curr, due_date, goal_id),
        )
    return next(goal for goal in list_savings_goals() if goal["id"] == goal_id)


def delete_savings_goal(goal_id):
    with _connection() as connection:
        cursor = connection.execute("DELETE FROM savings_goals WHERE id = ?", (goal_id,))
        return cursor.rowcount > 0
