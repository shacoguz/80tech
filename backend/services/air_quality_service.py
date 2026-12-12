"""Air quality data: Open-Meteo Air Quality (CAMS model) + OpenAQ v3 (stations).

Open-Meteo Air Quality - https://open-meteo.com/en/docs/air-quality-api
- Model data (CAMS European air quality ensemble, `domains=cams_europe`, 0.1° ≈ 11 km
  grid, hourly). Not a measurement at the selected point. The CAMS Europe domain
  covers all of Turkey (verified live for Karabük, Ankara and Hakkari).
- All concentrations in µg/m³ (CO too - it is carbon MONOXIDE, not CO2).
- `european_aqi`: European AQI (EEA 2024 bands) computed by Open-Meteo from hourly
  concentrations of PM2.5, PM10, NO2, O3, SO2; the maximum of the sub-indices.
- `current.interval` is 3600 s: current values are hourly model values.

OpenAQ v3 - https://docs.openaq.org/
- Every request needs an API key in the `X-API-Key` header (HTTP 401 otherwise,
  verified live). Free tier: 60 requests/min, 2,000/hour.
- Radius search: `coordinates=lat,lon&radius=<=25000 m`.
- Units are per sensor (µg/m³, ppm, ppb...) and are NOT normalised by OpenAQ.
  We return them as reported and never convert ppm<->µg/m³ (needs T/p assumptions).
- OpenAQ provides no AQI value; we never compute one from station data.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from config import Settings
from services.cache import cache
from services.http_client import UpstreamError, get_json

MODEL_SOURCE = "Open-Meteo Air Quality (CAMS)"
MODEL_NAME = "CAMS European air quality ensemble forecast"
MODEL_DOMAIN = "cams_europe"
MODEL_RESOLUTION = "0.1° (~11 km)"
STATION_SOURCE = "OpenAQ v3"

AQI_STANDARD = (
    "European Air Quality Index (EEA, 2024 bands) from hourly model concentrations of "
    "PM2.5, PM10, NO2, O3, SO2, as computed by Open-Meteo; 0-20 good, 20-40 fair, "
    "40-60 moderate, 60-80 poor, 80-100 very poor, >100 extremely poor"
)

UGM3 = "µg/m³"

# Open-Meteo variable -> our field name
MODEL_VARIABLES = {
    "european_aqi": "aqi",
    "pm2_5": "pm25",
    "pm10": "pm10",
    "nitrogen_dioxide": "no2",
    "carbon_monoxide": "co",
    "sulphur_dioxide": "so2",
    "ozone": "o3",
    "dust": "dust",
}

OPENAQ_PARAMETERS = ("pm25", "pm10", "no2", "o3", "so2", "co")

MODEL_CACHE_TTL_S = 600  # CAMS data is hourly
OPENAQ_LOCATIONS_TTL_S = 6 * 3600  # station list changes rarely
OPENAQ_LATEST_TTL_S = 600


def eaqi_category(value: float | None) -> str | None:
    """Map a European AQI value to its EEA band (upper bound inclusive)."""
    if value is None:
        return None
    for upper, label in ((20, "good"), (40, "fair"), (60, "moderate"), (80, "poor"), (100, "very_poor")):
        if value <= upper:
            return label
    return "extremely_poor"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _normalise_unit(unit: Any) -> str | None:
    if not isinstance(unit, str):
        return None
    # Open-Meteo uses Greek mu (U+03BC); OpenAQ uses the micro sign (U+00B5).
    return unit.replace("μ", "µ").replace("ug/m3", UGM3).strip()


def _local_to_utc_iso(local_time: Any, utc_offset_seconds: int) -> str | None:
    if not isinstance(local_time, str):
        return None
    try:
        naive = datetime.fromisoformat(local_time)
    except ValueError:
        return None
    utc = (naive - timedelta(seconds=utc_offset_seconds)).replace(tzinfo=timezone.utc)
    return utc.isoformat().replace("+00:00", "Z")


def _parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# --------------------------------------------------------------------------- model


def _empty_series() -> dict[str, list]:
    return {"time_utc": [], **{name: [] for name in MODEL_VARIABLES.values()}}


async def _fetch_model_raw(
    client: httpx.AsyncClient, base_url: str, latitude: float, longitude: float,
    past_hours: int, forecast_hours: int,
) -> dict[str, Any]:
    variables = ",".join(MODEL_VARIABLES)
    params: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
        "current": variables,
        "domains": MODEL_DOMAIN,
        "timezone": "auto",
        "timeformat": "iso8601",
    }
    if past_hours or forecast_hours:
        params["hourly"] = variables
        params["past_hours"] = past_hours
        # forecast_hours counts from (and includes) the current hour
        params["forecast_hours"] = forecast_hours + 1
    payload = await get_json(client, MODEL_SOURCE, base_url, params)
    if payload.get("error"):
        raise UpstreamError(MODEL_SOURCE, "Open-Meteo Air Quality reported an error", details=payload.get("reason"))
    return payload


async def fetch_model_air_quality(
    client: httpx.AsyncClient,
    base_url: str,
    latitude: float,
    longitude: float,
    *,
    past_hours: int = 0,
    forecast_hours: int = 0,
) -> dict[str, Any]:
    """Normalised CAMS model air quality. Missing values stay None. Raises UpstreamError."""
    key = ("om-aq", round(latitude, 4), round(longitude, 4), past_hours, forecast_hours)
    payload, from_cache = await cache.get_or_fetch(
        key, MODEL_CACHE_TTL_S,
        lambda: _fetch_model_raw(client, base_url, latitude, longitude, past_hours, forecast_hours),
    )

    current = payload.get("current")
    if not isinstance(current, dict):
        raise UpstreamError(MODEL_SOURCE, "Open-Meteo Air Quality response has no 'current' block")

    units = payload.get("current_units") or {}
    for variable, field in MODEL_VARIABLES.items():
        if field == "aqi":
            continue
        unit = _normalise_unit(units.get(variable))
        if unit is not None and unit != UGM3:
            raise UpstreamError(MODEL_SOURCE, f"Unexpected unit for {variable}: {unit!r} (expected {UGM3!r})")

    offset = int(payload.get("utc_offset_seconds") or 0)
    values = {field: _number(current.get(variable)) for variable, field in MODEL_VARIABLES.items()}

    history = forecast = None
    if past_hours or forecast_hours:
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        current_time = current.get("time")
        history, forecast = _empty_series(), _empty_series()
        for index, local_time in enumerate(times):
            target = history if (current_time is None or local_time <= current_time) else forecast
            target["time_utc"].append(_local_to_utc_iso(local_time, offset))
            for variable, field in MODEL_VARIABLES.items():
                series = hourly.get(variable)
                value = series[index] if isinstance(series, list) and index < len(series) else None
                target[field].append(_number(value))
        if not past_hours:
            history = None
        if not forecast_hours:
            forecast = None

    return {
        "values": values,
        "aqi_category": eaqi_category(values["aqi"]),
        "observation_time_utc": _local_to_utc_iso(current.get("time"), offset),
        "interval_s": current.get("interval") if isinstance(current.get("interval"), int) else None,
        "timezone": payload.get("timezone"),
        "grid": {
            "latitude": _number(payload.get("latitude")),
            "longitude": _number(payload.get("longitude")),
            "elevation_m": _number(payload.get("elevation")),
        },
        "history": history,
        "forecast": forecast,
        "from_cache": from_cache,
    }


# ------------------------------------------------------------------------ stations


async def _openaq_get(
    client: httpx.AsyncClient, settings: Settings, path: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    return await get_json(
        client, STATION_SOURCE, f"{settings.openaq_base_url.rstrip('/')}{path}", params or {},
        headers={"X-API-Key": settings.openaq_api_key or ""},
    )


def stations_block(status: str, radius_km: float, settings: Settings, message: str | None = None,
                    items: list | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "source": STATION_SOURCE,
        "data_type": "station_measurement",
        "search_radius_km": radius_km,
        "stale_after_hours": settings.openaq_stale_after_hours,
        "message": message,
        "items": items or [],
    }


async def fetch_openaq_stations(
    client: httpx.AsyncClient,
    settings: Settings,
    latitude: float,
    longitude: float,
    radius_km: float,
) -> dict[str, Any]:
    """Nearest OpenAQ stations with their latest values. Never raises: errors become a status."""
    if not settings.openaq_api_key:
        return stations_block(
            "no_api_key", radius_km, settings,
            "OPENAQ_API_KEY is not set; OpenAQ v3 requires an API key (X-API-Key header).",
        )

    try:
        key = ("openaq-locations", round(latitude, 4), round(longitude, 4), radius_km)
        payload, _ = await cache.get_or_fetch(
            key, OPENAQ_LOCATIONS_TTL_S,
            lambda: _openaq_get(client, settings, "/locations", {
                "coordinates": f"{latitude},{longitude}",
                "radius": int(radius_km * 1000),
                "limit": 50,
            }),
        )
        candidates = []
        for loc in payload.get("results") or []:
            coords = loc.get("coordinates") or {}
            lat, lon = _number(coords.get("latitude")), _number(coords.get("longitude"))
            if lat is None or lon is None or loc.get("isMobile"):
                continue
            sensors = {
                s.get("id"): s.get("parameter") or {}
                for s in loc.get("sensors") or []
                if (s.get("parameter") or {}).get("name") in OPENAQ_PARAMETERS
            }
            if not sensors:
                continue
            candidates.append((haversine_km(latitude, longitude, lat, lon), loc, lat, lon, sensors))

        if not candidates:
            return stations_block(
                "no_stations_in_radius", radius_km, settings,
                f"No fixed OpenAQ station measuring {', '.join(OPENAQ_PARAMETERS)} within {radius_km:g} km.",
            )

        candidates.sort(key=lambda c: c[0])
        now = datetime.now(timezone.utc)
        items = []
        for distance_km, loc, lat, lon, sensors in candidates[: settings.openaq_max_stations]:
            loc_id = loc.get("id")
            latest, _ = await cache.get_or_fetch(
                ("openaq-latest", loc_id), OPENAQ_LATEST_TTL_S,
                lambda loc_id=loc_id: _openaq_get(client, settings, f"/locations/{loc_id}/latest"),
            )
            measurements = []
            for row in latest.get("results") or []:
                parameter = sensors.get(row.get("sensorsId"))
                if not parameter:
                    continue
                measured_at = _parse_utc((row.get("datetime") or {}).get("utc"))
                age_h = round((now - measured_at).total_seconds() / 3600, 2) if measured_at else None
                measurements.append({
                    "parameter": parameter.get("name"),
                    "value": _number(row.get("value")),
                    "units": _normalise_unit(parameter.get("units")),
                    "datetime_utc": measured_at.isoformat().replace("+00:00", "Z") if measured_at else None,
                    "age_hours": age_h,
                    "is_stale": age_h is None or age_h > settings.openaq_stale_after_hours,
                    "sensor_id": row.get("sensorsId"),
                })
            items.append({
                "location_id": loc_id,
                "name": loc.get("name"),
                "provider": (loc.get("provider") or {}).get("name"),
                "latitude": lat,
                "longitude": lon,
                "distance_km": round(distance_km, 2),
                "is_monitor": loc.get("isMonitor"),
                "datetime_last_utc": ((loc.get("datetimeLast") or {}).get("utc")),
                "measurements": measurements,
            })

        has_fresh = any(not m["is_stale"] for item in items for m in item["measurements"])
        if has_fresh:
            return stations_block("ok", radius_km, settings, items=items)
        return stations_block(
            "no_recent_data", radius_km, settings,
            f"Stations found, but no measurement newer than {settings.openaq_stale_after_hours:g} h.",
            items,
        )
    except UpstreamError as exc:
        status = {
            "upstream_rate_limited": "rate_limited",
            "upstream_unauthorized": "unauthorized",
            "upstream_timeout": "timeout",
        }.get(exc.code, "error")
        detail = f" ({exc.details})" if exc.details else ""
        return stations_block(status, radius_km, settings, f"{exc.message}{detail}")
