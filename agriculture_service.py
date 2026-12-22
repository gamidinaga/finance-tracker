import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from excel_service import BASE_DATA_DIR


_db_lock = threading.RLock()
_CENT = Decimal("0.01")
AGRICULTURE_SEASONS = (
    ("Kharif", "Kharif (Monsoon)"),
    ("Rabi", "Rabi (Winter)"),
    ("Zaid", "Zaid (Summer)"),
)
_SEASON_LABELS = dict(AGRICULTURE_SEASONS)

_AGRICULTURE_ACTIVITIES_COLUMNS = (
    "id, land_id, season_year, season, activity_date, record_type, "
    "details, amount_inr, created_at"
)
_AGRICULTURE_ACTIVITIES_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS {table} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        land_id INTEGER NOT NULL
            REFERENCES agriculture_lands(id) ON DELETE RESTRICT,
        season_year INTEGER NOT NULL,
        season TEXT NOT NULL CHECK (season IN ('Kharif', 'Rabi', 'Zaid')),
        activity_date TEXT NOT NULL,
        record_type TEXT NOT NULL
            CHECK (record_type IN ('Expense', 'Earning')),
        details TEXT NOT NULL,
        amount_inr TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
"""
_AGRICULTURE_HARVEST_COLUMNS = (
    "id, land_id, season_year, season, sale_date, crop_name, unit_type, "
    "quantity, unit_size_kg, rate_per_unit, gross_amount_inr, created_at"
)
_AGRICULTURE_HARVEST_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS {table} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        land_id INTEGER NOT NULL
            REFERENCES agriculture_lands(id) ON DELETE RESTRICT,
        season_year INTEGER NOT NULL,
        season TEXT NOT NULL CHECK (season IN ('Kharif', 'Rabi', 'Zaid')),
        sale_date TEXT NOT NULL,
        crop_name TEXT NOT NULL,
        unit_type TEXT NOT NULL CHECK (unit_type IN ('Bag', 'Item')),
        quantity TEXT NOT NULL,
        unit_size_kg TEXT NOT NULL DEFAULT '',
        rate_per_unit TEXT NOT NULL,
        gross_amount_inr TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
"""


def _database_path():
    return os.path.join(BASE_DATA_DIR, "Agriculture.db")


def _ensure_zaid_season_support(connection, table_name, columns, create_sql):
    table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    if not table or "zaid" in (table["sql"] or "").lower():
        return

    temporary_table = f"{table_name}_zaid_migration"
    column_list = columns
    connection.execute(create_sql.format(table=temporary_table))
    connection.execute(
        f"INSERT INTO {temporary_table} ({column_list}) "
        f"SELECT {column_list} FROM {table_name}"
    )
    connection.execute(f"DROP TABLE {table_name}")
    connection.execute(
        f"ALTER TABLE {temporary_table} RENAME TO {table_name}"
    )


