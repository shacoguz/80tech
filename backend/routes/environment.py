"""GET /api/environment - live meteorology (Open-Meteo) + model air quality in the shared schema."""

from __future__ import annotations

import asyncio
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from schemas import (
    AirQualityPollutants,
    Environment,
    EnvironmentAirQuality,
    EnvironmentDetails,
    EnvironmentResponse,
    ErrorResponse,
    Location,
    Meta,
    ModelGrid,
    Solar,
    TodaySun,
    WeatherExtras,
)
from services import air_quality_service as aq
from services import open_meteo
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["environment"])

# Contract fields that no data source provides yet. They stay null (never invented).
NOT_IMPLEMENTED_FIELDS = ("solar.suitable_rooftop_m2",)
# Need a user-chosen system size -> provided by GET /api/solar?peak_power_kwp=...
REQUIRES_INPUT_FIELDS = (
    "solar.estimated_capacity_kwp",
    "solar.annual_generation_mwh",
    "solar.annual_co2_offset_tons",
)

# contract field -> Open-Meteo weather variable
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
# Additive fields (backward compatible): contract field -> Open-Meteo current variable
EXTRA_TO_OPEN_METEO = {
    "details.weather.apparent_temperature_c": "apparent_temperature",
    "details.weather.weather_code": "weather_code",
    "details.weather.is_day": "is_day",
    "details.weather.solar_radiation_instant_wm2": "shortwave_radiation_instant",
}

# contract field -> air quality service field
CONTRACT_TO_AIR_QUALITY = {
    "environment.aqi": "aqi",
    "environment.pm25": "pm25",
    "environment.pm10": "pm10",
    "environment.no2": "no2",
    "details.air_quality.pollutants.co": "co",
    "details.air_quality.pollutants.so2": "so2",
    "details.air_quality.pollutants.o3": "o3",
    "details.air_quality.pollutants.dust": "dust",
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
    "apparent_temperature_c": "°C",
    "weather_code": "WMO code",
    "solar_radiation_instant_wm2": "W/m²",
    "sunshine_duration_h": "h",
    "daylight_duration_h": "h",
    "shortwave_radiation_sum_mj_m2": "MJ/m²",
    "aqi": "European AQI (dimensionless index)",
    "pm25": aq.UGM3,
    "pm10": aq.UGM3,
    "no2": aq.UGM3,
    "co": f"{aq.UGM3} (carbon monoxide, not CO2)",
    "so2": aq.UGM3,
    "o3": aq.UGM3,
    "dust": aq.UGM3,
}

Latitude = Annotated[float, Query(ge=-90, le=90, description="WGS84 latitude", examples=[41.2049])]
Longitude = Annotated[float, Query(ge=-180, le=180, description="WGS84 longitude", examples=[32.6277])]


