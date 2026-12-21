"""Live smoke test for the Open-Meteo integration. Run: python -m weather.test_weather_service"""
from weather.weather_service import WEATHER_CITIES, fetch_weather

for city in ("Bengaluru", "New Delhi"):
    latitude, longitude = WEATHER_CITIES[city]
    report = fetch_weather(latitude, longitude)
    current = report["current"]
    print(
        f"\nHTTP {report['http_status']} | {city} | "
        f"{report['condition']} | {current['time']}"
    )
    print(f"Temperature: {current['temperature_2m']} °C")
    print(f"Feels like: {current['apparent_temperature']} °C")
    print(f"Humidity: {current['relative_humidity_2m']}%")
    print(f"Wind: {current['wind_speed_10m']} km/h")
    print("Forecast days:", ", ".join(report["daily"]["time"]))
print("\nWEATHER SERVICE TEST PASSED")