@contextmanager
def _connection():
    os.makedirs(BASE_DATA_DIR, exist_ok=True)
    with _db_lock:
        connection = sqlite3.connect(_database_path(), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS agriculture_lands (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        area_acres TEXT NOT NULL,
                        location TEXT NOT NULL DEFAULT '',
                        acquisition_type TEXT NOT NULL DEFAULT 'Not specified',
                        created_at TEXT NOT NULL
                    )
                    """
                )
                land_columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(agriculture_lands)"
                    ).fetchall()
                }
                if "acquisition_type" not in land_columns:
                    connection.execute(
                        """
                        ALTER TABLE agriculture_lands
                        ADD COLUMN acquisition_type TEXT NOT NULL DEFAULT 'Not specified'
                        """
                    )
                connection.execute(
                    _AGRICULTURE_ACTIVITIES_TABLE_SQL.format(
                        table="agriculture_activities"
                    )
                )
                _ensure_zaid_season_support(
                    connection,
                    "agriculture_activities",
                    _AGRICULTURE_ACTIVITIES_COLUMNS,
                    _AGRICULTURE_ACTIVITIES_TABLE_SQL,
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_agriculture_activities_season
                    ON agriculture_activities (season_year, season, activity_date)
                    """
                )
                connection.execute(
                    _AGRICULTURE_HARVEST_TABLE_SQL.format(
                        table="agriculture_harvest_sales"
                    )
                )
                _ensure_zaid_season_support(
                    connection,
                    "agriculture_harvest_sales",
                    _AGRICULTURE_HARVEST_COLUMNS,
                    _AGRICULTURE_HARVEST_TABLE_SQL,
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_agriculture_harvest_season
                    ON agriculture_harvest_sales (season_year, season, sale_date)
                    """
                )
                yield connection
        finally:
            connection.close()


def _validate_land(name, area_acres, location, acquisition_type):
    land_name = str(name or "").strip()
    if not land_name or len(land_name) > 80:
        raise ValueError("Land name is required and must be 80 characters or fewer.")

    try:
        area = Decimal(str(area_acres).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Area must be a valid number.")
    if not area.is_finite() or area <= 0:
        raise ValueError("Area must be greater than zero.")
    try:
        area = area.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Area is too large to store.") from exc

    land_location = str(location or "").strip()
    if len(land_location) > 120:
        raise ValueError("Location must be 120 characters or fewer.")

    acquisition = str(acquisition_type or "").strip()
    if acquisition not in ("Inherited", "Purchased by me"):
        raise ValueError("Choose Inherited or Purchased by me for acquisition type.")
    return land_name, area, land_location, acquisition


def _land_payload(row):
    return {
        "id": row["id"],
        "land_id": f"AGR-{row['id']:04d}",
        "name": row["name"],
        "area_acres": float(Decimal(row["area_acres"])),
        "location": row["location"],
        "acquisition_type": row["acquisition_type"],
    }


def _validate_season_year(season_year):
    try:
        year = int(str(season_year).strip())
    except (ValueError, AttributeError):
        raise ValueError("Season year must be a valid year.")
    if year < 1900 or year > 9999:
        raise ValueError("Season year must be between 1900 and 9999.")
    return year


def _validate_season_selection(season_year, season):
    year = _validate_season_year(season_year)
    season_name = str(season or "").strip().title()
    if season_name not in _SEASON_LABELS:
        raise ValueError("Season must be Kharif, Rabi, or Zaid.")
    return year, season_name


def _validate_activity(
    land_id, season_year, season, activity_date, record_type, details, amount_inr
):
    try:
        land_key = int(str(land_id).strip())
    except (ValueError, AttributeError):
        raise ValueError("Choose a valid agriculture land.")
    if land_key <= 0:
        raise ValueError("Choose a valid agriculture land.")

    year, season_name = _validate_season_selection(season_year, season)

    date_text = str(activity_date or "").strip()
    try:
        activity_day = datetime.strptime(date_text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Activity date must use YYYY-MM-DD format.")

    activity_type = str(record_type or "").strip().title()
    if activity_type not in ("Expense", "Earning"):
        raise ValueError("Record type must be Expense or Earning.")

    description = str(details or "").strip()
    if not description or len(description) > 250:
        raise ValueError(
            "Activity details are required and must be 250 characters or fewer."
        )

    try:
        amount = Decimal(str(amount_inr).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Amount must be a valid number.")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    try:
        amount = amount.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Amount is too large to store.") from exc

    return land_key, year, season_name, activity_day, activity_type, description, amount


def list_agriculture_lands():
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT id, name, area_acres, location, acquisition_type
            FROM agriculture_lands
            ORDER BY id
            """
        ).fetchall()
    return [_land_payload(row) for row in rows]


