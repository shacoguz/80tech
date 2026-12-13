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
# Additive current fields for the location info panel (same single request, no extra API call).
# apparent_temperature: °C "feels like"; weather_code: WMO code; is_day: 1 if the sun is above the horizon
# for this model time step; shortwave_radiation_instant: W/m² at the time step (not interval mean).
EXTRA_CURRENT_VARIABLES = ("apparent_temperature", "weather_code", "is_day", "shortwave_radiation_instant")
# Today's sun summary, always requested (forecast_days=1 without forecast -> only today).
TODAY_DAILY_VARIABLES = ("sunshine_duration", "daylight_duration", "sunrise", "sunset")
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
        "current": ",".join(CURRENT_VARIABLES + EXTRA_CURRENT_VARIABLES),
        "wind_speed_unit": "ms",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
        "timeformat": "iso8601",
        "timezone": "auto",
        "forecast_days": forecast_days if include_forecast else 1,
    }
    if include_forecast:
        params["hourly"] = ",".join(HOURLY_VARIABLES)
        params["daily"] = ",".join(DAILY_VARIABLES + TODAY_DAILY_VARIABLES)
    else:
        params["daily"] = ",".join(TODAY_DAILY_VARIABLES)
    return params


def _today_block(daily: dict[str, Any]) -> dict[str, Any] | None:
    """Today's (index 0, local date) sunshine/daylight durations and sunrise/sunset; None if absent."""
    dates = daily.get("time") if isinstance(daily, dict) else None
    if not isinstance(dates, list) or not dates:
        return None

    def first(name: str) -> Any:
        values = daily.get(name)
        return values[0] if isinstance(values, list) and values else None

    sunshine, daylight = _number(first("sunshine_duration")), _number(first("daylight_duration"))
    sunrise, sunset = first("sunrise"), first("sunset")
    return {
        "date_local": dates[0],
        "sunshine_duration_h": round(sunshine / 3600, 2) if sunshine is not None else None,
        "daylight_duration_h": round(daylight / 3600, 2) if daylight is not None else None,
        "sunrise_local": sunrise if isinstance(sunrise, str) else None,
        "sunset_local": sunset if isinstance(sunset, str) else None,
    }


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
    extra = {name: _number(current.get(name)) for name in EXTRA_CURRENT_VARIABLES}

    result: dict[str, Any] = {
        "current": values,
        "observation_time_utc": _local_to_utc_iso(current.get("time"), offset),
        "interval_s": current.get("interval") if isinstance(current.get("interval"), int) else None,
        "timezone": payload.get("timezone"),
        "utc_offset_seconds": offset,
        "grid": {
            "latitude": _number(payload.get("latitude")),
            "longitude": _number(payload.get("longitude")),
            "elevation_m": _number(payload.get("elevation")),
        },
        "extra": extra,
        "today": _today_block(payload.get("daily") or {}),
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


# ------------------------------------------------------------------ solar radiation

SOLAR_CURRENT = (
    "shortwave_radiation_instant",
    "direct_radiation_instant",
    "diffuse_radiation_instant",
    "direct_normal_irradiance_instant",
    "cloud_cover",
    "is_day",
)
SOLAR_HOURLY = ("shortwave_radiation", "direct_radiation", "diffuse_radiation", "cloud_cover", "sunshine_duration")
SOLAR_DAILY = (
    "shortwave_radiation_sum",
    "sunshine_duration",
    "daylight_duration",
    "sunrise",
    "sunset",
    "cloud_cover_mean",
)
MJ_PER_KWH = 3.6
SOLAR_CACHE_TTL_S = 600


def _mj_to_kwh(value: float | None) -> float | None:
    return round(value / MJ_PER_KWH, 3) if value is not None else None


def _s_to_h(value: float | None) -> float | None:
    return round(value / 3600, 2) if value is not None else None


async def _fetch_solar_raw(client: httpx.AsyncClient, base_url: str, latitude: float, longitude: float,
                           days: int) -> dict[str, Any]:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join(SOLAR_CURRENT),
        "hourly": ",".join(SOLAR_HOURLY),
        "daily": ",".join(SOLAR_DAILY),
        "timezone": "auto",
        "timeformat": "iso8601",
        "forecast_days": days,
    }
    payload = await get_json(client, SOURCE, base_url, params)
    if payload.get("error"):
        raise UpstreamError(SOURCE, "Open-Meteo reported an error", details=payload.get("reason"))
    return payload


