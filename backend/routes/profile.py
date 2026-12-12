"""GET /api/location-profile - every backend block for one coordinate in a single response.

The existing endpoint functions are called directly as Python coroutines (no HTTP self-calls), all in
parallel. Building data is fetched once: buildings, shadow and land-use use the same radius, so their
Overpass requests share one cache key (in-flight coalescing + memory/disk cache). A failing provider
only marks its own block "unavailable" (value null); dependent blocks (shadow, urban_density) fail
with their source instead of pretending success.
"""

from __future__ import annotations

import asyncio
import time
from datetime import date as date_cls
from typing import Annotated, Any, Awaitable

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.air_quality import get_air_quality
from routes.buildings import get_buildings
from routes.environment import Latitude, Longitude, get_environment
from routes.landuse import get_land_use
from routes.location import get_location
from routes.shadow import get_shadow
from routes.solar import get_solar
from schemas import Location, Meta
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["profile"])

TIMEOUT_FAST_S = 30.0       # Open-Meteo, CAMS, Nominatim, PVGIS
TIMEOUT_OVERPASS_S = 70.0   # Overpass budget is 55 s per layer
DATA_KIND = {
    "address": "reverse geocoding (OSM Nominatim)",
    "terrain": "elevation model (current static data)",
    "environment": "current weather model values (Open-Meteo), not station observations",
    "forecast": "FUTURE forecast (Open-Meteo); not observations",
    "air_quality": "CAMS model: current hour + past model hours + forecast hours (see time fields); "
                   "OpenAQ stations only if OPENAQ_API_KEY is set",
    "solar": "solar contract block (team contract fields)",
    "solar_radiation": "model irradiance (current/hourly/daily forecast) + long-term PVGIS averages; "
                       "sunshine duration is cloud-dependent (not building shade)",
    "buildings": "OSM recorded geometry; heights recorded, derived from levels, or ESTIMATED/ASSUMED "
                 "(height.is_estimated, height.height_source)",
    "shadow": "GEOMETRIC SIMULATION (sun position + building footprints/heights; flat terrain)",
    "green_spaces": "OSM recorded green polygons (not satellite vegetation)",
    "urban_density": "OSM buildings in the radius; average heights mix recorded and estimated values",
}


def _error(exc: BaseException) -> dict[str, Any]:
    if isinstance(exc, UpstreamError):
        return {"code": exc.code, "message": exc.message, "source": exc.source}
    if isinstance(exc, asyncio.TimeoutError):
        return {"code": "timeout", "message": "block exceeded its time limit", "source": None}
    return {"code": "internal_error", "message": type(exc).__name__, "source": None}


async def _run(coro: Awaitable[Any], timeout_s: float) -> tuple[Any, BaseException | None, float]:
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(coro, timeout_s)
        return result.model_dump(), None, time.perf_counter() - started
    except (UpstreamError, asyncio.TimeoutError, httpx.HTTPError) as exc:
        return None, exc, time.perf_counter() - started


