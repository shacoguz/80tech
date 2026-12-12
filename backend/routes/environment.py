"""GET /api/environment - live meteorology from Open-Meteo in the shared schema."""

from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query

from config import settings
from schemas import (
    Environment,
    EnvironmentDetails,
    EnvironmentResponse,
    ErrorResponse,
    Location,
    Meta,
    ModelGrid,
    Solar,
    WeatherExtras,
)
from services import open_meteo
from services.http_client import get_http_client

router = APIRouter(prefix="/api", tags=["environment"])

# Contract fields that no data source provides yet. They stay null (never invented).
NOT_IMPLEMENTED_FIELDS = (
    "environment.aqi",
    "environment.pm25",
    "environment.pm10",
    "environment.no2",
    "solar.suitable_rooftop_m2",
    "solar.estimated_capacity_kwp",
    "solar.annual_generation_mwh",
    "solar.annual_co2_offset_tons",
)

# contract field -> Open-Meteo variable
CONTRACT_TO_OPEN_METEO = {
    "environment.temperature_c": "temperature_2m",
    "environment.humidity_pct": "relative_humidity_2m",
    "environment.wind_speed_ms": "wind_speed_10m",
    "environment.wind_direction_deg": "wind_direction_10m",
    "environment.solar_radiation_wm2": "shortwave_radiation",
    "details.weather.wind_gusts_ms": "wind_gusts_10m",
    "details.weather.precipitation_mm": "precipitation",
    "details.weather.cloud_cover_pct": "cloud_cover",
}

UNITS = {
    "temperature_c": "°C",
    "humidity_pct": "%",
    "wind_speed_ms": "m/s",
    "wind_direction_deg": "° (direction the wind comes from)",
    "solar_radiation_wm2": "W/m²",
    "wind_gusts_ms": "m/s",
    "precipitation_mm": "mm",
    "cloud_cover_pct": "%",
    "shortwave_radiation_sum_mj_m2": "MJ/m²",
}

Latitude = Annotated[float, Query(ge=-90, le=90, description="WGS84 latitude", examples=[41.2049])]
Longitude = Annotated[float, Query(ge=-180, le=180, description="WGS84 longitude", examples=[32.6277])]


@router.get(
    "/environment",
    response_model=EnvironmentResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="Live weather (Open-Meteo model data) for a coordinate",
)
async def get_environment(
    latitude: Latitude,
    longitude: Longitude,
    include_forecast: Annotated[
        bool, Query(description="Add hourly and daily forecast series under details.forecast")
    ] = False,
    forecast_days: Annotated[int, Query(ge=1, le=16, description="Used only with include_forecast")] = 7,
    client: httpx.AsyncClient = Depends(get_http_client),
) -> EnvironmentResponse:
    data = await open_meteo.fetch_weather(
        client,
        settings.open_meteo_base_url,
        latitude,
        longitude,
        include_forecast=include_forecast,
        forecast_days=forecast_days,
    )
    current = data["current"]

    field_status: dict[str, str] = {name: "not_implemented" for name in NOT_IMPLEMENTED_FIELDS}
    for contract_field, variable in CONTRACT_TO_OPEN_METEO.items():
        field_status[contract_field] = "ok" if current.get(variable) is not None else "unavailable"

    interval = data["interval_s"]
    window = f"{interval // 60} minutes" if interval else "interval"
    notes = [
        "Values are numerical weather model output for a grid cell (see details.model_grid), "
        "not on-site sensor measurements.",
        f"solar_radiation_wm2 is global horizontal shortwave irradiance averaged over the preceding {window}; "
        "it is not electrical energy production.",
        f"precipitation_mm is the sum and wind_gusts_ms the maximum over the preceding {window}.",
        "Air-quality and solar (PVGIS/rooftop) fields are not implemented yet and are null.",
    ]
    if include_forecast:
        notes.append(
            "Hourly radiation is the mean and hourly precipitation the sum of the preceding hour; "
            "daily shortwave_radiation_sum is energy in MJ/m²."
        )

    return EnvironmentResponse(
        meta=Meta(source=open_meteo.SOURCE, is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        environment=Environment(
            temperature_c=current["temperature_2m"],
            humidity_pct=current["relative_humidity_2m"],
            wind_speed_ms=current["wind_speed_10m"],
            wind_direction_deg=current["wind_direction_10m"],
            solar_radiation_wm2=current["shortwave_radiation"],
        ),
        solar=Solar(),
        details=EnvironmentDetails(
            data_type="model",
            observation_time_utc=data["observation_time_utc"],
            averaging_interval_s=interval,
            timezone=data["timezone"],
            model_grid=ModelGrid(**data["grid"]),
            weather=WeatherExtras(
                wind_gusts_ms=current["wind_gusts_10m"],
                precipitation_mm=current["precipitation"],
                cloud_cover_pct=current["cloud_cover"],
            ),
            field_status=field_status,
            units=UNITS,
            notes=notes,
            forecast=data["forecast"],
        ),
    )
