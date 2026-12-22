import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import app as finance_app


class FxRateHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.cache_path = os.path.join(self.temp_dir.name, "fx_rate_cache.json")
        self.cache_patch = patch.object(finance_app, "FX_CACHE_FILE", self.cache_path)
        self.cache_patch.start()
        self.client = finance_app.app.test_client()

    def tearDown(self):
        self.cache_patch.stop()
        self.temp_dir.cleanup()

    def test_live_refresh_stores_daily_sample_with_provider_rate_date(self):
        provider_date = "Wed, 02 Dec 2026 00:02:32 +0000"
        observation_date = date.today().isoformat()
        for rate in (22.3807, 22.4100):
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = json.dumps({
                "rates": {"INR": rate},
                "time_last_update_utc": provider_date,
            }).encode("utf-8")
            with patch("app.urllib.request.urlopen", return_value=response):
                result = self.client.get("/api/fx-rate?provider=exchange_rate_api")
            self.assertEqual(result.status_code, 200)
            self.assertIn("no-store", result.headers.get("Cache-Control", ""))

        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)

        self.assertEqual(len(cache["history"]["exchange_rate_api"]), 1)
        self.assertEqual(
            cache["history"]["exchange_rate_api"][observation_date]["myr_to_inr"],
            22.41,
        )
        self.assertEqual(
            cache["history"]["exchange_rate_api"][observation_date]["rate_date"],
            "2026-12-02",
        )
        self.assertEqual(cache["provider_rates"]["exchange_rate_api"]["myr_to_inr"], 22.41)
        self.assertEqual(cache["myr_to_inr"], 22.41)

        trend = self.client.get(
            "/api/fx-rate/history?provider=exchange_rate_api"
            f"&from_date={observation_date}&to_date={observation_date}"
        )
        self.assertEqual(trend.status_code, 200)
        self.assertEqual(
            trend.get_json()["data"][0]["rate_date"],
            "2026-12-02",
        )

    def test_live_providers_keep_separate_rates_on_the_same_date(self):
        responses = [
            {
                "rate": 22.31,
                "date": "2026-12-02",
            },
            {
                "rates": {"INR": 22.41},
                "time_last_update_utc": "Wed, 02 Dec 2026 00:02:32 +0000",
            },
        ]
        for provider, body in zip(("frankfurter", "exchange_rate_api"), responses):
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = json.dumps(body).encode("utf-8")
            with patch("app.urllib.request.urlopen", return_value=response):
                result = self.client.get(f"/api/fx-rate?provider={provider}")
            self.assertEqual(result.status_code, 200)
            self.assertIn("no-store", result.headers.get("Cache-Control", ""))

        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)

        self.assertEqual(
            cache["history"]["frankfurter"][date.today().isoformat()]["myr_to_inr"],
            22.31,
        )
        self.assertEqual(
            cache["history"]["exchange_rate_api"][date.today().isoformat()]["myr_to_inr"],
            22.41,
        )
        self.assertEqual(
            cache["history"]["frankfurter"][date.today().isoformat()]["rate_date"],
            "2026-12-02",
        )
        self.assertEqual(
            cache["history"]["exchange_rate_api"][date.today().isoformat()]["rate_date"],
            "2026-12-02",
        )
        self.assertEqual(cache["provider_rates"]["frankfurter"]["myr_to_inr"], 22.31)
        self.assertEqual(cache["provider_rates"]["exchange_rate_api"]["myr_to_inr"], 22.41)

        with patch("app.urllib.request.urlopen", side_effect=OSError("offline")):
            offline_rate = self.client.get("/api/fx-rate?provider=frankfurter")
        self.assertEqual(offline_rate.get_json()["data"]["myr_to_inr"], 22.31)
        self.assertEqual(
            offline_rate.get_json()["data"]["source"],
            "Cached (Offline) · Frankfurter v2",
        )

    def test_daily_refresh_fetches_each_provider_only_once_per_local_day(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "rate": 22.31,
            "date": date.today().isoformat(),
        }).encode("utf-8")
        with patch("app.urllib.request.urlopen", return_value=response) as urlopen:
            first = self.client.get("/api/fx-rate?provider=frankfurter&daily=1")
            second = self.client.get("/api/fx-rate?provider=frankfurter&daily=1")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(
            second.get_json()["data"]["source"],
            "Cached · Frankfurter v2",
        )

    def test_daily_cached_rate_repairs_missing_local_history_observation(self):
        today = date.today()
        yesterday = (today - timedelta(days=1)).isoformat()
        with open(self.cache_path, "w", encoding="utf-8") as cache_file:
            json.dump({
                "myr_to_inr": 22.3351,
                "inr_to_myr": 0.044773,
                "source": "Live · ExchangeRate-API",
                "updated_at": "2026-12-03 09:37",
                "history": {
                    "exchange_rate_api": {
                        yesterday: {
                            "myr_to_inr": 22.3351,
                            "inr_to_myr": 0.044773,
                            "source": (
                                "Live · ExchangeRate-API "
                                "(Wed, 03 Dec 2026 00:02:31 +0000)"
                            ),
                            "updated_at": "2026-12-03 09:37",
                        }
                    }
                },
                "provider_rates": {
                    "exchange_rate_api": {
                        "myr_to_inr": 22.3351,
                        "inr_to_myr": 0.044773,
                        "source": (
                            "Live · ExchangeRate-API "
                            "(Wed, 03 Dec 2026 00:02:31 +0000)"
                        ),
                        "updated_at": "2026-12-03 09:37",
                        "checked_on": today.isoformat(),
                    }
                },
            }, cache_file)

        with patch(
            "app.urllib.request.urlopen",
            side_effect=AssertionError("daily rate is already cached"),
        ):
            result = self.client.get(
                "/api/fx-rate?provider=exchange_rate_api&daily=1"
            )

        self.assertEqual(result.status_code, 200)
        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
        today_observation = cache["history"]["exchange_rate_api"][today.isoformat()]
        self.assertEqual(today_observation["myr_to_inr"], 22.3351)
        self.assertEqual(today_observation["rate_date"], yesterday)

    def test_background_provider_collection_does_not_replace_current_rate(self):
        responses = [
            {"rate": 22.31, "date": "2026-12-02"},
            {
                "rates": {"INR": 22.41},
                "time_last_update_utc": "Wed, 02 Dec 2026 00:02:32 +0000",
            },
        ]
        for provider, body, query in (
            ("frankfurter", responses[0], "daily=1"),
            ("exchange_rate_api", responses[1], "daily=1&background=1"),
        ):
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = json.dumps(body).encode("utf-8")
            with patch("app.urllib.request.urlopen", return_value=response):
                result = self.client.get(f"/api/fx-rate?provider={provider}&{query}")
            self.assertEqual(result.status_code, 200)

        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
        self.assertEqual(cache["myr_to_inr"], 22.31)
        self.assertEqual(cache["provider_rates"]["exchange_rate_api"]["myr_to_inr"], 22.41)

    def test_frankfurter_history_backfills_missing_dates_once_per_range_and_day(self):
        responses = [
            {"date": "2026-12-02", "base": "MYR", "quote": "INR", "rate": 22.333},
            {"date": "2026-12-03", "base": "MYR", "quote": "INR", "rate": 22.324},
        ]
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(responses).encode("utf-8")
        url = (
            "/api/fx-rate/history?provider=frankfurter"
            "&from_date=2026-12-02&to_date=2026-12-03"
        )
        with patch("app.urllib.request.urlopen", return_value=response) as urlopen:
            first = self.client.get(url)
            second = self.client.get(url)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(
            [row["date"] for row in first.get_json()["data"]],
            ["2026-12-02", "2026-12-03"],
        )
        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
        self.assertEqual(
            cache["history"]["frankfurter"]["2026-12-03"]["source"],
            "Historical · Frankfurter v2 (2026-12-03)",
        )

    def test_history_endpoint_filters_dates_and_rejects_reversed_range(self):
        with open(self.cache_path, "w", encoding="utf-8") as cache_file:
            json.dump({
                "myr_to_inr": 22.4,
                "source": "Live · ExchangeRate-API",
                "history": {
                    "2026-12-01": {
                        "myr_to_inr": 22.3,
                        "source": "Live · Frankfurter v2",
                    },
                    "2026-12-02": {
                        "myr_to_inr": 22.4,
                        "source": "Live · ExchangeRate-API",
                    },
                },
            }, cache_file)

        with patch(
            "app.urllib.request.urlopen",
            side_effect=AssertionError("not a historical API"),
        ):
            result = self.client.get(
                "/api/fx-rate/history?provider=exchange_rate_api"
                "&from_date=2026-12-02&to_date=2026-12-02"
            )
        self.assertEqual(result.status_code, 200)
        self.assertEqual([rate["date"] for rate in result.get_json()["data"]], ["2026-12-02"])

        other_provider = self.client.get("/api/fx-rate/history?provider=frankfurter")
        self.assertEqual(
            [rate["date"] for rate in other_provider.get_json()["data"]],
            ["2026-12-01"],
        )

        invalid = self.client.get(
            "/api/fx-rate/history?from_date=2026-12-03&to_date=2026-12-02"
        )
        self.assertEqual(invalid.status_code, 400)

    def test_manual_rate_is_recorded_in_daily_history(self):
        result = self.client.post(
            "/api/fx-rate",
            json={"myr_to_inr": 22.5, "source": "Manual Override"},
        )
        self.assertEqual(result.status_code, 200)

        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)

        observation = next(iter(cache["history"]["manual_override"].values()))
        self.assertEqual(observation["myr_to_inr"], 22.5)
        self.assertEqual(observation["source"], "Manual Override")
        with patch("app.urllib.request.urlopen", side_effect=OSError("offline")):
            current_rate = self.client.get("/api/fx-rate")
        self.assertNotIn("history", current_rate.get_json()["data"])

    def test_live_history_updates_while_manual_rate_stays_active(self):
        manual_result = self.client.post(
            "/api/fx-rate",
            json={"myr_to_inr": 20.0, "source": "Manual Override"},
        )
        self.assertEqual(manual_result.status_code, 200)

        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "rates": {"INR": 22.4},
            "time_last_update_utc": "Tue, 01 Dec 2026 00:02:32 +0000",
        }).encode("utf-8")
        with patch("app.urllib.request.urlopen", return_value=response):
            current_rate = self.client.get("/api/fx-rate?provider=exchange_rate_api")

        self.assertEqual(current_rate.get_json()["data"]["source"], "Manual Override")
        self.assertEqual(current_rate.get_json()["data"]["myr_to_inr"], 20.0)
        with open(self.cache_path, "r", encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
        self.assertEqual(cache["source"], "Manual Override")
        self.assertEqual(
            cache["history"]["exchange_rate_api"][date.today().isoformat()]["myr_to_inr"],
            22.4,
        )


if __name__ == "__main__":
    unittest.main()
