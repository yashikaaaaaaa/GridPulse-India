"""Open-Meteo weather service used as contextual information by GridPulse India.

This module does not estimate electricity demand or claim a validated weather/grid model.
"""
from __future__ import annotations

import math
import re
import time

import requests

WEATHER_CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "New Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777),
    "Chennai": (13.0827, 80.2707),
    "Kolkata": (22.5726, 88.3639),
    "Hyderabad": (17.3850, 78.4867),
    "Bhubaneswar": (20.2961, 85.8245),
    "Ahmedabad": (23.0225, 72.5714),
    "Jaipur": (26.9124, 75.7873),
    "Lucknow": (26.8467, 80.9462),
    "Guwahati": (26.1445, 91.7362),
    "Thiruvananthapuram": (8.5241, 76.9366),
}

WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle",
    53: "Moderate drizzle", 55: "Dense drizzle", 56: "Freezing drizzle",
    57: "Dense freezing drizzle", 61: "Slight rain", 63: "Moderate rain",
    65: "Heavy rain", 66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Slight snowfall", 73: "Moderate snowfall", 75: "Heavy snowfall",
    77: "Snow grains", 80: "Slight rain showers", 81: "Moderate rain showers",
    82: "Violent rain showers", 85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail",
}


def request_weather(url: str, params: dict, timeout: int = 12) -> requests.Response:
    """Retry transient Open-Meteo connection and availability failures."""
    transient_statuses = {429, 500, 502, 503, 504}
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            if response.status_code in transient_statuses and attempt < 2:
                time.sleep(0.5 * (2 ** attempt))
                continue
            response.raise_for_status()
            return response
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 2:
                raise
            time.sleep(0.5 * (2 ** attempt))

    raise RuntimeError("Weather request retries were exhausted.")


def fetch_weather(
    latitude: float,
    longitude: float,
    timeout: int = 12,
    forecast_days: int = 5,
) -> dict:
    """Fetch Open-Meteo current conditions and the requested forecast days."""
    if (
        not isinstance(forecast_days, int)
        or isinstance(forecast_days, bool)
        or not 1 <= forecast_days <= 16
    ):
        raise ValueError("forecast_days must be an integer from 1 to 16.")
    latitude = float(latitude)
    longitude = float(longitude)
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise ValueError("Weather coordinates must be valid latitude/longitude values.")

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "daily": (
            "temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,precipitation_sum"
        ),
        "forecast_days": forecast_days,
        "timezone": "Asia/Kolkata",
        "wind_speed_unit": "kmh",
    }
    response = request_weather(
        "https://api.open-meteo.com/v1/forecast", params, timeout=timeout
    )
    try:
        payload = response.json()
    except ValueError as error:
        raise ValueError("Open-Meteo returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise ValueError("Open-Meteo returned an invalid response payload.")

    current = payload.get("current")
    daily = payload.get("daily")
    if not isinstance(current, dict) or not isinstance(daily, dict):
        raise ValueError("Weather provider returned an incomplete response.")
    required_current = [
        "temperature_2m", "relative_humidity_2m", "apparent_temperature",
        "precipitation", "weather_code", "wind_speed_10m", "time",
    ]
    required_daily = [
        "time", "temperature_2m_min", "temperature_2m_max",
        "precipitation_probability_max", "precipitation_sum",
    ]
    if any(key not in current for key in required_current):
        raise ValueError("Current weather fields are missing from the provider response.")
    if any(key not in daily for key in required_daily):
        raise ValueError("Forecast fields are missing from the provider response.")
    if not isinstance(daily["time"], list) or len(daily["time"]) != forecast_days:
        raise ValueError(
            f"The provider did not return the expected {forecast_days}-day forecast."
        )
    if any(not isinstance(day, str) or not day.strip() for day in daily["time"]):
        raise ValueError("Forecast dates are missing or invalid.")
    for field in required_daily[1:]:
        if not isinstance(daily[field], list) or len(daily[field]) != forecast_days:
            raise ValueError(
                f"Forecast field {field} does not match the returned forecast dates."
            )

    result = dict(payload)
    try:
        weather_code = int(current["weather_code"])
    except (TypeError, ValueError):
        weather_code = None
    result["condition"] = WEATHER_CODES.get(
        weather_code, "Weather conditions unavailable"
    )
    result["provider"] = "Open-Meteo"
    result["observation_time"] = current["time"]
    result["data_type"] = "current_conditions_and_forecast"
    result["http_status"] = response.status_code
    return result


def weather_request_error(error: Exception) -> str:
    """Format Open-Meteo network errors without suggesting another provider."""
    if isinstance(error, requests.Timeout):
        return "Open-Meteo did not respond before the request timeout. Please try again."
    if isinstance(error, requests.ConnectionError):
        return "Could not connect to Open-Meteo. Check internet access and try again."
    if isinstance(error, requests.HTTPError):
        response = error.response
        status = response.status_code if response is not None else "unknown"
        detail = ""
        if response is not None:
            detail = re.sub(r"\s+", " ", response.text or "").strip()
            if detail.startswith("<"):
                detail = ""
            detail = detail[:240]
        suffix = f" Provider message: {detail}" if detail else ""
        return f"Open-Meteo returned HTTP {status}.{suffix}"
    return f"Open-Meteo could not be reached: {error}"
