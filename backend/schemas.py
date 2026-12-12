"""Pydantic response models.

Field names of `meta`, `location`, `environment` and `solar` follow
sozlesmeson.md section 5 exactly. Do NOT rename them without team approval.
`details` is a backend-proposed, additive block (pending team approval).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Meta(BaseModel):
    source: str = Field(..., description="Data source(s), e.g. 'Open-Meteo'")
    is_mock: bool = Field(False, description="True only when sample/fallback data is used")
    is_simulated: bool = Field(False, description="True for simulation/projection outputs")
    timestamp: str = Field(default_factory=utc_now_iso, description="Response time, UTC ISO 8601")


class Location(BaseModel):
    id: str | None = None
    name: str | None = None
    latitude: float
    longitude: float


class Environment(BaseModel):
    aqi: float | None = None
    pm25: float | None = Field(None, description="µg/m³")
    pm10: float | None = Field(None, description="µg/m³")
    no2: float | None = Field(None, description="µg/m³")
    temperature_c: float | None = Field(None, description="°C, 2 m")
    humidity_pct: float | None = Field(None, description="%, relative humidity 2 m")
    wind_speed_ms: float | None = Field(None, description="m/s, 10 m")
    wind_direction_deg: float | None = Field(None, description="°, 10 m, meteorological")
    solar_radiation_wm2: float | None = Field(
        None, description="W/m², shortwave (GHI), mean of the preceding interval"
    )


class Solar(BaseModel):
    suitable_rooftop_m2: float | None = None
    estimated_capacity_kwp: float | None = None
    annual_generation_mwh: float | None = None
    annual_co2_offset_tons: float | None = None


FieldStatus = Literal["ok", "unavailable", "not_implemented"]


class WeatherExtras(BaseModel):
    wind_gusts_ms: float | None = Field(None, description="m/s, max of the preceding interval")
    precipitation_mm: float | None = Field(None, description="mm, sum of the preceding interval")
    cloud_cover_pct: float | None = Field(None, description="%, total cloud cover")


class ModelGrid(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    elevation_m: float | None = None


class HourlyForecast(BaseModel):
    time_utc: list[str]
    temperature_c: list[float | None]
    humidity_pct: list[float | None]
    wind_speed_ms: list[float | None]
    wind_direction_deg: list[float | None]
    wind_gusts_ms: list[float | None]
    precipitation_mm: list[float | None]
    solar_radiation_wm2: list[float | None]
    cloud_cover_pct: list[float | None]


class DailyForecast(BaseModel):
    date_local: list[str]
    temperature_max_c: list[float | None]
    temperature_min_c: list[float | None]
    precipitation_sum_mm: list[float | None]
    wind_speed_max_ms: list[float | None]
    wind_gusts_max_ms: list[float | None]
    wind_direction_dominant_deg: list[float | None]
    shortwave_radiation_sum_mj_m2: list[float | None]


class Forecast(BaseModel):
    hourly: HourlyForecast
    daily: DailyForecast


class EnvironmentDetails(BaseModel):
    data_type: str = Field(..., description="'model' = numerical weather model, not a sensor")
    observation_time_utc: str | None = Field(None, description="Validity time of current values")
    averaging_interval_s: int | None = Field(
        None, description="Backward-looking window for radiation, precipitation and gusts"
    )
    timezone: str | None = None
    model_grid: ModelGrid
    weather: WeatherExtras
    field_status: dict[str, FieldStatus]
    units: dict[str, str]
    notes: list[str]
    forecast: Forecast | None = None


class EnvironmentResponse(BaseModel):
    meta: Meta
    location: Location
    environment: Environment
    solar: Solar
    details: EnvironmentDetails


class HealthResponse(BaseModel):
    meta: Meta
    status: Literal["ok"]
    service: str
    version: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list | dict | str | None = None


class ErrorResponse(BaseModel):
    meta: Meta
    error: ErrorBody