@router.get(
    "/environment",
    response_model=EnvironmentResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
               503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="Live weather and air quality (model data) for a coordinate",
)
async def get_environment(
    latitude: Latitude,
    longitude: Longitude,
    include_forecast: Annotated[
        bool, Query(description="Add hourly and daily weather forecast series under details.forecast")
    ] = False,
    forecast_days: Annotated[int, Query(ge=1, le=16, description="Used only with include_forecast")] = 7,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> EnvironmentResponse:
    async def air_quality_task():
        if not settings.open_meteo_aq_enabled:
            return None
        return await aq.fetch_model_air_quality(client, settings.open_meteo_aq_base_url, latitude, longitude)

    # Weather and air quality run concurrently; an air-quality failure never drops weather data.
    weather, air = await asyncio.gather(
        open_meteo.fetch_weather(
            client,
            settings.open_meteo_base_url,
            latitude,
            longitude,
            include_forecast=include_forecast,
            forecast_days=forecast_days,
        ),
        air_quality_task(),
        return_exceptions=True,
    )
    if isinstance(weather, BaseException):
        raise weather  # weather is the primary data of this endpoint (unchanged behaviour)

    air_error: UpstreamError | None = None
    if isinstance(air, UpstreamError):
        air_error, air = air, None
    elif isinstance(air, BaseException):
        raise air

    current = weather["current"]
    air_values = air["values"] if air else {}
    air_status = "disabled" if not settings.open_meteo_aq_enabled else ("ok" if air else "unavailable")

    field_status: dict[str, str] = {name: "not_implemented" for name in NOT_IMPLEMENTED_FIELDS}
    field_status.update({name: "requires_input" for name in REQUIRES_INPUT_FIELDS})
    field_sources: dict[str, str] = {}
    for contract_field, variable in CONTRACT_TO_OPEN_METEO.items():
        field_status[contract_field] = "ok" if current.get(variable) is not None else "unavailable"
        field_sources[contract_field] = f"{open_meteo.SOURCE} - model"
    extra = weather.get("extra") or {}
    for contract_field, variable in EXTRA_TO_OPEN_METEO.items():
        field_status[contract_field] = "ok" if extra.get(variable) is not None else "unavailable"
        field_sources[contract_field] = f"{open_meteo.SOURCE} - model"
    for contract_field, name in CONTRACT_TO_AIR_QUALITY.items():
        if air_status == "disabled":
            field_status[contract_field] = "disabled"
        else:
            field_status[contract_field] = "ok" if air_values.get(name) is not None else "unavailable"
        field_sources[contract_field] = f"{aq.MODEL_SOURCE} - model"

    interval = weather["interval_s"]
    window = f"{interval // 60} minutes" if interval else "interval"
    notes = [
        "Values are numerical weather model output for a grid cell (see details.model_grid), "
        "not on-site sensor measurements.",
        f"solar_radiation_wm2 is global horizontal shortwave irradiance averaged over the preceding {window}; "
        "it is not electrical energy production.",
        f"precipitation_mm is the sum and wind_gusts_ms the maximum over the preceding {window}.",
        "aqi, pm25, pm10, no2 come from the CAMS European air quality model (0.1° ≈ 11 km, hourly) "
        "via Open-Meteo; see details.air_quality. Station measurements: GET /api/air-quality.",
        "solar.* is null here: PV production needs a system size; use GET /api/solar "
        "(PVGIS, optional peak_power_kwp). Rooftop area is not implemented yet.",
    ]
    if air_error is not None:
        notes.append(f"Air quality unavailable: {air_error.message}; weather data is unaffected.")
    if include_forecast:
        notes.append(
            "Hourly radiation is the mean and hourly precipitation the sum of the preceding hour; "
            "daily shortwave_radiation_sum is energy in MJ/m²."
        )

    sources = [open_meteo.SOURCE] + ([aq.MODEL_SOURCE] if air else [])

    return EnvironmentResponse(
        meta=Meta(source=" + ".join(sources), is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        environment=Environment(
            aqi=air_values.get("aqi"),
            pm25=air_values.get("pm25"),
            pm10=air_values.get("pm10"),
            no2=air_values.get("no2"),
            temperature_c=current["temperature_2m"],
            humidity_pct=current["relative_humidity_2m"],
            wind_speed_ms=current["wind_speed_10m"],
            wind_direction_deg=current["wind_direction_10m"],
            solar_radiation_wm2=current["shortwave_radiation"],
        ),
        solar=Solar(),
        details=EnvironmentDetails(
            data_type="model",
            observation_time_utc=weather["observation_time_utc"],
            averaging_interval_s=interval,
            timezone=weather["timezone"],
            utc_offset_seconds=weather.get("utc_offset_seconds"),
            model_grid=ModelGrid(**weather["grid"]),
            weather=WeatherExtras(
                wind_gusts_ms=current["wind_gusts_10m"],
                precipitation_mm=current["precipitation"],
                cloud_cover_pct=current["cloud_cover"],
                apparent_temperature_c=extra.get("apparent_temperature"),
                weather_code=int(extra["weather_code"]) if extra.get("weather_code") is not None else None,
                is_day=bool(extra["is_day"]) if extra.get("is_day") is not None else None,
                solar_radiation_instant_wm2=extra.get("shortwave_radiation_instant"),
            ),
            today=TodaySun(**weather["today"]) if weather.get("today") else None,
            field_status=field_status,
            field_sources=field_sources,
            units=UNITS,
            notes=notes,
            forecast=weather["forecast"],
            air_quality=EnvironmentAirQuality(
                status=air_status,
                source=aq.MODEL_SOURCE,
                model=aq.MODEL_NAME,
                resolution=aq.MODEL_RESOLUTION,
                aqi_standard=aq.AQI_STANDARD,
                aqi_category=air["aqi_category"] if air else None,
                observation_time_utc=air["observation_time_utc"] if air else None,
                averaging_interval_s=air["interval_s"] if air else None,
                model_grid=ModelGrid(**air["grid"]) if air else None,
                pollutants=AirQualityPollutants(
                    co=air_values.get("co"), so2=air_values.get("so2"),
                    o3=air_values.get("o3"), dust=air_values.get("dust"),
                ),
                error=(air_error.message + (f" ({air_error.details})" if air_error.details else ""))
                if air_error else None,
            ),
        ),
    )
