"""GET /api/air-quality - model air quality (CAMS via Open-Meteo) + OpenAQ stations."""

from __future__ import annotations

import asyncio
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import (
    AirQualityDetails,
    AirQualityResponse,
    AirQualityValues,
    ErrorResponse,
    Location,
    Meta,
    ModelAirQualityInfo,
    ModelGrid,
    StationsInfo,
)
from services import air_quality_service as aq
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["air-quality"])

UNITS = {
    "aqi": "European AQI (dimensionless index)",
    "pm25": aq.UGM3,
    "pm10": aq.UGM3,
    "no2": aq.UGM3,
    "co": f"{aq.UGM3} (carbon monoxide, not CO2)",
    "so2": aq.UGM3,
    "o3": aq.UGM3,
    "dust": aq.UGM3,
    "stations.measurements.value": "see each measurement's 'units' (as reported by OpenAQ)",
}


@router.get(
    "/air-quality",
    response_model=AirQualityResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
               503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="Air quality for a coordinate: CAMS model values + nearest OpenAQ stations",
)
async def get_air_quality(
    latitude: Latitude,
    longitude: Longitude,
    past_hours: Annotated[int, Query(ge=0, le=72, description="Model history hours (e.g. 24)")] = 0,
    forecast_hours: Annotated[int, Query(ge=0, le=96, description="Model forecast hours (CAMS Europe: up to 4 days)")] = 0,
    include_stations: Annotated[bool, Query(description="Query OpenAQ stations (needs OPENAQ_API_KEY)")] = True,
    station_radius_km: Annotated[float, Query(gt=0, le=25, description="OpenAQ search radius (API max 25 km)")] = 25,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> AirQualityResponse:
    async def model_task():
        if not settings.open_meteo_aq_enabled:
            return None
        return await aq.fetch_model_air_quality(
            client, settings.open_meteo_aq_base_url, latitude, longitude,
            past_hours=past_hours, forecast_hours=forecast_hours,
        )

    async def station_task():
        if not include_stations:
            return aq.stations_block("disabled", station_radius_km, settings, "include_stations=false")
        return await aq.fetch_openaq_stations(client, settings, latitude, longitude, station_radius_km)

    model_result, stations = await asyncio.gather(model_task(), station_task(), return_exceptions=True)
    if isinstance(stations, BaseException):  # fetch_openaq_stations never raises by design
        raise stations

    model_error: UpstreamError | None = None
    if isinstance(model_result, UpstreamError):
        model_error, model_result = model_result, None
    elif isinstance(model_result, BaseException):
        raise model_result

    stations_ok = stations["status"] in ("ok", "no_recent_data")
    if model_error is not None and not stations_ok:
        raise model_error  # nothing usable at all -> proper error response

    values = model_result["values"] if model_result else {}
    model_status = "disabled" if not settings.open_meteo_aq_enabled else ("ok" if model_result else "unavailable")

    field_status, field_sources = {}, {}
    for field in aq.MODEL_VARIABLES.values():
        if model_status == "disabled":
            field_status[f"air_quality.{field}"] = "disabled"
        else:
            field_status[f"air_quality.{field}"] = "ok" if values.get(field) is not None else "unavailable"
        field_sources[f"air_quality.{field}"] = f"{aq.MODEL_SOURCE} - model"
    field_sources["details.stations"] = f"{aq.STATION_SOURCE} - station measurement"

    sources = []
    if model_result:
        sources.append(aq.MODEL_SOURCE)
    if stations_ok:
        sources.append(aq.STATION_SOURCE)

    notes = [
        "air_quality.* values come from one source only: the CAMS European model (0.1° ≈ 11 km grid, "
        "hourly) via Open-Meteo. They describe a grid cell, not a measurement at the selected building.",
        "Station measurements (OpenAQ) are listed separately in details.stations; they belong to the "
        "station's own location (see distance_km) and time (see datetime_utc). They are never merged "
        "into air_quality.* and no AQI is derived from them.",
        "co is carbon monoxide concentration, not CO2 emissions.",
        "Open-Meteo Air Quality as a production source is pending team approval "
        "(sozlesmeson.md names OpenAQ).",
    ]
    if model_error is not None:
        notes.append(f"Model air quality unavailable: {model_error.message}")

    return AirQualityResponse(
        meta=Meta(source=" + ".join(sources) or "none", is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        air_quality=AirQualityValues(
            **values, aqi_category=model_result["aqi_category"] if model_result else None
        ),
        details=AirQualityDetails(
            aqi_standard=aq.AQI_STANDARD,
            model=ModelAirQualityInfo(
                status=model_status,
                source=aq.MODEL_SOURCE,
                model=aq.MODEL_NAME,
                domain=aq.MODEL_DOMAIN,
                resolution=aq.MODEL_RESOLUTION,
                observation_time_utc=model_result["observation_time_utc"] if model_result else None,
                averaging_interval_s=model_result["interval_s"] if model_result else None,
                timezone=model_result["timezone"] if model_result else None,
                model_grid=ModelGrid(**model_result["grid"]) if model_result else None,
                error=(f"{model_error.message}" + (f" ({model_error.details})" if model_error.details else ""))
                if model_error else None,
            ),
            stations=StationsInfo(**stations),
            history=model_result["history"] if model_result else None,
            forecast=model_result["forecast"] if model_result else None,
            field_status=field_status,
            field_sources=field_sources,
            units=UNITS,
            notes=notes,
        ),
    )
