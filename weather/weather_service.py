"""Open-Meteo weather service used as contextual information by GridPulse India.

This module does not estimate electricity demand or claim a validated weather/grid model.
"""
from __future__ import annotations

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


def fetch_weather(latitude: float, longitude: float, timeout: int = 12) -> dict:
    """Fetch current conditions and a three-day forecast from Open-Meteo."""
    params = {
        "latitude": float(latitude),
        "longitude": float(longitude),
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 3,
        "timezone": "Asia/Kolkata",
        "wind_speed_unit": "kmh",
    }
    response = request_weather(
        "https://api.open-meteo.com/v1/forecast", params, timeout=timeout
    )
    payload = response.json()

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
        "precipitation_probability_max",
    ]
    if any(key not in current for key in required_current):
        raise ValueError("Current weather fields are missing from the provider response.")
    if any(key not in daily for key in required_daily):
        raise ValueError("Forecast fields are missing from the provider response.")
    if not daily["time"] or len(daily["time"]) != 3:
        raise ValueError("The provider did not return the expected three-day forecast.")

    result = dict(payload)
    result["condition"] = WEATHER_CODES.get(int(current["weather_code"]), "Weather conditions unavailable")
    result["provider"] = "Open-Meteo"
    result["observation_time"] = current["time"]
    return result


def fetch_weatherapi(
    latitude: float,
    longitude: float,
    api_key: str,
    days: int = 3,
    timeout: int = 12,
) -> dict:
    """Fetch WeatherAPI.com current observations and the Free-plan forecast."""
    if not api_key or not api_key.strip():
        raise ValueError("WEATHERAPI_KEY is required to use WeatherAPI.com.")
    if not 1 <= days <= 3:
        raise ValueError("WeatherAPI.com Free-plan forecast supports up to three days.")

    location_query = f"{float(latitude)},{float(longitude)}"
    auth_params = {"key": api_key.strip(), "q": location_query, "aqi": "no"}
    current_response = request_weather(
        "https://api.weatherapi.com/v1/current.json",
        auth_params,
        timeout=timeout,
    )
    forecast_response = request_weather(
        "https://api.weatherapi.com/v1/forecast.json",
        {**auth_params, "days": days, "alerts": "no"},
        timeout=timeout,
    )
    current_payload = current_response.json()
    forecast_payload = forecast_response.json()
    current = current_payload.get("current")
    forecast_days = forecast_payload.get("forecast", {}).get("forecastday")
    location = current_payload.get("location", {})
    if not isinstance(current, dict) or not isinstance(forecast_days, list):
        raise ValueError("WeatherAPI.com returned an incomplete current/forecast response.")
    if not forecast_days:
        raise ValueError("WeatherAPI.com returned no forecast days.")

    condition = current.get("condition")
    current_values = {
        "temperature_2m": current.get("temp_c"),
        "relative_humidity_2m": current.get("humidity"),
        "apparent_temperature": current.get("feelslike_c"),
        "precipitation": current.get("precip_mm"),
        "weather_code": None,
        "wind_speed_10m": current.get("wind_kph"),
        "condition_text": condition.get("text") if isinstance(condition, dict) else None,
        "time": current.get("last_updated") or location.get("localtime"),
    }
    daily = {
        "time": [],
        "temperature_2m_min": [],
        "temperature_2m_max": [],
        "precipitation_probability_max": [],
        "precipitation_sum": [],
    }
    for day in forecast_days:
        if not isinstance(day, dict):
            continue
        values = day.get("day") if isinstance(day.get("day"), dict) else {}
        daily["time"].append(day.get("date"))
        daily["temperature_2m_min"].append(values.get("mintemp_c"))
        daily["temperature_2m_max"].append(values.get("maxtemp_c"))
        daily["precipitation_probability_max"].append(
            values.get("daily_chance_of_rain")
        )
        daily["precipitation_sum"].append(values.get("totalprecip_mm"))
    if any(not value for value in daily["time"]):
        raise ValueError("WeatherAPI.com returned a forecast day without a date.")

    return {
        "current": current_values,
        "daily": daily,
        "provider": "WeatherAPI.com",
        "observation_time": current_values["time"],
        "location": location,
    }
