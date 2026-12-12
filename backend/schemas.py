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


FieldStatus = Literal["ok", "unavailable", "not_implemented", "disabled"]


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


class AirQualityPollutants(BaseModel):
    co: float | None = Field(None, description="µg/m³, carbon MONOXIDE (not CO2)")
    so2: float | None = Field(None, description="µg/m³")
    o3: float | None = Field(None, description="µg/m³")
    dust: float | None = Field(None, description="µg/m³, mineral dust near surface")


class EnvironmentAirQuality(BaseModel):
    """Source details of environment.aqi/pm25/pm10/no2 (proposed, pending team approval)."""

    status: Literal["ok", "unavailable", "disabled"]
    source: str
    data_type: str = "model"
    model: str | None = None
    resolution: str | None = None
    aqi_standard: str | None = None
    aqi_category: str | None = None
    observation_time_utc: str | None = None
    averaging_interval_s: int | None = None
    model_grid: ModelGrid | None = None
    pollutants: AirQualityPollutants = AirQualityPollutants()
    error: str | None = None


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
    field_sources: dict[str, str] = Field(default_factory=dict)
    units: dict[str, str]
    notes: list[str]
    forecast: Forecast | None = None
    air_quality: EnvironmentAirQuality | None = None


class EnvironmentResponse(BaseModel):
    meta: Meta
    location: Location
    environment: Environment
    solar: Solar
    details: EnvironmentDetails


# ----------------------------------------------------------------- /api/air-quality


class AirQualityValues(BaseModel):
    aqi: float | None = Field(None, description="European AQI (see details.aqi_standard)")
    aqi_category: str | None = Field(None, description="EEA band of aqi")
    pm25: float | None = Field(None, description="µg/m³")
    pm10: float | None = Field(None, description="µg/m³")
    no2: float | None = Field(None, description="µg/m³")
    co: float | None = Field(None, description="µg/m³, carbon MONOXIDE (not CO2)")
    so2: float | None = Field(None, description="µg/m³")
    o3: float | None = Field(None, description="µg/m³")
    dust: float | None = Field(None, description="µg/m³")


class AirQualitySeries(BaseModel):
    time_utc: list[str | None]
    aqi: list[float | None]
    pm25: list[float | None]
    pm10: list[float | None]
    no2: list[float | None]
    co: list[float | None]
    so2: list[float | None]
    o3: list[float | None]
    dust: list[float | None]


class ModelAirQualityInfo(BaseModel):
    status: Literal["ok", "unavailable", "disabled"]
    source: str
    data_type: str = "model"
    model: str
    domain: str
    resolution: str
    observation_time_utc: str | None = None
    averaging_interval_s: int | None = None
    timezone: str | None = None
    model_grid: ModelGrid | None = None
    error: str | None = None


class StationMeasurement(BaseModel):
    parameter: str | None
    value: float | None
    units: str | None = Field(None, description="As reported by OpenAQ, not converted")
    datetime_utc: str | None
    age_hours: float | None
    is_stale: bool
    sensor_id: int | None = None


class Station(BaseModel):
    location_id: int | None
    name: str | None
    provider: str | None
    latitude: float
    longitude: float
    distance_km: float = Field(..., description="Great-circle distance from the requested point")
    is_monitor: bool | None = None
    datetime_last_utc: str | None = None
    measurements: list[StationMeasurement]


class StationsInfo(BaseModel):
    status: Literal[
        "ok", "no_api_key", "no_stations_in_radius", "no_recent_data",
        "unauthorized", "rate_limited", "timeout", "error", "disabled",
    ]
    source: str
    data_type: str = "station_measurement"
    search_radius_km: float
    stale_after_hours: float
    message: str | None = None
    items: list[Station] = Field(default_factory=list)


class AirQualityDetails(BaseModel):
    aqi_standard: str
    model: ModelAirQualityInfo
    stations: StationsInfo
    history: AirQualitySeries | None = None
    forecast: AirQualitySeries | None = None
    field_status: dict[str, FieldStatus]
    field_sources: dict[str, str]
    units: dict[str, str]
    notes: list[str]


class AirQualityResponse(BaseModel):
    meta: Meta
    location: Location
    air_quality: AirQualityValues
    details: AirQualityDetails


# --------------------------------------------------------------------- /api/location


class AddressValues(BaseModel):
    province: str | None = Field(None, description="İl")
    district: str | None = Field(None, description="İlçe")
    neighbourhood: str | None = Field(None, description="Mahalle / köy / yayla")
    road: str | None = Field(None, description="Cadde / sokak / yol")
    building_name: str | None = Field(None, description="Only if OSM names a building")
    region: str | None = Field(None, description="Geographical region (e.g. Karadeniz Bölgesi)")
    country: str | None = None
    country_code: str | None = None
    iso3166_2: str | None = Field(None, description="Province code, e.g. TR-78")


class Terrain(BaseModel):
    elevation_m: float | None = Field(None, description="Ground/surface elevation from the DEM, m. Not building height.")


class MatchedObject(BaseModel):
    osm_type: str | None = None
    osm_id: int | None = None
    category: str | None = None
    type: str | None = None
    addresstype: str | None = None
    name: str | None = None
    place_rank: int | None = None
    latitude: float | None = Field(None, description="Coordinate returned by Nominatim for the object")
    longitude: float | None = None
    bounding_box: list[float | None] | None = Field(None, description="[south, north, west, east]")
    distance_m: float | None = Field(None, description="Great-circle distance request point -> object coordinate")
    request_point_in_bounding_box: bool | None = None
    is_building: bool = False


AddressStatus = Literal["ok", "not_found", "rate_limited", "blocked", "timeout", "error"]
ElevationStatus = Literal["ok", "unavailable", "rate_limited", "blocked", "timeout", "error"]


class AddressInfo(BaseModel):
    status: AddressStatus
    source: str
    data_type: str
    address_keys: dict[str, str] = Field(default_factory=dict, description="OSM address key used per field")
    matched_object: MatchedObject | None = None
    retrieved_at_utc: str | None = None
    from_cache: bool = False
    licence: str
    message: str | None = None


class ElevationInfo(BaseModel):
    status: ElevationStatus
    source: str
    data_type: str
    dem: str
    resolution: str
    surface_type: str
    vertical_reference: str
    retrieved_at_utc: str | None = None
    from_cache: bool = False
    attribution: str
    message: str | None = None


class LocationDetails(BaseModel):
    address: AddressInfo
    elevation: ElevationInfo
    field_status: dict[str, FieldStatus]
    field_sources: dict[str, str]
    units: dict[str, str]
    notes: list[str]


class LocationResponse(BaseModel):
    meta: Meta
    location: Location
    address: AddressValues
    terrain: Terrain
    details: LocationDetails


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
