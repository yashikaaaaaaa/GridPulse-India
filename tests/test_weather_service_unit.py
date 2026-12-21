import unittest
from unittest.mock import Mock, patch

from weather.weather_service import fetch_weather, fetch_weatherapi, request_weather


class WeatherServiceTests(unittest.TestCase):
    @patch("weather.weather_service.requests.get")
    def test_valid_weather_payload(self, mock_get):
        payload = {
            "timezone": "Asia/Kolkata",
            "current": {
                "temperature_2m": 27.1,
                "relative_humidity_2m": 62,
                "apparent_temperature": 29.0,
                "precipitation": 0.0,
                "weather_code": 2,
                "wind_speed_10m": 8.5,
                "time": "2026-12-20T18:00",
            },
            "daily": {
                "time": ["2026-12-20", "2026-12-21", "2026-12-22"],
                "temperature_2m_min": [19, 19, 20],
                "temperature_2m_max": [28, 29, 29],
                "precipitation_probability_max": [10, 5, 15],
            },
        }
        response = Mock()
        response.json.return_value = payload
        response.raise_for_status.return_value = None
        mock_get.return_value = response

        result = fetch_weather(12.9716, 77.5946)
        self.assertEqual(result["condition"], "Partly cloudy")
        self.assertEqual(len(result["daily"]["time"]), 3)
        self.assertEqual(result["current"]["temperature_2m"], 27.1)

    @patch("weather.weather_service.requests.get")
    def test_incomplete_payload_is_rejected(self, mock_get):
        response = Mock()
        response.json.return_value = {"current": {}, "daily": {}}
        response.raise_for_status.return_value = None
        mock_get.return_value = response
        with self.assertRaises(ValueError):
            fetch_weather(12.9716, 77.5946)

    @patch("weather.weather_service.requests.get")
    def test_weatherapi_current_and_forecast_are_normalized(self, mock_get):
        current_response = Mock()
        current_response.json.return_value = {
            "location": {"name": "Bengaluru", "localtime": "2026-12-21 10:00"},
            "current": {
                "temp_c": 25.2,
                "humidity": 61,
                "feelslike_c": 26.1,
                "precip_mm": 0.0,
                "wind_kph": 9.0,
                "last_updated": "2026-12-21 09:45",
                "condition": {"text": "Partly cloudy"},
            },
        }
        current_response.raise_for_status.return_value = None
        forecast_response = Mock()
        forecast_response.json.return_value = {
            "forecast": {
                "forecastday": [
                    {
                        "date": "2026-12-21",
                        "day": {
                            "mintemp_c": 18.0,
                            "maxtemp_c": 27.0,
                            "daily_chance_of_rain": 10,
                            "totalprecip_mm": 0.1,
                        },
                    },
                    {
                        "date": "2026-12-22",
                        "day": {
                            "mintemp_c": 18.5,
                            "maxtemp_c": 28.0,
                            "daily_chance_of_rain": 15,
                            "totalprecip_mm": 0.0,
                        },
                    },
                ]
            }
        }
        forecast_response.raise_for_status.return_value = None
        mock_get.side_effect = [current_response, forecast_response]

        report = fetch_weatherapi(12.9716, 77.5946, "test-key", days=2)

        self.assertEqual(report["provider"], "WeatherAPI.com")
        self.assertEqual(report["current"]["temperature_2m"], 25.2)
        self.assertEqual(report["current"]["condition_text"], "Partly cloudy")
        self.assertEqual(report["observation_time"], "2026-12-21 09:45")
        self.assertEqual(report["daily"]["time"], ["2026-12-21", "2026-12-22"])
        self.assertEqual(mock_get.call_count, 2)
        self.assertNotIn("test-key", repr(report))

    def test_weatherapi_requires_key_and_free_plan_forecast_bound(self):
        with self.assertRaisesRegex(ValueError, "WEATHERAPI_KEY"):
            fetch_weatherapi(12.9716, 77.5946, "")
        with self.assertRaisesRegex(ValueError, "up to three days"):
            fetch_weatherapi(12.9716, 77.5946, "test-key", days=4)

    @patch("weather.weather_service.time.sleep")
    @patch("weather.weather_service.requests.get")
    def test_transient_provider_failure_is_retried(self, mock_get, _mock_sleep):
        unavailable = Mock(status_code=503)
        available = Mock(status_code=200)
        available.raise_for_status.return_value = None
        mock_get.side_effect = [unavailable, available]

        result = request_weather("https://api.open-meteo.com/v1/forecast", {})

        self.assertIs(result, available)
        self.assertEqual(mock_get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
