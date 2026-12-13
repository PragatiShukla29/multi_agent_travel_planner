"""Real-time weather service powered by the free Open-Meteo API."""

from typing import Any
import httpx

from backend.config import get_settings
from backend.schemas import DailyWeather, WeatherResponse

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class WeatherServiceError(Exception):
    """Raised when geocoding or weather retrieval fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _describe_weather_code(code: int | None) -> str:
    """Convert a WMO weather code into a human-readable condition."""
    if code is None:
        return "Partly cloudy"
    return WMO_WEATHER_CODES.get(code, "Variable conditions")


def _build_weather_summary(
    city: str,
    current_temp: float | None,
    current_condition: str,
    daily: list[DailyWeather],
) -> str:
    """Create a concise natural-language weather summary for agents and UI."""
    if not daily:
        return f"Current weather in {city}: {current_condition}."

    highs = [d.temp_max for d in daily]
    lows = [d.temp_min for d in daily]
    max_rain = max((d.precipitation_probability for d in daily), default=0)
    temp_range = f"{min(lows):.0f}°C to {max(highs):.0f}°C"
    now_part = f"Currently {current_temp:.1f}°C ({current_condition}). " if current_temp is not None else ""
    rain_note = (
        "Pack an umbrella as rain showers are likely."
        if max_rain >= 45
        else "Low chance of rain across the forecast window."
    )
    return f"{now_part}Expected temperatures in {city} range from {temp_range}. {rain_note}"


async def get_weather_for_city(city: str, days: int = 7) -> WeatherResponse:
    """Fetch real-time weather and multi-day forecast for a city via Open-Meteo."""
    settings = get_settings()
    forecast_days = max(1, min(days, 16))

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            geo_resp = await client.get(
                GEOCODING_URL,
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            geo_resp.raise_for_status()
            geo_data: dict[str, Any] = geo_resp.json()

            results = geo_data.get("results") or []
            if not results:
                raise WeatherServiceError(
                    f"Could not find geographic coordinates for '{city}'.",
                    status_code=404,
                )

            place = results[0]
            latitude = float(place["latitude"])
            longitude = float(place["longitude"])
            resolved_city = str(place.get("name", city))
            country = str(place.get("country", ""))
            timezone = str(place.get("timezone", "auto"))

            forecast_resp = await client.get(
                FORECAST_URL,
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,weather_code",
                    "daily": (
                        "weather_code,temperature_2m_max,temperature_2m_min,"
                        "precipitation_probability_max,wind_speed_10m_max"
                    ),
                    "timezone": timezone,
                    "forecast_days": forecast_days,
                },
            )
            forecast_resp.raise_for_status()
            forecast_data: dict[str, Any] = forecast_resp.json()

    except WeatherServiceError:
        raise
    except httpx.HTTPStatusError as exc:
        raise WeatherServiceError(
            f"Open-Meteo API returned HTTP {exc.response.status_code}.",
            status_code=502,
        ) from exc
    except httpx.HTTPError as exc:
        raise WeatherServiceError(
            f"Network error contacting Open-Meteo API: {exc}",
            status_code=502,
        ) from exc

    current = forecast_data.get("current") or {}
    current_temp = (
        float(current["temperature_2m"])
        if current.get("temperature_2m") is not None
        else None
    )
    current_condition = _describe_weather_code(current.get("weather_code"))

    daily_raw = forecast_data.get("daily") or {}
    dates = daily_raw.get("time") or []
    codes = daily_raw.get("weather_code") or []
    max_temps = daily_raw.get("temperature_2m_max") or []
    min_temps = daily_raw.get("temperature_2m_min") or []
    rain_probs = daily_raw.get("precipitation_probability_max") or []
    wind_speeds = daily_raw.get("wind_speed_10m_max") or []

    daily_list: list[DailyWeather] = []
    for idx, day_str in enumerate(dates):
        code = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 0
        t_max = float(max_temps[idx]) if idx < len(max_temps) and max_temps[idx] is not None else 25.0
        t_min = float(min_temps[idx]) if idx < len(min_temps) and min_temps[idx] is not None else 18.0
        rain = int(rain_probs[idx]) if idx < len(rain_probs) and rain_probs[idx] is not None else 0
        wind = float(wind_speeds[idx]) if idx < len(wind_speeds) and wind_speeds[idx] is not None else 10.0

        daily_list.append(
            DailyWeather(
                date=str(day_str),
                temp_max=t_max,
                temp_min=t_min,
                precipitation_probability=rain,
                weather_code=code,
                condition=_describe_weather_code(code),
                wind_speed_max=wind,
            )
        )

    summary = _build_weather_summary(resolved_city, current_temp, current_condition, daily_list)

    return WeatherResponse(
        city=resolved_city,
        country=country,
        latitude=latitude,
        longitude=longitude,
        timezone=str(forecast_data.get("timezone", timezone)),
        current_temp=current_temp,
        current_condition=current_condition,
        daily=daily_list,
        summary=summary,
    )
