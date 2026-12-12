"""Open-Meteo Weather (Forecast) API client.

Docs: https://open-meteo.com/en/docs
- `wind_speed_unit=ms` -> every wind speed/gust is returned in m/s.
- `current` is based on 15-minutely model data; `current.interval` (seconds) is the
  backward-looking window for shortwave_radiation (mean), precipitation (sum) and
  wind_gusts_10m (max). Other current variables are instantaneous.
- Hourly shortwave_radiation is the mean of the preceding hour; hourly
  precipitation is the sum of the preceding hour.
- Daily shortwave_radiation_sum is an energy sum in MJ/m² (not W/m²).
- Values are numerical weather model output on a grid cell, NOT sensor measurements.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from services.http_client import UpstreamError, get_json

SOURCE = "Open-Meteo"

CURRENT_VARIABLES = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "precipitation",
    "shortwave_radiation",
    "cloud_cover",
)
HOURLY_VARIABLES = CURRENT_VARIABLES
DAILY_VARIABLES = (
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "wind_direction_10m_dominant",
    "shortwave_radiation_sum",
)

# Units we require from Open-Meteo; a mismatch means our field names would lie.
EXPECTED_CURRENT_UNITS = {
    "temperature_2m": "°C",
    "relative_humidity_2m": "%",
    "wind_speed_10m": "m/s",
    "wind_direction_10m": "°",
    "wind_gusts_10m": "m/s",
    "precipitation": "mm",
    "shortwave_radiation": "W/m²",
    "cloud_cover": "%",
}


def build_params(latitude: float, longitude: float, include_forecast: bool, forecast_days: int) -> dict[str, Any]:
    params: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join(CURRENT_VARIABLES),
        "wind_speed_unit": "ms",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
        "timeformat": "iso8601",
        "timezone": "auto",
        "forecast_days": forecast_days if include_forecast else 1,
    }
    if include_forecast:
        params["hourly"] = ",".join(HOURLY_VARIABLES)
        params["daily"] = ",".join(DAILY_VARIABLES)
    return params


def _local_to_utc_iso(local_time: str | None, utc_offset_seconds: int) -> str | None:
    """Open-Meteo returns local wall-clock times (no offset) when timezone=auto."""
    if not local_time:
        return None
    try:
        naive = datetime.fromisoformat(local_time)
    except ValueError:
        return None
    utc = (naive - timedelta(seconds=utc_offset_seconds)).replace(tzinfo=timezone.utc)
    return utc.isoformat().replace("+00:00", "Z")


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _series(block: dict[str, Any], key: str, length: int) -> list[float | None]:
    values = block.get(key)
    if not isinstance(values, list):
        return [None] * length
    return [_number(v) for v in values[:length]] + [None] * max(0, length - len(values))


async def fetch_weather(
    client: httpx.AsyncClient,
    base_url: str,
    latitude: float,
    longitude: float,
    *,
    include_forecast: bool = False,
    forecast_days: int = 7,
) -> dict[str, Any]:
    """Fetch and normalise Open-Meteo data. Missing variables become None (never invented)."""
    payload = await get_json(
        client, SOURCE, base_url, build_params(latitude, longitude, include_forecast, forecast_days)
    )
    if payload.get("error"):
        raise UpstreamError(SOURCE, "Open-Meteo reported an error", details=payload.get("reason"))

    current = payload.get("current")
    if not isinstance(current, dict):
        raise UpstreamError(SOURCE, "Open-Meteo response has no 'current' block")

    current_units = payload.get("current_units") or {}
    for variable, expected in EXPECTED_CURRENT_UNITS.items():
        actual = current_units.get(variable)
        if actual is not None and actual != expected:
            raise UpstreamError(
                SOURCE,
                f"Unexpected unit for {variable}: {actual!r} (expected {expected!r})",
            )

    offset = int(payload.get("utc_offset_seconds") or 0)
    values = {name: _number(current.get(name)) for name in CURRENT_VARIABLES}

    result: dict[str, Any] = {
        "current": values,
        "observation_time_utc": _local_to_utc_iso(current.get("time"), offset),
        "interval_s": current.get("interval") if isinstance(current.get("interval"), int) else None,
        "timezone": payload.get("timezone"),
        "grid": {
            "latitude": _number(payload.get("latitude")),
            "longitude": _number(payload.get("longitude")),
            "elevation_m": _number(payload.get("elevation")),
        },
        "forecast": None,
    }

    if include_forecast:
        hourly = payload.get("hourly") or {}
        daily = payload.get("daily") or {}
        h_times = hourly.get("time") or []
        d_times = daily.get("time") or []
        hn, dn = len(h_times), len(d_times)
        result["forecast"] = {
            "hourly": {
                "time_utc": [_local_to_utc_iso(t, offset) for t in h_times],
                "temperature_c": _series(hourly, "temperature_2m", hn),
                "humidity_pct": _series(hourly, "relative_humidity_2m", hn),
                "wind_speed_ms": _series(hourly, "wind_speed_10m", hn),
                "wind_direction_deg": _series(hourly, "wind_direction_10m", hn),
                "wind_gusts_ms": _series(hourly, "wind_gusts_10m", hn),
                "precipitation_mm": _series(hourly, "precipitation", hn),
                "solar_radiation_wm2": _series(hourly, "shortwave_radiation", hn),
                "cloud_cover_pct": _series(hourly, "cloud_cover", hn),
            },
            "daily": {
                "date_local": list(d_times),
                "temperature_max_c": _series(daily, "temperature_2m_max", dn),
                "temperature_min_c": _series(daily, "temperature_2m_min", dn),
                "precipitation_sum_mm": _series(daily, "precipitation_sum", dn),
                "wind_speed_max_ms": _series(daily, "wind_speed_10m_max", dn),
                "wind_gusts_max_ms": _series(daily, "wind_gusts_10m_max", dn),
                "wind_direction_dominant_deg": _series(daily, "wind_direction_10m_dominant", dn),
                "shortwave_radiation_sum_mj_m2": _series(daily, "shortwave_radiation_sum", dn),
            },
        }
    return result