@router.get("/location-profile", summary="All environmental blocks for one coordinate (unified profile)")
async def get_location_profile(
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float, Query(ge=100, le=500, description="Buildings, shadow and land-use radius")] = 300.0,
    include_geometry: Annotated[bool, Query(description="Building + green-area GeoJSON (DigitalTwin)")] = False,
    include_forecast: Annotated[bool, Query(description="Weather forecast series + air-quality forecast")] = True,
    date: Annotated[date_cls | None, Query(description="Shadow day (local Europe/Istanbul), default today")] = None,
    analysis_height_m: Annotated[float | None, Query(ge=0, le=500, description="Shadow analysis height")] = None,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    started = time.perf_counter()
    lat, lon = latitude, longitude
    common = {"client": client, "settings": settings}
    jobs = {
        "location": (get_location(lat, lon, **common), TIMEOUT_FAST_S),
        "environment": (get_environment(lat, lon, include_forecast=include_forecast, forecast_days=7, **common),
                        TIMEOUT_FAST_S),
        "air_quality": (get_air_quality(lat, lon, past_hours=24, forecast_hours=48 if include_forecast else 0,
                                        include_stations=True, station_radius_km=25, **common), TIMEOUT_FAST_S),
        "solar": (get_solar(lat, lon, days=7, profile_month=None, peak_power_kwp=None, tilt_deg=None,
                            azimuth_deg=None, system_loss_pct=14.0, mounting="free", technology="crystSi",
                            emission_factor_t_per_mwh=None, **common), TIMEOUT_FAST_S),
        "buildings": (get_buildings(lat, lon, radius_m=radius_m, include_geometry=include_geometry, limit=200,
                                    osm_type=None, osm_id=None, floor_height_m=None, **common), TIMEOUT_OVERPASS_S),
        "shadow": (get_shadow(lat, lon, radius_m=radius_m, date=date, datetime_=None,
                              analysis_height_m=analysis_height_m, **common), TIMEOUT_OVERPASS_S),
        "land_use": (get_land_use(lat, lon, radius_m=radius_m, include_geometry=include_geometry, **common),
                     TIMEOUT_OVERPASS_S),
    }
    results = dict(zip(jobs, await asyncio.gather(*(_run(c, t) for c, t in jobs.values()))))
    data = {name: r[0] for name, r in results.items()}

    def pick(source: str, key: str):
        return (data[source] or {}).get(key) if data[source] else None

    env_details = pick("environment", "details") or {}
    blocks: dict[str, Any] = {
        "address": pick("location", "address"),
        "terrain": pick("location", "terrain"),
        "environment": pick("environment", "environment"),
        "forecast": env_details.get("forecast") if include_forecast else None,
        "air_quality": pick("air_quality", "air_quality"),
        "solar": pick("solar", "solar") or pick("environment", "solar"),
        "solar_radiation": pick("solar", "solar_radiation"),
        "buildings": None if data["buildings"] is None else {
            k: data["buildings"][k] for k in ("selected_building", "nearby_buildings", "summary")},
        "shadow": None if data["shadow"] is None else {
            "analysis_point": data["shadow"]["analysis_point"], **data["shadow"]["shadow"],
            "data_quality": data["shadow"]["details"]["data_quality"]},
        "green_spaces": pick("land_use", "green_spaces"),
        "urban_density": pick("land_use", "urban_density"),
    }
    source_of = {"address": "location", "terrain": "location", "environment": "environment",
                 "forecast": "environment", "air_quality": "air_quality",
                 "solar": "solar" if data["solar"] else "environment", "solar_radiation": "solar",
                 "buildings": "buildings", "shadow": "shadow", "green_spaces": "land_use",
                 "urban_density": "land_use"}

    def status(name: str) -> str:
        value = blocks[name]
        if value is None:
            return "unavailable"
        if isinstance(value, dict) and value.get("status") in ("partial", "unavailable"):
            return value["status"]
        if name == "shadow" and value["data_quality"]["result_status"] == "partial_building_data":
            return "partial"
        if name == "buildings" and (data["buildings"]["details"].get("source") or {}).get("status") == "partial":
            return "partial"
        return "ok"

    block_info = {}
    for name in blocks:
        src = source_of[name]
        _, exc, elapsed = results[src]
        info = {"status": status(name), "data_kind": DATA_KIND[name], "endpoint": f"/api/{src.replace('_', '-')}",
                "elapsed_s": round(elapsed, 3), "error": _error(exc) if exc else None}
        if name == "forecast" and not include_forecast:
            info.update(status="unavailable", error={"code": "not_requested", "message": "include_forecast=false",
                                                     "source": None})
        if data[src]:
            info["source"] = data[src]["meta"]["source"]
            info["is_mock"] = data[src]["meta"]["is_mock"]
            info["is_simulated"] = data[src]["meta"]["is_simulated"]
        block_info[name] = info
    for name in ("green_spaces", "urban_density"):  # block-level failure inside a 200 land-use response
        if blocks[name] is not None and blocks[name].get("status") == "unavailable":
            block_info[name]["error"] = blocks[name].get("error")

    statuses = [i["status"] for n, i in block_info.items() if not (n == "forecast" and not include_forecast)]
    overall = "ok" if all(s == "ok" for s in statuses) else (
        "unavailable" if all(s == "unavailable" for s in statuses) else "partial")
    metas = [d["meta"] for d in data.values() if d]

    return {
        "meta": Meta(
            source="EcoTwin unified profile: " + "; ".join(sorted({m["source"] for m in metas})),
            is_mock=any(m["is_mock"] for m in metas),
            is_simulated=any(m["is_simulated"] for m in metas),
        ).model_dump(),
        "location": Location(id=None, name=(pick("location", "location") or {}).get("name"),
                             latitude=lat, longitude=lon).model_dump(),
        **blocks,
        "details": {
            "status": overall,
            "is_partial": overall != "ok",
            "blocks": block_info,
            "request": {"radius_m": radius_m, "include_geometry": include_geometry,
                        "include_forecast": include_forecast, "date": date.isoformat() if date else None,
                        "analysis_height_m": analysis_height_m},
            "elapsed_s": round(time.perf_counter() - started, 3),
            "notes": [
                "meta.is_simulated is true when any block is a simulation (shadow); see details.blocks.*.",
                "Unavailable blocks are null (never zero). Check details.blocks.<name>.status before use.",
                "solar_radiation sunshine duration is cloud-dependent; shadow.daily.sun_access_h is geometric "
                "building shading only. Do not mix them.",
                "forecast and air_quality forecast hours are FUTURE model values, not observations.",
                "Building heights may be estimated or scenario assumptions (height.is_estimated, "
                "height.height_source; shadow blockers: height_reliability).",
                "Buildings, shadow and land-use share one Overpass fetch (same radius); building list limit "
                "(200) affects only nearby_buildings, not summary/shadow/density.",
            ],
            "source_details": {name: d["details"] for name, d in data.items() if d},
        },
    }
