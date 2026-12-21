import unittest
from unittest.mock import Mock, patch

import requests

from weather.weather_service import (
    fetch_weather,
    request_weather,
    weather_request_error,
)


def valid_payload(days=5):
    dates = [f"2026-12-{20 + index:02d}" for index in range(days)]
    return {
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
            "time": dates,
            "temperature_2m_min": [19] * days,
            "temperature_2m_max": [28] * days,
            "precipitation_probability_max": [10] * days,
            "precipitation_sum": [0.0] * days,
        },
    }


class WeatherServiceTests(unittest.TestCase):
    @patch("weather.weather_service.requests.get")
    def test_valid_open_meteo_current_conditions_and_five_day_forecast(self, mock_get):
        response = Mock()
        response.status_code = 200
        response.json.return_value = valid_payload()
        response.raise_for_status.return_value = None
        mock_get.return_value = response

        result = fetch_weather(12.9716, 77.5946)

        self.assertEqual(result["condition"], "Partly cloudy")
        self.assertEqual(result["data_type"], "current_conditions_and_forecast")
        self.assertEqual(result["http_status"], 200)
        self.assertEqual(len(result["daily"]["time"]), 5)
        self.assertEqual(result["current"]["temperature_2m"], 27.1)
        self.assertEqual(
            mock_get.call_args.kwargs["params"]["forecast_days"],
            5,
        )
        self.assertEqual(
            mock_get.call_args.kwargs["params"]["timezone"],
            "Asia/Kolkata",
        )

    @patch("weather.weather_service.requests.get")
    def test_incomplete_or_misaligned_payload_is_rejected(self, mock_get):
        response = Mock()
        response.json.return_value = {"current": {}, "daily": {}}
        response.raise_for_status.return_value = None
        mock_get.return_value = response
        with self.assertRaises(ValueError):
            fetch_weather(12.9716, 77.5946)

        response.json.return_value = valid_payload()
        response.json.return_value["daily"]["temperature_2m_max"].pop()
        with self.assertRaisesRegex(ValueError, "does not match"):
            fetch_weather(12.9716, 77.5946)

    def test_invalid_forecast_length_is_rejected_without_a_request(self):
        with patch("weather.weather_service.requests.get") as mock_get:
            with self.assertRaisesRegex(ValueError, "1 to 16"):
                fetch_weather(12.9716, 77.5946, forecast_days=0)
        mock_get.assert_not_called()

    def test_invalid_coordinates_are_rejected_without_a_request(self):
        with patch("weather.weather_service.requests.get") as mock_get:
            with self.assertRaisesRegex(ValueError, "valid latitude/longitude"):
                fetch_weather(91, 77.5946)
        mock_get.assert_not_called()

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

    @patch("weather.weather_service.time.sleep")
    @patch("weather.weather_service.requests.get")
    def test_http_469_is_not_retried_and_message_keeps_status(self, mock_get, _sleep):
        response = Mock(status_code=469, text="Access denied by provider")
        response.raise_for_status.side_effect = requests.HTTPError(
            "469 Client Error",
            response=response,
        )
        mock_get.return_value = response

        with self.assertRaises(requests.HTTPError) as raised:
            request_weather("https://api.open-meteo.com/v1/forecast", {})

        self.assertEqual(mock_get.call_count, 1)
        message = weather_request_error(raised.exception)
        self.assertIn("Open-Meteo returned HTTP 469", message)
        self.assertIn("Access denied by provider", message)
        self.assertNotIn("WeatherAPI", message)


if __name__ == "__main__":
    unittest.main()
