import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import agriculture_service


class AgricultureServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir_patch = patch.object(
            agriculture_service, "BASE_DATA_DIR", self.temp_dir.name
        )
        self.base_dir_patch.start()

    def tearDown(self):
        self.base_dir_patch.stop()
        self.temp_dir.cleanup()

    def test_land_can_be_created_updated_and_deleted(self):
        land = agriculture_service.create_agriculture_land(
            "North Field", "2.5", "Village A", "Inherited"
        )

        self.assertEqual(land["land_id"], "AGR-0001")
        self.assertEqual(land["name"], "North Field")
        self.assertEqual(land["area_acres"], 2.5)
        self.assertEqual(land["location"], "Village A")
        self.assertEqual(land["acquisition_type"], "Inherited")

        updated = agriculture_service.update_agriculture_land(
            land["id"], "North Paddy Field", "3", "", "Purchased by me"
        )
        self.assertEqual(updated["land_id"], "AGR-0001")
        self.assertEqual(updated["name"], "North Paddy Field")
        self.assertEqual(updated["area_acres"], 3)
        self.assertEqual(updated["location"], "")
        self.assertEqual(updated["acquisition_type"], "Purchased by me")

        agriculture_service.delete_agriculture_land(land["id"])
        self.assertEqual(agriculture_service.list_agriculture_lands(), [])

    def test_land_names_are_case_insensitively_unique(self):
        land = agriculture_service.create_agriculture_land("East Field", "1")
        self.assertEqual(land["acquisition_type"], "Purchased by me")

        with self.assertRaisesRegex(ValueError, "already exists"):
            agriculture_service.create_agriculture_land("east field", "2")

    def test_invalid_area_is_rejected_without_creating_a_land(self):
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            agriculture_service.create_agriculture_land("West Field", "0")

        self.assertEqual(agriculture_service.list_agriculture_lands(), [])

    def test_invalid_acquisition_type_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Choose Inherited or Purchased by me"):
            agriculture_service.create_agriculture_land(
                "West Field", "1", acquisition_type="Gift"
            )

        self.assertEqual(agriculture_service.list_agriculture_lands(), [])

    def test_existing_land_rows_migrate_as_not_specified(self):
        database_path = os.path.join(self.temp_dir.name, "Agriculture.db")
        connection = sqlite3.connect(database_path)
        try:
            connection.executescript(
                """
                CREATE TABLE agriculture_lands (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    area_acres TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                INSERT INTO agriculture_lands
                    (name, area_acres, location, created_at)
                VALUES ('Legacy Field', '1.50', 'Village C', '2026-12-01 10:00:00');
                """
            )
        finally:
            connection.close()

        lands = agriculture_service.list_agriculture_lands()
        self.assertEqual(len(lands), 1)
        self.assertEqual(lands[0]["name"], "Legacy Field")
        self.assertEqual(lands[0]["acquisition_type"], "Not specified")

    def test_activity_is_saved_and_filtered_by_season(self):
        land = agriculture_service.create_agriculture_land(
            "Paddy Field", "2", acquisition_type="Inherited"
        )
        expense = agriculture_service.create_agriculture_activity(
            land["id"],
            "2026",
            "kharif",
            "2026-06-10",
            "expense",
            "Fertilizer application",
            "1250.50",
        )
        agriculture_service.create_agriculture_activity(
            land["id"],
            2026,
            "Rabi",
            "2026-12-01",
            "Earning",
            "Paddy sale",
            "5000",
        )

        self.assertEqual(expense["land_code"], "AGR-0001")
        self.assertEqual(expense["land_name"], "Paddy Field")
        self.assertEqual(expense["type"], "Expense")
        self.assertEqual(expense["amount_inr"], 1250.5)
        kharif_records = agriculture_service.list_agriculture_activities(
            2026, "Kharif"
        )
        self.assertEqual(len(kharif_records), 1)
        self.assertEqual(kharif_records[0]["details"], "Fertilizer application")
        self.assertEqual(
            agriculture_service.list_agriculture_activities(2026, "Rabi")[0]["type"],
            "Earning",
        )

    def test_land_with_activity_cannot_be_deleted(self):
        land = agriculture_service.create_agriculture_land("Paddy Field", "2")
        agriculture_service.create_agriculture_activity(
            land["id"], 2026, "Kharif", "2026-06-10", "Expense", "Seeds", "250"
        )

        with self.assertRaisesRegex(ValueError, "cannot be deleted"):
            agriculture_service.delete_agriculture_land(land["id"])

    def test_invalid_activity_details_are_rejected(self):
        land = agriculture_service.create_agriculture_land("Paddy Field", "2")

        with self.assertRaisesRegex(ValueError, "Activity date"):
            agriculture_service.create_agriculture_activity(
                land["id"], 2026, "Kharif", "not-a-date", "Expense", "Seeds", "250"
            )
        with self.assertRaisesRegex(ValueError, "Amount must be greater than zero"):
            agriculture_service.create_agriculture_activity(
                land["id"], 2026, "Kharif", "2026-06-10", "Expense", "Seeds", "0"
            )
        self.assertEqual(
            agriculture_service.list_agriculture_activities(2026, "Kharif"), []
        )

    def test_season_settlement_calculates_harvest_and_net_totals(self):
        north = agriculture_service.create_agriculture_land("North Field", "2")
        south = agriculture_service.create_agriculture_land("South Field", "3")
        agriculture_service.create_agriculture_activity(
            north["id"], 2026, "Kharif", "2026-06-10", "Expense", "Fertilizer", "80000"
        )
        agriculture_service.create_agriculture_activity(
            south["id"], 2026, "Kharif", "2026-06-11", "Expense", "Seeds", "50000"
        )
        agriculture_service.create_agriculture_activity(
            south["id"], 2026, "Kharif", "2026-07-01", "Earning", "Subsidy", "5000"
        )
        agriculture_service.create_agriculture_harvest_sale(
            north["id"], 2026, "Kharif", "2026-12-04",
            "Paddy", "Bag", 120, "75", "1850"
        )
        agriculture_service.create_agriculture_harvest_sale(
            south["id"], 2026, "Kharif", "2026-12-04",
            "Paddy", "Bag", 80, "75", "1850"
        )

        settlement = agriculture_service.get_agriculture_season_settlement(
            2026, "Kharif"
        )

        self.assertEqual(settlement["totals"]["expenses_inr"], 130000)
        self.assertEqual(settlement["totals"]["harvest_gross_inr"], 370000)
        self.assertEqual(settlement["totals"]["other_earnings_inr"], 5000)
        self.assertEqual(settlement["totals"]["gross_earnings_inr"], 375000)
        self.assertEqual(settlement["totals"]["net_earnings_inr"], 245000)
        self.assertEqual(settlement["harvest_sales"][0]["total_yield_kg"], 6000)
        self.assertEqual(settlement["land_summaries"][0]["net_earnings_inr"], 142000)

    def test_year_summary_aggregates_all_seasons_and_lands(self):
        land = agriculture_service.create_agriculture_land("Paddy Field", "2")
        agriculture_service.create_agriculture_activity(
            land["id"], 2026, "Kharif", "2026-06-10",
            "Expense", "Fertilizer", "1000"
        )
        agriculture_service.create_agriculture_activity(
            land["id"], 2026, "Rabi", "2026-12-10",
            "Earning", "Other income", "250"
        )
        agriculture_service.create_agriculture_activity(
            land["id"], 2026, "Zaid", "2026-04-10",
            "Expense", "Seeds", "500"
        )
        agriculture_service.create_agriculture_harvest_sale(
            land["id"], 2026, "Kharif", "2026-10-10",
            "Paddy", "Bag", 2, "75", "100"
        )
        agriculture_service.create_agriculture_harvest_sale(
            land["id"], 2026, "Zaid", "2026-06-10",
            "Paddy", "Item", 4, "", "50"
        )

        summary = agriculture_service.get_agriculture_year_summary(2026)

        self.assertEqual(
            [season["label"] for season in summary["seasons"]],
            ["Kharif (Monsoon)", "Rabi (Winter)", "Zaid (Summer)"],
        )
        self.assertEqual(summary["totals"]["expenses_inr"], 1500)
        self.assertEqual(summary["totals"]["harvest_gross_inr"], 400)
        self.assertEqual(summary["totals"]["other_earnings_inr"], 250)
        self.assertEqual(summary["totals"]["gross_earnings_inr"], 650)
        self.assertEqual(summary["totals"]["net_earnings_inr"], -850)
        self.assertEqual(
            summary["seasons"][2]["totals"]["net_earnings_inr"], -300
        )
        self.assertEqual(
            summary["land_summaries"][0]["net_earnings_inr"], -850
        )

    def test_existing_season_tables_migrate_to_support_zaid(self):
        database_path = os.path.join(self.temp_dir.name, "Agriculture.db")
        connection = sqlite3.connect(database_path)
        try:
            connection.executescript(
                """
                CREATE TABLE agriculture_lands (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    area_acres TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    acquisition_type TEXT NOT NULL DEFAULT 'Not specified',
                    created_at TEXT NOT NULL
                );
                INSERT INTO agriculture_lands
                    (id, name, area_acres, location, acquisition_type, created_at)
                VALUES (1, 'Legacy Field', '1.00', '', 'Inherited', '2026-01-01');

                CREATE TABLE agriculture_activities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    land_id INTEGER NOT NULL REFERENCES agriculture_lands(id) ON DELETE RESTRICT,
                    season_year INTEGER NOT NULL,
                    season TEXT NOT NULL CHECK (season IN ('Kharif', 'Rabi')),
                    activity_date TEXT NOT NULL,
                    record_type TEXT NOT NULL CHECK (record_type IN ('Expense', 'Earning')),
                    details TEXT NOT NULL,
                    amount_inr TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                INSERT INTO agriculture_activities
                    (id, land_id, season_year, season, activity_date, record_type, details, amount_inr, created_at)
                VALUES (1, 1, 2026, 'Kharif', '2026-06-01', 'Expense', 'Legacy fertilizer', '50', '2026-06-01');

                CREATE TABLE agriculture_harvest_sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    land_id INTEGER NOT NULL REFERENCES agriculture_lands(id) ON DELETE RESTRICT,
                    season_year INTEGER NOT NULL,
                    season TEXT NOT NULL CHECK (season IN ('Kharif', 'Rabi')),
                    sale_date TEXT NOT NULL,
                    crop_name TEXT NOT NULL,
                    unit_type TEXT NOT NULL CHECK (unit_type IN ('Bag', 'Item')),
                    quantity TEXT NOT NULL,
                    unit_size_kg TEXT NOT NULL DEFAULT '',
                    rate_per_unit TEXT NOT NULL,
                    gross_amount_inr TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                INSERT INTO agriculture_harvest_sales
                    (id, land_id, season_year, season, sale_date, crop_name, unit_type, quantity, unit_size_kg, rate_per_unit, gross_amount_inr, created_at)
                VALUES (1, 1, 2026, 'Kharif', '2026-10-01', 'Paddy', 'Bag', '1', '75', '100', '100', '2026-10-01');
                """
            )
        finally:
            connection.close()

        agriculture_service.create_agriculture_activity(
            1, 2026, "Zaid", "2026-04-10", "Expense", "Summer seeds", "25"
        )
        agriculture_service.create_agriculture_harvest_sale(
            1, 2026, "Zaid", "2026-06-10", "Paddy", "Item", 2, "", "50"
        )

        summary = agriculture_service.get_agriculture_year_summary(2026)
        self.assertEqual(summary["totals"]["expenses_inr"], 75)
        self.assertEqual(summary["totals"]["harvest_gross_inr"], 200)
        self.assertEqual(summary["totals"]["net_earnings_inr"], 125)
        self.assertEqual(summary["seasons"][0]["totals"]["expenses_inr"], 50)

    def test_item_harvest_sale_does_not_require_weight(self):
        land = agriculture_service.create_agriculture_land("Orchard", "1")

        sale = agriculture_service.create_agriculture_harvest_sale(
            land["id"], 2026, "Rabi", "2026-12-04",
            "Mango", "Item", 10, "", "25"
        )

        self.assertEqual(sale["gross_amount_inr"], 250)
        self.assertIsNone(sale["unit_size_kg"])
        self.assertIsNone(sale["total_yield_kg"])

    def test_land_with_harvest_sale_cannot_be_deleted(self):
        land = agriculture_service.create_agriculture_land("Paddy Field", "2")
        agriculture_service.create_agriculture_harvest_sale(
            land["id"], 2026, "Kharif", "2026-12-04",
            "Paddy", "Bag", 1, "75", "1800"
        )

        with self.assertRaisesRegex(ValueError, "cannot be deleted"):
            agriculture_service.delete_agriculture_land(land["id"])


if __name__ == "__main__":
    unittest.main()
