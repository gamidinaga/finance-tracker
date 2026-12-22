import tempfile
import unittest
from unittest.mock import patch

import agriculture_service
import app


class AgricultureRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir_patch = patch.object(
            agriculture_service, "BASE_DATA_DIR", self.temp_dir.name
        )
        self.base_dir_patch.start()
        app.app.config["TESTING"] = True
        self.client = app.app.test_client()

    def tearDown(self):
        self.base_dir_patch.stop()
        self.temp_dir.cleanup()

    def test_land_api_supports_create_update_and_delete(self):
        response = self.client.post(
            "/api/agriculture/lands",
            json={
                "name": "South Field",
                "area_acres": "1.25",
                "location": "Village B",
                "acquisition_type": "Inherited",
            },
        )
        self.assertEqual(response.status_code, 201)
        land = response.get_json()["data"]
        self.assertEqual(land["land_id"], "AGR-0001")
        self.assertEqual(land["acquisition_type"], "Inherited")

        response = self.client.put(
            f"/api/agriculture/lands/{land['id']}",
            json={
                "name": "South Paddy Field",
                "area_acres": "2",
                "location": "",
                "acquisition_type": "Purchased by me",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["name"], "South Paddy Field")
        self.assertEqual(
            response.get_json()["data"]["acquisition_type"], "Purchased by me"
        )

        response = self.client.delete(f"/api/agriculture/lands/{land['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.client.get("/api/agriculture/lands").get_json()["data"], []
        )

    def test_land_api_returns_validation_errors(self):
        response = self.client.post(
            "/api/agriculture/lands",
            json={"name": "", "area_acres": "0"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["status"], "error")

    def test_activity_api_saves_records_to_selected_season(self):
        land_response = self.client.post(
            "/api/agriculture/lands",
            json={
                "name": "Paddy Field",
                "area_acres": "2",
                "acquisition_type": "Inherited",
            },
        )
        land_id = land_response.get_json()["data"]["id"]

        response = self.client.post(
            "/api/agriculture/activities",
            json={
                "land_id": land_id,
                "year": 2026,
                "season": "Kharif",
                "date": "2026-06-10",
                "type": "Expense",
                "details": "Fertilizer application",
                "amount_inr": "1250",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["data"]["amount_inr"], 1250)

        response = self.client.get(
            "/api/agriculture/activities?year=2026&season=Kharif"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()["data"]), 1)

        delete_response = self.client.delete(f"/api/agriculture/lands/{land_id}")
        self.assertEqual(delete_response.status_code, 409)

    def test_harvest_api_returns_calculated_season_totals(self):
        land_response = self.client.post(
            "/api/agriculture/lands",
            json={
                "name": "North Field",
                "area_acres": "2",
                "acquisition_type": "Inherited",
            },
        )
        land_id = land_response.get_json()["data"]["id"]
        response = self.client.post(
            "/api/agriculture/harvest-sales",
            json={
                "land_id": land_id,
                "year": 2026,
                "season": "Kharif",
                "date": "2026-12-04",
                "crop_name": "Paddy",
                "unit_type": "Bag",
                "quantity": 120,
                "unit_size_kg": "75",
                "rate_per_unit": "1850",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["data"]["gross_amount_inr"], 222000)
        settlement = self.client.get(
            "/api/agriculture/settlement?year=2026&season=Kharif"
        ).get_json()["data"]
        self.assertEqual(settlement["totals"]["harvest_gross_inr"], 222000)
        self.assertEqual(settlement["land_summaries"][0]["net_earnings_inr"], 222000)

    def test_year_summary_api_includes_all_three_seasons(self):
        land_response = self.client.post(
            "/api/agriculture/lands",
            json={
                "name": "Summer Field",
                "area_acres": "1",
                "acquisition_type": "Inherited",
            },
        )
        land_id = land_response.get_json()["data"]["id"]
        record_response = self.client.post(
            "/api/agriculture/activities",
            json={
                "land_id": land_id,
                "year": 2026,
                "season": "Zaid",
                "date": "2026-04-10",
                "type": "Expense",
                "details": "Summer seeds",
                "amount_inr": "500",
            },
        )
        self.assertEqual(record_response.status_code, 201)

        response = self.client.get("/api/agriculture/year-summary?year=2026")

        self.assertEqual(response.status_code, 200)
        summary = response.get_json()["data"]
        self.assertEqual(
            [season["season"] for season in summary["seasons"]],
            ["Kharif", "Rabi", "Zaid"],
        )
        self.assertEqual(summary["totals"]["expenses_inr"], 500)
        self.assertEqual(
            summary["seasons"][2]["totals"]["expenses_inr"], 500
        )


if __name__ == "__main__":
    unittest.main()
