import unittest
from unittest.mock import Mock, patch

from weather.weather_service import fetch_weather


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


if __name__ == "__main__":
    unittest.main()