def create_agriculture_land(
    name, area_acres, location="", acquisition_type="Purchased by me"
):
    land_name, area, land_location, acquisition = _validate_land(
        name, area_acres, location, acquisition_type
    )
    try:
        with _connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO agriculture_lands
                    (name, area_acres, location, acquisition_type, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    land_name,
                    str(area),
                    land_location,
                    acquisition,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            land_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValueError("A land with this name already exists.") from exc

    return next(land for land in list_agriculture_lands() if land["id"] == land_id)


def update_agriculture_land(
    land_id, name, area_acres, location="", acquisition_type="Purchased by me"
):
    land_name, area, land_location, acquisition = _validate_land(
        name, area_acres, location, acquisition_type
    )
    try:
        with _connection() as connection:
            cursor = connection.execute(
                """
                UPDATE agriculture_lands
                SET name = ?, area_acres = ?, location = ?, acquisition_type = ?
                WHERE id = ?
                """,
                (land_name, str(area), land_location, acquisition, land_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("Agriculture land not found.")
    except sqlite3.IntegrityError as exc:
        raise ValueError("A land with this name already exists.") from exc

    return next(land for land in list_agriculture_lands() if land["id"] == land_id)


def delete_agriculture_land(land_id):
    try:
        with _connection() as connection:
            cursor = connection.execute(
                "DELETE FROM agriculture_lands WHERE id = ?", (land_id,)
            )
            if cursor.rowcount == 0:
                raise ValueError("Agriculture land not found.")
    except sqlite3.IntegrityError as exc:
        raise ValueError(
            "This land has activity or harvest records and cannot be deleted."
        ) from exc


def list_agriculture_activities(season_year, season):
    year, season_name = _validate_season_selection(season_year, season)
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT activity.id, activity.land_id, land.name AS land_name,
                   activity.season_year, activity.season, activity.activity_date,
                   activity.record_type, activity.details, activity.amount_inr
            FROM agriculture_activities AS activity
            JOIN agriculture_lands AS land ON land.id = activity.land_id
            WHERE activity.season_year = ? AND activity.season = ?
            ORDER BY activity.activity_date DESC, activity.id DESC
            """,
            (year, season_name),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "land_id": row["land_id"],
            "land_code": f"AGR-{row['land_id']:04d}",
            "land_name": row["land_name"],
            "season_year": row["season_year"],
            "season": row["season"],
            "date": row["activity_date"],
            "type": row["record_type"],
            "details": row["details"],
            "amount_inr": float(Decimal(row["amount_inr"])),
        }
        for row in rows
    ]


def create_agriculture_activity(
    land_id, season_year, season, activity_date, record_type, details, amount_inr
):
    (
        land_key,
        year,
        season_name,
        activity_day,
        activity_type,
        description,
        amount,
    ) = _validate_activity(
        land_id, season_year, season, activity_date, record_type, details, amount_inr
    )

    with _connection() as connection:
        land = connection.execute(
            "SELECT 1 FROM agriculture_lands WHERE id = ?", (land_key,)
        ).fetchone()
        if not land:
            raise ValueError("Agriculture land not found.")
        cursor = connection.execute(
            """
            INSERT INTO agriculture_activities
                (land_id, season_year, season, activity_date, record_type,
                 details, amount_inr, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                land_key,
                year,
                season_name,
                activity_day,
                activity_type,
                description,
                str(amount),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        activity_id = cursor.lastrowid

    return next(
        activity
        for activity in list_agriculture_activities(year, season_name)
        if activity["id"] == activity_id
    )


def _validate_harvest_sale(
    land_id,
    season_year,
    season,
    sale_date,
    crop_name,
    unit_type,
    quantity,
    unit_size_kg,
    rate_per_unit,
):
    try:
        land_key = int(str(land_id).strip())
    except (ValueError, AttributeError):
        raise ValueError("Choose a valid agriculture land.")
    if land_key <= 0:
        raise ValueError("Choose a valid agriculture land.")

    year, season_name = _validate_season_selection(season_year, season)

    date_text = str(sale_date or "").strip()
    try:
        sale_day = datetime.strptime(date_text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Sale date must use YYYY-MM-DD format.")

    crop = str(crop_name or "").strip()
    if not crop or len(crop) > 100:
        raise ValueError("Crop name is required and must be 100 characters or fewer.")

    unit = str(unit_type or "").strip().title()
    if unit not in ("Bag", "Item"):
        raise ValueError("Sale unit must be Bag or Item.")

    try:
        quantity_value = Decimal(str(quantity).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Quantity must be a whole number greater than zero.")
    if (
        not quantity_value.is_finite()
        or quantity_value <= 0
        or quantity_value != quantity_value.to_integral_value()
    ):
        raise ValueError("Quantity must be a whole number greater than zero.")
    quantity_count = int(quantity_value)

    unit_size = Decimal("0")
    if unit == "Bag":
        try:
            unit_size = Decimal(str(unit_size_kg).strip())
        except (InvalidOperation, ValueError, AttributeError):
            raise ValueError("Bag weight must be a valid number.")
        if not unit_size.is_finite() or unit_size <= 0:
            raise ValueError("Bag weight must be greater than zero.")
        try:
            unit_size = unit_size.quantize(_CENT, rounding=ROUND_HALF_UP)
        except InvalidOperation as exc:
            raise ValueError("Bag weight is too large to store.") from exc

    try:
        rate = Decimal(str(rate_per_unit).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Rate per unit must be a valid number.")
    if not rate.is_finite() or rate <= 0:
        raise ValueError("Rate per unit must be greater than zero.")
    try:
        rate = rate.quantize(_CENT, rounding=ROUND_HALF_UP)
        gross = (Decimal(quantity_count) * rate).quantize(
            _CENT, rounding=ROUND_HALF_UP
        )
    except InvalidOperation as exc:
        raise ValueError("Sale amount is too large to store.") from exc

    return (
        land_key,
        year,
        season_name,
        sale_day,
        crop,
        unit,
        quantity_count,
        unit_size,
        rate,
        gross,
    )


def create_agriculture_harvest_sale(
    land_id,
    season_year,
    season,
    sale_date,
    crop_name,
    unit_type,
    quantity,
    unit_size_kg,
    rate_per_unit,
):
    (
        land_key,
        year,
        season_name,
        sale_day,
        crop,
        unit,
        quantity_count,
        unit_size,
        rate,
        gross,
    ) = _validate_harvest_sale(
        land_id,
        season_year,
        season,
        sale_date,
        crop_name,
        unit_type,
        quantity,
        unit_size_kg,
        rate_per_unit,
    )

    with _connection() as connection:
        land = connection.execute(
            "SELECT 1 FROM agriculture_lands WHERE id = ?", (land_key,)
        ).fetchone()
        if not land:
            raise ValueError("Agriculture land not found.")
        cursor = connection.execute(
            """
            INSERT INTO agriculture_harvest_sales
                (land_id, season_year, season, sale_date, crop_name, unit_type,
                 quantity, unit_size_kg, rate_per_unit, gross_amount_inr, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                land_key,
                year,
                season_name,
                sale_day,
                crop,
                unit,
                str(quantity_count),
                str(unit_size) if unit == "Bag" else "",
                str(rate),
                str(gross),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        sale_id = cursor.lastrowid

    settlement = get_agriculture_season_settlement(year, season_name)
    return next(sale for sale in settlement["harvest_sales"] if sale["id"] == sale_id)


def get_agriculture_season_settlement(season_year, season):
    year, season_name = _validate_season_selection(season_year, season)
    with _connection() as connection:
        lands = connection.execute(
            "SELECT id, name FROM agriculture_lands ORDER BY id"
        ).fetchall()
        activities = connection.execute(
            """
            SELECT land_id, record_type, amount_inr
            FROM agriculture_activities
            WHERE season_year = ? AND season = ?
            """,
            (year, season_name),
        ).fetchall()
        sales = connection.execute(
            """
            SELECT sale.id, sale.land_id, land.name AS land_name, sale.sale_date,
                   sale.crop_name, sale.unit_type, sale.quantity, sale.unit_size_kg,
                   sale.rate_per_unit, sale.gross_amount_inr
            FROM agriculture_harvest_sales AS sale
            JOIN agriculture_lands AS land ON land.id = sale.land_id
            WHERE sale.season_year = ? AND sale.season = ?
            ORDER BY sale.sale_date DESC, sale.id DESC
            """,
            (year, season_name),
        ).fetchall()

    land_totals = {
        land["id"]: {
            "id": land["id"],
            "land_code": f"AGR-{land['id']:04d}",
            "land_name": land["name"],
            "expenses": Decimal("0.00"),
            "other_earnings": Decimal("0.00"),
            "harvest_gross": Decimal("0.00"),
        }
        for land in lands
    }

    for activity in activities:
        totals = land_totals.get(activity["land_id"])
        if totals is None:
            continue
        amount = Decimal(activity["amount_inr"])
        if activity["record_type"] == "Expense":
            totals["expenses"] += amount
        else:
            totals["other_earnings"] += amount

    harvest_sales = []
    for sale in sales:
        quantity = int(sale["quantity"])
        unit_size = (
            Decimal(sale["unit_size_kg"]) if sale["unit_size_kg"] else None
        )
        gross = Decimal(sale["gross_amount_inr"])
        totals = land_totals[sale["land_id"]]
        totals["harvest_gross"] += gross
        harvest_sales.append(
            {
                "id": sale["id"],
                "land_id": sale["land_id"],
                "land_code": f"AGR-{sale['land_id']:04d}",
                "land_name": sale["land_name"],
                "date": sale["sale_date"],
                "crop_name": sale["crop_name"],
                "unit_type": sale["unit_type"],
                "quantity": quantity,
                "unit_size_kg": float(unit_size) if unit_size is not None else None,
                "total_yield_kg": (
                    float(Decimal(quantity) * unit_size)
                    if unit_size is not None
                    else None
                ),
                "rate_per_unit": float(Decimal(sale["rate_per_unit"])),
                "gross_amount_inr": float(gross),
            }
        )

    land_summaries = []
    totals = {
        "expenses_inr": Decimal("0.00"),
        "harvest_gross_inr": Decimal("0.00"),
        "other_earnings_inr": Decimal("0.00"),
        "gross_earnings_inr": Decimal("0.00"),
        "net_earnings_inr": Decimal("0.00"),
    }
    for land_total in land_totals.values():
        expenses = land_total["expenses"]
        harvest_gross = land_total["harvest_gross"]
        other_earnings = land_total["other_earnings"]
        gross_earnings = harvest_gross + other_earnings
        net_earnings = gross_earnings - expenses
        land_summaries.append(
            {
                "land_id": land_total["id"],
                "land_code": land_total["land_code"],
                "land_name": land_total["land_name"],
                "expenses_inr": float(expenses),
                "harvest_gross_inr": float(harvest_gross),
                "other_earnings_inr": float(other_earnings),
                "gross_earnings_inr": float(gross_earnings),
                "net_earnings_inr": float(net_earnings),
            }
        )
        totals["expenses_inr"] += expenses
        totals["harvest_gross_inr"] += harvest_gross
        totals["other_earnings_inr"] += other_earnings
        totals["gross_earnings_inr"] += gross_earnings
        totals["net_earnings_inr"] += net_earnings

    return {
        "year": year,
        "season": season_name,
        "harvest_sales": harvest_sales,
        "land_summaries": land_summaries,
        "totals": {key: float(value) for key, value in totals.items()},
    }


def _new_annual_totals():
    return {
        "expenses": Decimal("0.00"),
        "harvest_gross": Decimal("0.00"),
        "other_earnings": Decimal("0.00"),
    }


def _annual_totals_payload(values):
    gross_earnings = values["harvest_gross"] + values["other_earnings"]
    totals = {
        "expenses_inr": values["expenses"],
        "harvest_gross_inr": values["harvest_gross"],
        "other_earnings_inr": values["other_earnings"],
        "gross_earnings_inr": gross_earnings,
        "net_earnings_inr": gross_earnings - values["expenses"],
    }
    return {key: float(value) for key, value in totals.items()}


def get_agriculture_year_summary(season_year):
    year = _validate_season_year(season_year)
    with _connection() as connection:
        lands = connection.execute(
            "SELECT id, name FROM agriculture_lands ORDER BY id"
        ).fetchall()
        activities = connection.execute(
            """
            SELECT land_id, season, record_type, amount_inr
            FROM agriculture_activities
            WHERE season_year = ?
            """,
            (year,),
        ).fetchall()
        sales = connection.execute(
            """
            SELECT land_id, season, gross_amount_inr
            FROM agriculture_harvest_sales
            WHERE season_year = ?
            """,
            (year,),
        ).fetchall()

    season_totals = {
        season: _new_annual_totals()
        for season, _ in AGRICULTURE_SEASONS
    }
    land_totals = {
        land["id"]: {
            "land_id": land["id"],
            "land_code": f"AGR-{land['id']:04d}",
            "land_name": land["name"],
            "totals": _new_annual_totals(),
        }
        for land in lands
    }

    for activity in activities:
        amount = Decimal(activity["amount_inr"])
        field = (
            "expenses"
            if activity["record_type"] == "Expense"
            else "other_earnings"
        )
        season_totals[activity["season"]][field] += amount
        land_totals[activity["land_id"]]["totals"][field] += amount

    for sale in sales:
        gross = Decimal(sale["gross_amount_inr"])
        season_totals[sale["season"]]["harvest_gross"] += gross
        land_totals[sale["land_id"]]["totals"]["harvest_gross"] += gross

    annual_totals = _new_annual_totals()
    season_summaries = []
    for season, label in AGRICULTURE_SEASONS:
        totals = season_totals[season]
        for field in annual_totals:
            annual_totals[field] += totals[field]
        season_summaries.append(
            {
                "season": season,
                "label": label,
                "totals": _annual_totals_payload(totals),
            }
        )

    return {
        "year": year,
        "seasons": season_summaries,
        "totals": _annual_totals_payload(annual_totals),
        "land_summaries": [
            {
                "land_id": land["land_id"],
                "land_code": land["land_code"],
                "land_name": land["land_name"],
                **_annual_totals_payload(land["totals"]),
            }
            for land in land_totals.values()
        ],
    }
