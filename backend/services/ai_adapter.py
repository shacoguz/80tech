"""Bridge: /api/location-profile (Python call, cached) -> flat record for the ai/ modules.

Explicit JSON paths only (no fuzzy nested search). A block is used only if its status in
details.blocks is "ok" or "partial"; otherwise its fields stay None (missing is never zero).
CO is converted once from µg/m³ (backend) to mg/m³ (AI benchmarks). Forecasts are kept in
separately named fields and are never passed to the predictor as history.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from config import Settings
from services.cache import cache

AI_DIR = Path(__file__).resolve().parents[2] / "ai"
BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"


LLM_ENV_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "OPENAI_API_KEY", "OPENAI_MODEL")


def _load_env_file() -> None:
    """backend/.env. LLM settings (LLM_ENV_KEYS) in .env are authoritative: a stale shell variable (e.g. an old
    $env:GEMINI_API_KEY in the terminal that starts uvicorn) must not silently replace the key in .env.
    Other variables: real environment variables win. Values are never logged."""
    try:
        from dotenv import dotenv_values, load_dotenv  # noqa: PLC0415
    except ImportError:
        return
    load_dotenv(BACKEND_ENV, override=False)
    for key, value in dotenv_values(BACKEND_ENV).items():
        if key in LLM_ENV_KEYS and value:
            if os.environ.get(key) not in (None, value):
                logging.getLogger("cityco.backend").warning(
                    "%s ortam değişkeni backend/.env değerinden farklı; backend/.env değeri kullanılıyor.", key)
            os.environ[key] = value


_load_env_file()
PROFILE_CACHE_TTL_S = 600  # weather/air data change hourly; chat turns reuse the same profile
PROFILE_RADIUS_M = 300.0


def load_ai_modules():
    """Import the ai/ modules regardless of the working directory (they use flat imports)."""
    path = str(AI_DIR)
    if path not in sys.path:
        sys.path.insert(0, path)
    import analyzer  # noqa: PLC0415
    import assistant  # noqa: PLC0415
    import predictor  # noqa: PLC0415
    import recommendations  # noqa: PLC0415

    return analyzer, predictor, recommendations, assistant


async def _load_profile(latitude: float, longitude: float, client: httpx.AsyncClient,
                        settings: Settings) -> dict[str, Any]:
    from routes.profile import get_location_profile  # noqa: PLC0415 - avoid import cycle at module load

    return await get_location_profile(latitude, longitude, radius_m=PROFILE_RADIUS_M, include_geometry=False,
                                      include_forecast=True, date=None, analysis_height_m=None,
                                      client=client, settings=settings)


async def get_profile(latitude: float, longitude: float, client: httpx.AsyncClient,
                      settings: Settings) -> tuple[dict[str, Any], bool]:
    """Location profile for exactly this coordinate, cached for PROFILE_CACHE_TTL_S."""
    key = ("ai-profile", round(latitude, 5), round(longitude, 5))
    cached = cache.get(key)
    if cached is not None:
        return cached, True
    profile = await _load_profile(latitude, longitude, client, settings)
    if profile["details"]["status"] != "unavailable":
        cache.set(key, profile, PROFILE_CACHE_TTL_S)
    return profile, False


# ----------------------------------------------------------------------------- mapping


def _block(profile: dict[str, Any], name: str) -> dict[str, Any] | None:
    status = ((profile.get("details") or {}).get("blocks") or {}).get(name, {}).get("status")
    value = profile.get(name)
    if status in ("ok", "partial") and isinstance(value, dict):
        return value
    return None


def _get(data: dict[str, Any] | None, *path: str) -> Any:
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _first(*values: Any) -> float | None:
    for value in values:
        if _num(value) is not None:
            return float(value)
    return None


def _series_values(values: Any) -> list[float] | None:
    if not isinstance(values, list) or not values or any(_num(v) is None for v in values):
        return None
    return [float(v) for v in values]


def to_ai_record(profile: dict[str, Any]) -> dict[str, Any]:
    """Flat record with the AI's canonical field names (see ai/normalizer.py FIELD_ALIASES)."""
    loc = profile.get("location") or {}
    address = _block(profile, "address")
    terrain = _block(profile, "terrain")
    env = _block(profile, "environment")
    air = _block(profile, "air_quality")
    radiation = _block(profile, "solar_radiation")
    forecast = _block(profile, "forecast")
    buildings = _block(profile, "buildings")
    shadow = _block(profile, "shadow")
    green = _block(profile, "green_spaces")
    density = _block(profile, "urban_density")
    lat, lon = _num(loc.get("latitude")), _num(loc.get("longitude"))

    co_ugm3 = _first(_get(air, "co"))
    selected = _get(buildings, "selected_building")  # only the building AT the point, never a neighbour
    height = _get(selected, "height") or {}
    daily_fc = _get(forecast, "daily") or {}
    rain = _series_values(daily_fc.get("precipitation_sum_mm"))
    tmin = _series_values(daily_fc.get("temperature_min_c"))
    tmax = _series_values(daily_fc.get("temperature_max_c"))
    gusts = _series_values(daily_fc.get("wind_gusts_max_ms"))
    wind_max = _series_values(daily_fc.get("wind_speed_max_ms"))
    name_parts = [_get(address, k) for k in ("neighbourhood", "district", "province")]

    return {
        # location
        "location_id": None if lat is None else f"{lat:.5f},{lon:.5f}",
        "location_name": ", ".join(p for p in name_parts if p) or None,
        "latitude": lat,
        "longitude": lon,
        "province": _get(address, "province"),
        "district": _get(address, "district"),
        "neighborhood": _get(address, "neighbourhood"),
        "altitude_m": _num(_get(terrain, "elevation_m")),
        # current model weather (Open-Meteo)
        "temperature_c": _num(_get(env, "temperature_c")),
        "humidity_pct": _num(_get(env, "humidity_pct")),
        "wind_speed_ms": _num(_get(env, "wind_speed_ms")),
        "wind_direction_deg": _num(_get(env, "wind_direction_deg")),
        "solar_radiation_wm2": _num(_get(env, "solar_radiation_wm2")),  # 0.0 at night is a real zero
        "precipitation_mm": None,  # no current precipitation in the contract block; forecast fields below
        # air quality (CAMS model; air_quality block first, contract environment block as fallback)
        "aqi": _first(_get(air, "aqi"), _get(env, "aqi")),
        "pm25": _first(_get(air, "pm25"), _get(env, "pm25")),
        "pm10": _first(_get(air, "pm10"), _get(env, "pm10")),
        "no2": _first(_get(air, "no2"), _get(env, "no2")),
        "so2": _num(_get(air, "so2")),
        "o3": _num(_get(air, "o3")),
        "co": None if co_ugm3 is None else round(co_ugm3 / 1000.0, 4),  # µg/m³ -> mg/m³ (once)
        "dust_density": _num(_get(air, "dust")),
        # solar radiation (model + long-term PVGIS)
        "sunshine_duration_hours": _num(_get(radiation, "today", "sunshine_duration_h")),  # cloud-dependent
        "daylight_hours": _num(_get(radiation, "today", "daylight_duration_h")),
        "daily_ghi_kwh_m2": _num(_get(radiation, "today", "ghi_total_kwh_m2")),
        "annual_solar_irradiance": _num(_get(radiation, "long_term", "annual_ghi_kwh_m2")),
        "sun_azimuth_deg": _num(_get(radiation, "sun", "azimuth_deg")),
        "sun_elevation_deg": _num(_get(radiation, "sun", "elevation_deg")),
        "suitable_rooftop_m2": None,  # unknown: never assumed
        # forecasts (FUTURE, Open-Meteo) - separate names, never history
        "precipitation_today_forecast_mm": rain[0] if rain else None,
        "precipitation_forecast_7d_mm": round(sum(rain), 1) if rain else None,
        "temperature_min_forecast_c": min(tmin) if tmin else None,
        "temperature_max_forecast_c": max(tmax) if tmax else None,
        "wind_gust_max_forecast_ms": max(gusts) if gusts else None,
        "wind_speed_max_forecast_ms": max(wind_max) if wind_max else None,
        # selected building (only if the point lies in a building)
        "building_height_m": _first(height.get("height_m"), height.get("estimated_height_m")) if selected else None,
        "floor_count": _first(_get(selected, "levels"), height.get("estimated_levels")) if selected else None,
        "building_height_is_estimated": height.get("is_estimated") if selected else None,
        "building_height_source": height.get("height_source") if selected else None,
        "building_footprint_m2": _num(_get(selected, "footprint_area_m2")),
        "building_type": _get(selected, "building_type"),
        # urban density (OSM buildings in the radius) - density and built-up ratio kept separate
        "building_count": _num(_get(density, "building_count")),
        "building_density": _num(_get(density, "buildings_per_ha")),
        "built_up_ratio_pct": _num(_get(density, "built_up_ratio_percent")),
        "analysis_radius_m": _num(_get(profile, "details", "request", "radius_m")) if density or green else None,
        "average_building_height_m": _num(_get(density, "average_height_m")),
        "urban_classification": _get(density, "classification"),
        # green spaces (OSM recorded)
        "green_area_ratio_pct": _num(_get(green, "green_ratio_percent")),
        "green_area_m2": _num(_get(green, "green_area_m2")),
        "nearest_park_m": _num(_get(green, "nearest_park_distance_m")),
        # geometric building shade (simulation)
        "sun_access_hours": _num(_get(shadow, "daily", "sun_access_h")),
        "building_shade_hours": _num(_get(shadow, "daily", "building_shade_h")),
        "shade_ratio": _num(_get(shadow, "daily", "shade_ratio")),
        "sampled_daylight_hours": _num(_get(shadow, "daily", "sampled_daylight_h")),
    }