async def fetch_solar(client: httpx.AsyncClient, base_url: str, latitude: float, longitude: float,
                      *, days: int = 7) -> dict[str, Any]:
    """Weather-model solar radiation: current (instantaneous), hourly profile of today, daily totals.

    Units: W/m² for irradiance, MJ/m² daily sums converted to kWh/m² (÷ 3.6), seconds converted to hours.
    """
    from services.cache import cache  # local import keeps the weather path unchanged

    key = ("om-solar", round(latitude, 4), round(longitude, 4), days)
    payload, from_cache = await cache.get_or_fetch(
        key, SOLAR_CACHE_TTL_S, lambda: _fetch_solar_raw(client, base_url, latitude, longitude, days)
    )
    offset = int(payload.get("utc_offset_seconds") or 0)

    current = payload.get("current") if isinstance(payload.get("current"), dict) else {}
    hourly = payload.get("hourly") or {}
    daily = payload.get("daily") or {}

    daily_dates = list(daily.get("time") or [])
    nd = len(daily_dates)
    today = daily_dates[0] if daily_dates else None

    h_times = hourly.get("time") or []
    idx_today = [i for i, t in enumerate(h_times) if today and isinstance(t, str) and t.startswith(today)]

    def pick(name: str) -> list[float | None]:
        values = hourly.get(name) if isinstance(hourly.get(name), list) else []
        return [_number(values[i]) if i < len(values) else None for i in idx_today]

    sunshine_s = pick("sunshine_duration")
    daily_series = {
        "date_local": daily_dates,
        "ghi_total_kwh_m2": [_mj_to_kwh(v) for v in _series(daily, "shortwave_radiation_sum", nd)],
        "sunshine_duration_h": [_s_to_h(v) for v in _series(daily, "sunshine_duration", nd)],
        "daylight_duration_h": [_s_to_h(v) for v in _series(daily, "daylight_duration", nd)],
        "cloud_cover_mean_pct": _series(daily, "cloud_cover_mean", nd),
        "sunrise_local": [t if isinstance(t, str) else None for t in (daily.get("sunrise") or [None] * nd)][:nd],
        "sunset_local": [t if isinstance(t, str) else None for t in (daily.get("sunset") or [None] * nd)][:nd],
    }
    is_day = current.get("is_day")
    return {
        "current": {
            "time_utc": _local_to_utc_iso(current.get("time"), offset),
            "averaging_interval_s": current.get("interval") if isinstance(current.get("interval"), int) else None,
            "ghi_wm2": _number(current.get("shortwave_radiation_instant")),
            "direct_horizontal_wm2": _number(current.get("direct_radiation_instant")),
            "diffuse_horizontal_wm2": _number(current.get("diffuse_radiation_instant")),
            "dni_wm2": _number(current.get("direct_normal_irradiance_instant")),
            "cloud_cover_pct": _number(current.get("cloud_cover")),
            "is_day": bool(is_day) if isinstance(is_day, (int, bool)) else None,
        },
        "hourly_today": {
            "time_utc": [_local_to_utc_iso(h_times[i], offset) for i in idx_today],
            "time_local": [h_times[i] for i in idx_today],
            "ghi_wm2": pick("shortwave_radiation"),
            "direct_horizontal_wm2": pick("direct_radiation"),
            "diffuse_horizontal_wm2": pick("diffuse_radiation"),
            "cloud_cover_pct": pick("cloud_cover"),
            "sunshine_duration_min": [round(v / 60, 1) if v is not None else None for v in sunshine_s],
        },
        "daily": daily_series,
        "timezone": payload.get("timezone"),
        "utc_offset_seconds": offset,
        "grid": {
            "latitude": _number(payload.get("latitude")),
            "longitude": _number(payload.get("longitude")),
            "elevation_m": _number(payload.get("elevation")),
        },
        "from_cache": from_cache,
    }
