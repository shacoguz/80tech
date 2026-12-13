"""Pydantic response models.

Field names of `meta`, `location`, `environment` and `solar` follow
sozlesmeson.md section 5 exactly. Do NOT rename them without team approval.
`details` is a backend-proposed, additive block (pending team approval).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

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


FieldStatus = Literal["ok", "unavailable", "not_implemented", "disabled", "requires_input"]


class WeatherExtras(BaseModel):
    wind_gusts_ms: float | None = Field(None, description="m/s, max of the preceding interval")
    precipitation_mm: float | None = Field(None, description="mm, sum of the preceding interval")
    cloud_cover_pct: float | None = Field(None, description="%, total cloud cover")
    apparent_temperature_c: float | None = Field(None, description="°C, 'feels like' (model)")
    weather_code: int | None = Field(None, description="WMO weather interpretation code (model)")
    is_day: bool | None = Field(None, description="True if the sun is above the horizon at the model time step")
    solar_radiation_instant_wm2: float | None = Field(
        None, description="W/m², shortwave (GHI) at the model time step (not an interval mean)"
    )


class TodaySun(BaseModel):
    date_local: str | None = None
    sunshine_duration_h: float | None = Field(None, description="h, cloud-dependent sunshine (model forecast)")
    daylight_duration_h: float | None = Field(None, description="h, astronomical day length")
    sunrise_local: str | None = Field(None, description="Local time (see details.timezone), ISO 8601")
    sunset_local: str | None = Field(None, description="Local time (see details.timezone), ISO 8601")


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
    utc_offset_seconds: int | None = Field(None, description="Offset of details.timezone from UTC")
    model_grid: ModelGrid
    weather: WeatherExtras
    today: TodaySun | None = None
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


# ------------------------------------------------------------------------ /api/solar


class PvLosses(BaseModel):
    angle_of_incidence: float | None = Field(None, description="%, negative = loss")
    spectral: float | None = Field(None, description="%, positive = gain")
    temperature_and_low_irradiance: float | None = Field(None, description="%, negative = loss")
    system: float | None = Field(None, description="%, user/system input (cables, inverter, soiling...)")
    total: float | None = Field(None, description="%, total change vs. nominal, negative = loss")


class PvSystem(BaseModel):
    peak_power_kwp: float
    peak_power_source: Literal["user_input", "reference_1_kwp"]
    tilt_deg: float | None = None
    tilt_optimal: bool = False
    azimuth_deg: float | None = Field(None, description="0 = south, 90 = west, -90 = east (PVGIS convention)")
    azimuth_optimal: bool = False
    mounting: str
    mounting_type: str | None = None
    technology: str | None = None


class PvPotential(BaseModel):
    specific_yield_kwh_per_kwp: float | None = Field(None, description="kWh per kWp per year (size independent)")
    annual_generation_kwh: float | None = Field(None, description="kWh/year for details of pv_system")
    annual_in_plane_irradiation_kwh_m2: float | None = Field(None, description="kWh/m²/year on the module plane")
    annual_generation_std_kwh: float | None = Field(None, description="Year-to-year standard deviation, kWh")
    losses_pct: PvLosses
    system: PvSystem


class MonthlySeries(BaseModel):
    month: list[int | None] = Field(..., description="1 = January ... 12 = December")
    generation_kwh: list[float | None]
    generation_kwh_per_day: list[float | None]
    in_plane_irradiation_kwh_m2: list[float | None]
    generation_std_kwh: list[float | None]


SourceStatus = Literal[
    "ok", "not_requested", "location_not_supported", "rate_limited", "timeout", "unauthorized", "error",
]


class PvgisInfo(BaseModel):
    status: SourceStatus
    source: str
    tool: str
    data_type: str
    resolution: str | None = None
    radiation_db: str | None = None
    meteo_db: str | None = None
    year_min: int | None = None
    year_max: int | None = None
    use_horizon: bool | None = None
    horizon_db: str | None = None
    pvgis_elevation_m: float | None = None
    retrieved_at_utc: str | None = None
    from_cache: bool = False
    message: str | None = None


class OpenMeteoSolarInfo(BaseModel):
    status: SourceStatus
    source: str
    data_type: str = "weather_model"
    model_grid: ModelGrid | None = None
    timezone: str | None = None
    from_cache: bool = False
    message: str | None = None


class AstronomyInfo(BaseModel):
    status: Literal["ok"] = "ok"
    source: str
    data_type: str = "astronomical_calculation"
    calculated_at_utc: str


class SolarSources(BaseModel):
    open_meteo: OpenMeteoSolarInfo
    pvgis_climate: PvgisInfo
    pvgis_typical_day: PvgisInfo
    astronomy: AstronomyInfo
    pvgis_pv: PvgisInfo


class EmissionFactorInfo(BaseModel):
    value_t_per_mwh: float
    source: str
    url: str | None = None
    is_default: bool


# solar_radiation block ---------------------------------------------------------


class RadiationNow(BaseModel):
    time_utc: str | None = None
    ghi_wm2: float | None = Field(None, description="Global horizontal irradiance, instantaneous, W/m²")
    direct_horizontal_wm2: float | None = Field(None, description="Direct (beam) on horizontal plane, W/m²")
    diffuse_horizontal_wm2: float | None = Field(None, description="Diffuse on horizontal plane, W/m²")
    dni_wm2: float | None = Field(None, description="Direct normal irradiance, W/m²")
    cloud_cover_pct: float | None = None
    is_day: bool | None = None


class SunNow(BaseModel):
    elevation_deg: float = Field(..., description="Apparent solar elevation (refraction corrected), °")
    geometric_elevation_deg: float
    azimuth_deg: float = Field(..., description="0 = north, 90 = east, 180 = south, 270 = west")
    is_above_horizon: bool
    calculated_at_utc: str
    sunrise_local: str | None = None
    sunset_local: str | None = None
    daylight_duration_h: float | None = Field(None, description="Astronomical day length (sunrise-sunset), h")


class SolarToday(BaseModel):
    date_local: str | None = None
    ghi_total_kwh_m2: float | None = Field(None, description="Horizontal solar energy for the whole local day")
    sunshine_duration_h: float | None = Field(None, description="Hours with direct sun (DNI > 120 W/m²), weather model")
    daylight_duration_h: float | None = Field(None, description="Astronomical day length, h")
    sunshine_to_daylight_ratio: float | None = None
    cloud_cover_mean_pct: float | None = None


class HourlySolar(BaseModel):
    time_utc: list[str | None]
    time_local: list[str]
    ghi_wm2: list[float | None]
    direct_horizontal_wm2: list[float | None]
    diffuse_horizontal_wm2: list[float | None]
    cloud_cover_pct: list[float | None]
    sunshine_duration_min: list[float | None]


class DailySolar(BaseModel):
    date_local: list[str]
    ghi_total_kwh_m2: list[float | None]
    sunshine_duration_h: list[float | None]
    daylight_duration_h: list[float | None]
    cloud_cover_mean_pct: list[float | None]
    sunrise_local: list[str | None]
    sunset_local: list[str | None]


class LongTermMonthly(BaseModel):
    month: list[int]
    ghi_kwh_m2: list[float | None] = Field(..., description="Mean monthly horizontal irradiation, kWh/m²/month")
    ghi_daily_mean_kwh_m2: list[float | None]
    dni_kwh_m2: list[float | None] = Field(..., description="Mean monthly direct-normal irradiation, kWh/m²/month")
    diffuse_fraction: list[float | None] = Field(..., description="Diffuse / global ratio (0-1)")


class AnnualByYear(BaseModel):
    year: list[int]
    ghi_kwh_m2: list[float]


class LongTermSolar(BaseModel):
    period: str | None = None
    annual_ghi_kwh_m2: float | None = None
    daily_mean_ghi_kwh_m2: float | None = None
    monthly: LongTermMonthly
    annual_by_year: AnnualByYear


class TypicalDay(BaseModel):
    month: int
    time_utc: list[str]
    ghi_wm2: list[float | None]
    direct_horizontal_wm2: list[float | None]
    diffuse_horizontal_wm2: list[float | None]
    clear_sky_ghi_wm2: list[float | None]


class SolarRadiation(BaseModel):
    now: RadiationNow | None = None
    sun: SunNow
    today: SolarToday | None = None
    hourly_today: HourlySolar | None = None
    daily: DailySolar | None = None
    long_term: LongTermSolar | None = None
    typical_day: TypicalDay | None = None


class PvSystemResult(BaseModel):
    """Optional PV production estimate (PVGIS PVcalc), only when peak_power_kwp is given."""

    potential: PvPotential
    monthly: MonthlySeries
    emission_factor: EmissionFactorInfo


class SolarDetails(BaseModel):
    sources: SolarSources
    field_status: dict[str, FieldStatus]
    field_sources: dict[str, str]
    units: dict[str, str]
    notes: list[str]
    attribution: list[str]


class SolarResponse(BaseModel):
    meta: Meta
    location: Location
    solar: Solar
    solar_radiation: SolarRadiation
    pv_system: PvSystemResult | None = None
    details: SolarDetails


# ------------------------------------------------------------------------ /api/buildings


class GeoJsonGeometry(BaseModel):
    type: Literal["Polygon", "MultiPolygon"]
    coordinates: list[Any] = Field(..., description="RFC 7946: [longitude, latitude]")


class LatLon(BaseModel):
    latitude: float
    longitude: float


HeightSource = Literal[
    "osm_height_tag", "osm_building_parts", "estimated_from_levels",
    "estimated_from_nearby_levels", "assumed_default_levels", "unknown",
]


class BuildingHeight(BaseModel):
    height_m: float | None = Field(
        None, description="From OSM data only: height=*, building parts, or building:levels x floor height. "
                          "null when OSM has neither height nor levels")
    recorded_height_m: float | None = Field(None, description="OSM height=* as recorded (not verified by us)")
    estimated_height_m: float | None = Field(
        None, description="Estimate (is_estimated=true): from levels, neighbour median or scenario default")
    estimated_levels: float | None = Field(
        None, description="Estimated levels when OSM has no building:levels (neighbour median or default)")
    height_source: HeightSource
    height_method: str | None = None
    is_estimated: bool
    assumptions: list[str]
    notes: list[str]


class RoofInfo(BaseModel):
    shape: str | None = None
    height_m: float | None = None
    angle_deg: float | None = None
    direction_deg: float | None = Field(None, description="OSM roof:direction: direction the main roof face looks to")
    orientation: Literal["along", "across"] | None = None
    levels: float | None = None
    source: str = "osm_tags"


class BuildingPart(BaseModel):
    osm_type: str
    osm_id: int
    levels: float | None = None
    min_level: float | None = None
    height_m: float | None = None
    height_source: HeightSource
    is_estimated: bool
    min_height_m: float | None = None
    min_height_source: str | None = None
    roof_shape: str | None = None
    footprint_area_m2: float
    geometry: GeoJsonGeometry | None = None


class Building(BaseModel):
    osm_type: Literal["way", "relation"]
    osm_id: int
    osm_url: str
    name: str | None = None
    building_type: str | None = None
    geometry: GeoJsonGeometry | None = None
    geometry_type: Literal["Polygon", "MultiPolygon"]
    holes: int
    centroid: LatLon
    footprint_area_m2: float = Field(..., description="Geodesic footprint area; NOT roof surface area")
    perimeter_m: float
    contains_point: bool
    distance_to_boundary_m: float = Field(..., description="0 when the point is inside")
    point_to_boundary_m: float = Field(..., description="Distance from the point to the outline, inside or outside")
    distance_to_centroid_m: float
    bearing_from_point_deg: float = Field(..., description="From the query point to the centroid, 0 = north")
    direction_from_point: str
    footprint_long_axis_bearing_deg: float | None = Field(
        None, description="Geometric long axis of the footprint (0-180°). Not the roof direction.")
    levels: float | None = None
    levels_underground: float | None = None
    min_level: float | None = None
    height: BuildingHeight
    min_height_m: float | None = None
    min_height_source: str | None = None
    roof: RoofInfo
    parts: list[BuildingPart]
    osm_tags: dict[str, str]


class SelectionCandidate(BaseModel):
    osm_type: str
    osm_id: int
    contains_point: bool
    point_to_boundary_m: float
    footprint_area_m2: float


class NearestBuilding(BaseModel):
    osm_type: str
    osm_id: int
    distance_to_boundary_m: float
    direction_from_point: str


SelectionStatus = Literal[
    "inside", "on_boundary", "multiple_matches", "outside_near_buildings", "no_buildings_recorded",
    "selected_by_osm_id", "osm_id_not_found", "osm_id_not_a_building",
]


class BuildingSelection(BaseModel):
    status: SelectionStatus
    method: Literal["point_in_polygon", "osm_id"]
    boundary_tolerance_m: float
    candidates: list[SelectionCandidate]
    nearest_building: NearestBuilding | None = None
    message: str


class HeightCounts(BaseModel):
    with_recorded_height: int
    with_levels: int
    height_estimated_from_levels: int
    height_from_building_parts: int
    height_unknown: int = Field(..., description="No OSM height, levels or part heights (estimates may exist)")
    height_estimated_from_nearby_levels: int = 0
    height_assumed_default: int = 0


class AreaContext(BaseModel):
    classification: Literal["urban", "suburban", "rural", "undetermined"]
    building_density_per_ha: float | None = None
    built_up_ratio: float | None = None
    radius_m: float
    method: str


class BuildingsSummary(BaseModel):
    radius_m: float
    total_building_objects: int = Field(..., description="OSM objects tagged building=* within the radius")
    active_buildings: int
    valid_geometry: int
    invalid_geometry: int
    valid_geometry_ratio: float | None = None
    excluded_non_active: dict[str, int]
    heights: HeightCounts
    recorded_height_ratio: float | None = None
    levels_ratio: float | None = None
    building_parts_total: int
    building_parts_unattached: int
    nearby_returned: int
    nearby_truncated: bool
    nearest_building_distance_m: float | None = None
    is_complete_inventory: bool = False


class InvalidGeometry(BaseModel):
    osm_type: str
    osm_id: int
    reason: str


class OverpassInfo(BaseModel):
    status: Literal["ok", "partial"]
    source: str
    server: str
    osm_base_timestamp: str | None = None
    retrieved_at_utc: str | None = None
    from_cache: bool
    cache_layer: Literal["memory", "disk"] | None = None
    fetched_center: list[float]
    fetched_radius_m: float
    remark: str | None = None
    element_cap_reached: bool = False
    failed_attempts: list[dict[str, Any]] = []


class BuildingsDetails(BaseModel):
    selection: BuildingSelection
    area_context: AreaContext | None = None
    default_levels: dict[str, float] = {}
    source: OverpassInfo
    floor_height_m: float
    floor_height_source: Literal["default_assumption", "user_assumption"]
    invalid_geometries: list[InvalidGeometry]
    field_sources: dict[str, str]
    units: dict[str, str]
    notes: list[str]
    attribution: list[str]


class BuildingsResponse(BaseModel):
    meta: Meta
    location: Location
    selected_building: Building | None = None
    nearby_buildings: list[Building]
    summary: BuildingsSummary
    details: BuildingsDetails


# --------------------------------------------------------------------------- /api/shadow


class ShadowBlocker(BaseModel):
    osm_type: str
    osm_id: int
    height_m: float = Field(..., description="Height used: height_m, else estimated_height_m")
    height_source: str
    height_reliability: Literal["recorded", "from_recorded_levels", "estimated_from_neighbours",
                                "scenario_assumption", "unknown"]
    is_estimated: bool
    distance_m: float = Field(..., description="Along the sun ray from the analysis point to the footprint")
    shadow_length_m: float = Field(..., description="(height - analysis height) / tan(sun elevation)")


class ShadowInstant(BaseModel):
    time_utc: str
    time_local: str
    sun_elevation_deg: float
    sun_azimuth_deg: float
    shadow_direction_deg: float | None = Field(None, description="Sun azimuth + 180°")
    is_day: bool
    is_shaded: bool | None = Field(None, description="null at night (night is not building shade)")
    blocking: list[ShadowBlocker]
    ray_exceeds_radius: bool = Field(
        ..., description="Low sun: buildings beyond radius_m could also shade the point (not modelled)")


class ShadowInterval(BaseModel):
    state: Literal["sun", "shade", "night"]
    start_local: str
    end_local: str
    start_utc: str
    end_utc: str
    duration_h: float


class ShadingBuilding(BaseModel):
    osm_type: str
    osm_id: int
    height_m: float
    height_source: str
    height_reliability: str
    is_estimated: bool
    shaded_h: float


class ShadowDaily(BaseModel):
    date_local: str
    timezone: str
    step_minutes: int
    sunrise_local: str | None = None
    sunset_local: str | None = None
    sunrise_utc: str | None = None
    sunset_utc: str | None = None
    astronomical_daylight_h: float | None = None
    sampled_daylight_h: float
    sun_access_h: float = Field(..., description="Daytime steps not blocked by modelled buildings (geometry only)")
    building_shade_h: float
    shade_ratio: float | None = None
    shade_h_only_estimated_heights: float = Field(
        ..., description="Shade hours caused only by buildings with estimated/assumed heights")
    steps_ray_exceeds_radius: int
    intervals: list[ShadowInterval]
    shading_buildings: list[ShadingBuilding]


class ShadowStep(BaseModel):
    time_local: str
    time_utc: str
    sun_elevation_deg: float
    sun_azimuth_deg: float
    is_day: bool
    is_shaded: bool | None = None
    state: Literal["sun", "shade", "night"]
    blocking_osm_ids: list[int]
    ray_exceeds_radius: bool


class ShadowResult(BaseModel):
    instant: ShadowInstant
    daily: ShadowDaily
    timeline: list[ShadowStep]


class AnalysisPoint(BaseModel):
    latitude: float
    longitude: float
    analysis_height_m: float
    height_basis: Literal["ground", "roof_of_selected_building", "user_input"]
    selection_status: str
    selected_building: dict[str, Any] | None = None
    inside_building_volume: bool = Field(
        ..., description="Point lies inside a building below its roof: not outdoor sunlight")
    excluded_self_building: bool


class ShadowDataQuality(BaseModel):
    radius_m: float
    buildings_analyzed: int
    heights_recorded: int
    heights_from_recorded_levels: int
    heights_estimated_from_neighbours: int
    heights_scenario_assumption: int
    buildings_excluded: int
    invalid_geometries: int
    overpass_status: str
    cache_layer: str | None = None
    from_cache: bool
    result_status: Literal["ok", "no_recorded_buildings", "partial_building_data"]


class ShadowDetails(BaseModel):
    data_quality: ShadowDataQuality
    method: str
    field_sources: dict[str, str]
    notes: list[str]
    attribution: list[str]


class ShadowResponse(BaseModel):
    meta: Meta
    location: Location
    analysis_point: AnalysisPoint
    shadow: ShadowResult
    details: ShadowDetails


# --------------------------------------------------------------------------- /api/land-use


class LandUseError(BaseModel):
    code: str
    message: str
    source: str | None = None


class LandUseCategory(BaseModel):
    area_m2: float
    ratio: float
    feature_count: int
    counted_in_green_total: bool


class GreenSpaces(BaseModel):
    """Frontend summary fields are flat; null when status = unavailable (never zero for a failure)."""

    model_config = {"extra": "allow"}

    status: Literal["ok", "partial", "unavailable"]
    error: LandUseError | None = None
    analysis_radius_m: float | None = None
    analysis_area_m2: float | None = None
    green_area_m2: float | None = None
    green_ratio: float | None = None
    green_ratio_percent: float | None = None
    park_area_m2: float | None = None
    forest_area_m2: float | None = None
    meadow_and_other_green_m2: float | None = None
    green_feature_count: int | None = None
    nearest_green_distance_m: float | None = None
    nearest_park_distance_m: float | None = None
    nearest_search_radius_m: float | None = None
    categories: dict[str, LandUseCategory] | None = None
    category_overlap_m2: float | None = None


class UrbanDensity(BaseModel):
    model_config = {"extra": "allow"}

    status: Literal["ok", "partial", "unavailable"]
    error: LandUseError | None = None
    analysis_radius_m: float | None = None
    building_count: int | None = None
    built_up_area_m2: float | None = None
    built_up_ratio: float | None = None
    built_up_ratio_percent: float | None = None
    buildings_per_ha: float | None = None
    average_height_m: float | None = None
    average_height_osm_only_m: float | None = None
    average_levels: float | None = None
    height_distribution: dict[str, int] | None = None
    classification: Literal["urban", "suburban", "rural"] | None = None
    area_context_150m: dict[str, Any] | None = None


class LandUseDetails(BaseModel):
    data_quality: dict[str, Any]
    units: dict[str, str]
    field_sources: dict[str, str]
    method: str
    notes: list[str]
    attribution: list[str]


class LandUseResponse(BaseModel):
    meta: Meta
    location: Location
    green_spaces: GreenSpaces
    urban_density: UrbanDensity
    details: LandUseDetails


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