def air_quality_series(profile: dict[str, Any], pollutant: str = "pm25") -> dict[str, Any]:
    """Past CAMS model hours (history) and future model hours (forecast), kept apart."""
    aq = _get(profile, "details", "source_details", "air_quality") or {}

    def rows(part: str) -> list[dict[str, Any]]:
        block = aq.get(part) or {}
        times, values = block.get("time_utc") or [], block.get(pollutant) or []
        return [{"timestamp": t, "value": float(v)} for t, v in zip(times, values) if _num(v) is not None]

    return {"pollutant": pollutant, "history": rows("history"), "forecast": rows("forecast"),
            "history_kind": "CAMS model values for past hours (model, not station measurements)",
            "forecast_kind": "CAMS model forecast (future, not observations)"}


def data_reliability(profile: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    blocks = _get(profile, "details", "blocks") or {}
    shadow_quality = _get(profile, "shadow", "data_quality") or {}
    return {
        "profile_status": _get(profile, "details", "status"),
        "block_status": {k: v.get("status") for k, v in blocks.items()},
        "missing_fields": sorted(k for k, v in record.items() if v is None),
        "air_quality": "CAMS model (Open-Meteo), not station measurements",
        "building_heights": {
            "selected_building": record.get("building_height_source"),
            "distribution": _get(profile, "urban_density", "height_distribution"),
            "note": "heights may be recorded, derived from levels, estimated from neighbours or assumed",
        },
        "shadow": {"kind": "geometric simulation", "result_status": shadow_quality.get("result_status")},
        "green_spaces": "OSM-recorded polygons (not satellite vegetation)",
        "forecasts": "future model values, never used as history",
        "sunshine": "sunshine_duration_hours is cloud-dependent; sun_access_hours is building geometry only",
        "missing_is_not_zero": True,
    }
