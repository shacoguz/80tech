"""GET /api/solar - how much sunlight and solar energy a location receives.

Main purpose: environmental solar exposure for ANY point (roof, field, park, empty land):
- now:          instantaneous horizontal irradiance (Open-Meteo weather model)
- sun:          astronomical sun position (NOAA equations) + sunrise/sunset/day length
- today/daily:  horizontal energy per day (kWh/m²), sunshine vs daylight duration
- hourly_today: hourly horizontal irradiance profile of the local day (preceding-hour means)
- long_term:    2005-2023 horizontal irradiation climate (PVGIS MRcalc, SARAH3)
- typical_day:  average-day hourly profile for a month (PVGIS DRcalc, horizontal)

Optional: a PV production estimate (PVGIS PVcalc) only when the user gives peak_power_kwp.
Each source fails independently; the remaining data is still returned.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import (
    AstronomyInfo,
    EmissionFactorInfo,
    ErrorResponse,
    Location,
    Meta,
    ModelGrid,
    MonthlySeries,
    OpenMeteoSolarInfo,
    PvgisInfo,
    PvLosses,
    PvPotential,
    PvSystem,
    PvSystemResult,
    Solar,
    SolarDetails,
    SolarRadiation,
    SolarResponse,
    SolarSources,
    SolarToday,
    SunNow,
)
from services import open_meteo
from services import pvgis_service as pv
from services.http_client import UpstreamError, get_http_client
from services.sun_position import sun_position

router = APIRouter(prefix="/api", tags=["solar"])

ASTRONOMY_SOURCE = "NOAA solar position equations (computed by EcoTwin backend)"

UNITS = {
    "now.*_wm2": "W/m² (instantaneous irradiance, power)",
    "hourly_today.*_wm2": "W/m² (mean of the preceding hour)",
    "typical_day.*_wm2": "W/m² (long-term average day, hourly)",
    "*_kwh_m2": "kWh/m² (energy over the stated period; Open-Meteo MJ/m² ÷ 3.6)",
    "sunshine_duration_h": "h (direct sunshine, weather model)",
    "daylight_duration_h": "h (astronomical day length)",
    "sunshine_duration_min": "min per hour",
    "elevation_deg": "° above the horizon",
    "azimuth_deg": "° from north, clockwise",
    "diffuse_fraction": "0-1",
    "cloud_cover_pct": "%",
    "pv_system.*": "see pv_system units: kWh, kWp, t CO2",
}

ATTRIBUTION = [
    "Weather data: Open-Meteo.com (CC BY 4.0)",
    "Solar radiation climate: PVGIS © European Union, Joint Research Centre (PVGIS-SARAH3, ERA5)",
    "Sun position: NOAA Solar Calculator equations",
]


def _status_from(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, pv.PvgisLocationError):
        return "location_not_supported", exc.message
    if isinstance(exc, UpstreamError):
        status = {
            "upstream_rate_limited": "rate_limited",
            "upstream_timeout": "timeout",
            "upstream_unauthorized": "unauthorized",
        }.get(exc.code, "error")
        return status, exc.message + (f" ({exc.details})" if exc.details else "")
    raise exc


def _pvgis_info(tool: str, data_type: str, result: Any, *, not_requested: bool = False) -> PvgisInfo:
    base = {"source": pv.SOURCE, "tool": tool, "data_type": data_type, "resolution": pv.SARAH3_RESOLUTION}
    if not_requested:
        return PvgisInfo(status="not_requested", **base)
    if isinstance(result, Exception):
        status, message = _status_from(result)
        return PvgisInfo(status=status, message=message, **base)
    return PvgisInfo(status="ok", **base, **result["pvgis"])


def _ratio(a: float | None, b: float | None) -> float | None:
    return round(a / b, 2) if a is not None and b else None


@router.get(
    "/solar",
    response_model=SolarResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
    summary="Solar exposure of a location (radiation, sunshine, sun position); optional PV estimate",
)
async def get_solar(
    latitude: Latitude,
    longitude: Longitude,
    days: Annotated[int, Query(ge=1, le=16, description="Days in solar_radiation.daily (today + forecast)")] = 7,
    profile_month: Annotated[int | None, Query(
        ge=1, le=12, description="Month of the long-term typical-day profile (default: current UTC month)",
    )] = None,
    peak_power_kwp: Annotated[float | None, Query(
        gt=0, le=100000, description="OPTIONAL. Only if given, a PV production estimate (pv_system) is added.",
    )] = None,
    tilt_deg: Annotated[float | None, Query(ge=0, le=90, description="PV only: panel tilt")] = None,
    azimuth_deg: Annotated[float | None, Query(
        ge=-180, le=180, description="PV only: 0 = south, 90 = west, -90 = east (PVGIS convention)")] = None,
    system_loss_pct: Annotated[float, Query(ge=0, le=100, description="PV only: system losses")] = 14.0,
    mounting: Annotated[Literal["free", "building"], Query(description="PV only")] = "free",
    technology: Annotated[Literal["crystSi", "CIS", "CdTe"], Query(description="PV only")] = "crystSi",
    emission_factor_t_per_mwh: Annotated[float | None, Query(
        gt=0, le=2, description="PV only: grid emission factor override (t CO2/MWh)")] = None,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> SolarResponse:
    now = datetime.now(timezone.utc)
    month = profile_month or now.month
    pv_requested = peak_power_kwp is not None

    async def pv_task():
        if not pv_requested:
            return None
        return await pv.fetch_pv_estimate(
            client, settings, latitude, longitude, peak_power_kwp=peak_power_kwp,
            system_loss_pct=system_loss_pct, tilt_deg=tilt_deg, azimuth_deg=azimuth_deg,
            mounting=mounting, technology=technology,
        )

    weather, climate, typical, pv_result = await asyncio.gather(
        open_meteo.fetch_solar(client, settings.open_meteo_base_url, latitude, longitude, days=days),
        pv.fetch_monthly_climate(client, settings, latitude, longitude),
        pv.fetch_typical_day(client, settings, latitude, longitude, month),
        pv_task(),
        return_exceptions=True,
    )
    for result in (weather, climate, typical, pv_result):
        if isinstance(result, Exception) and not isinstance(result, (UpstreamError, pv.PvgisLocationError)):
            raise result

    weather_ok = not isinstance(weather, Exception)
    climate_ok = not isinstance(climate, Exception)
    typical_ok = not isinstance(typical, Exception)
    pv_ok = pv_requested and not isinstance(pv_result, Exception)

    if not (weather_ok or climate_ok or typical_ok):
        details = {name: _status_from(r)[1] for name, r in
                   (("open_meteo", weather), ("pvgis_climate", climate), ("pvgis_typical_day", typical))}
        raise UpstreamError("EcoTwin Backend", "All solar radiation sources failed", details=details)

    # ---- astronomy (always available) ----------------------------------------------
    position = sun_position(latitude, longitude, now)
    day0 = (lambda key: weather["daily"][key][0] if weather_ok and weather["daily"][key] else None)
    sun = SunNow(
        elevation_deg=position["elevation_deg"],
        geometric_elevation_deg=position["geometric_elevation_deg"],
        azimuth_deg=position["azimuth_deg"],
        is_above_horizon=position["elevation_deg"] > 0,
        calculated_at_utc=now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        sunrise_local=day0("sunrise_local"),
        sunset_local=day0("sunset_local"),
        daylight_duration_h=day0("daylight_duration_h"),
    )

    today = None
    if weather_ok and weather["daily"]["date_local"]:
        sunshine, daylight = day0("sunshine_duration_h"), day0("daylight_duration_h")
        today = SolarToday(
            date_local=day0("date_local"),
            ghi_total_kwh_m2=day0("ghi_total_kwh_m2"),
            sunshine_duration_h=sunshine,
            daylight_duration_h=daylight,
            sunshine_to_daylight_ratio=_ratio(sunshine, daylight),
            cloud_cover_mean_pct=day0("cloud_cover_mean_pct"),
        )

    radiation = SolarRadiation(
        now=weather["current"] if weather_ok else None,
        sun=sun,
        today=today,
        hourly_today=weather["hourly_today"] if weather_ok else None,
        daily=weather["daily"] if weather_ok else None,
        long_term={k: v for k, v in climate.items() if k != "pvgis"} if climate_ok else None,
        typical_day={k: v for k, v in typical.items() if k != "pvgis"} if typical_ok else None,
    )

    # ---- optional PV estimate --------------------------------------------------------
    pv_system = None
    solar = Solar()
    if pv_ok:
        factor = emission_factor_t_per_mwh or pv.DEFAULT_EMISSION_FACTOR_T_PER_MWH
        annual_kwh = pv_result["annual_generation_kwh"]
        annual_mwh = round(annual_kwh / 1000, 3) if annual_kwh is not None else None
        solar = Solar(
            estimated_capacity_kwp=peak_power_kwp,
            annual_generation_mwh=annual_mwh,
            annual_co2_offset_tons=round(annual_mwh * factor, 3) if annual_mwh is not None else None,
        )
        pv_system = PvSystemResult(
            potential=PvPotential(
                specific_yield_kwh_per_kwp=pv_result["specific_yield_kwh_per_kwp"],
                annual_generation_kwh=annual_kwh,
                annual_in_plane_irradiation_kwh_m2=pv_result["annual_in_plane_irradiation_kwh_m2"],
                annual_generation_std_kwh=pv_result["annual_generation_std_kwh"],
                losses_pct=PvLosses(**pv_result["losses_pct"]),
                system=PvSystem(
                    peak_power_kwp=pv_result["peak_power_kwp"], peak_power_source="user_input",
                    tilt_deg=pv_result["tilt_deg"], tilt_optimal=pv_result["tilt_optimal"],
                    azimuth_deg=pv_result["azimuth_deg"], azimuth_optimal=pv_result["azimuth_optimal"],
                    mounting=mounting, mounting_type=pv_result["mounting_type"], technology=pv_result["technology"],
                ),
            ),
            monthly=MonthlySeries(**pv_result["monthly"]),
            emission_factor=EmissionFactorInfo(
                value_t_per_mwh=factor,
                source="user input" if emission_factor_t_per_mwh else pv.EMISSION_FACTOR_SOURCE,
                url=None if emission_factor_t_per_mwh else pv.EMISSION_FACTOR_URL,
                is_default=emission_factor_t_per_mwh is None,
            ),
        )

    # ---- status, sources, notes --------------------------------------------------
    def st(ok: bool, value: Any = True) -> str:
        return "ok" if ok and value is not None else "unavailable"

    pv_field = "ok" if pv_ok else ("unavailable" if pv_requested else "requires_input")
    field_status = {
        "solar_radiation.now": st(weather_ok),
        "solar_radiation.sun": "ok",
        "solar_radiation.today": st(weather_ok, today),
        "solar_radiation.hourly_today": st(weather_ok),
        "solar_radiation.daily": st(weather_ok),
        "solar_radiation.long_term": st(climate_ok),
        "solar_radiation.typical_day": st(typical_ok),
        "solar.suitable_rooftop_m2": "not_implemented",
        "solar.estimated_capacity_kwp": pv_field,
        "solar.annual_generation_mwh": pv_field,
        "solar.annual_co2_offset_tons": pv_field,
    }
    field_sources = {
        "solar_radiation.now": "Open-Meteo weather model - instantaneous values",
        "solar_radiation.sun.elevation_deg/azimuth_deg": "astronomical calculation (NOAA)",
        "solar_radiation.sun.sunrise/sunset/daylight": "Open-Meteo - astronomical",
        "solar_radiation.today / daily": "Open-Meteo weather model (past hours + forecast for the rest of the day)",
        "solar_radiation.hourly_today": "Open-Meteo weather model",
        "solar_radiation.long_term": "PVGIS MRcalc - satellite-based PVGIS-SARAH3, 2005-2023 average",
        "solar_radiation.typical_day": "PVGIS DRcalc - satellite-based PVGIS-SARAH3, long-term average day",
        "solar.* / pv_system": "PVGIS PVcalc (only with peak_power_kwp) + calculation",
    }
    notes = [
        "All radiation values refer to a HORIZONTAL surface unless stated otherwise; tilted-plane values "
        "appear only in pv_system.",
        "W/m² is instantaneous power (irradiance); kWh/m² is energy received over a period (irradiation).",
        "now = instantaneous model values; hourly_today = mean of the preceding hour; today/daily = whole local "
        "day from the weather model (includes forecast hours).",
        "long_term and typical_day are 2005-2023 averages (PVGIS-SARAH3, ~5 km). They are climate, not today's values.",
        "sunshine_duration = hours of direct sun from the weather model (clouds matter); daylight_duration = "
        "astronomical sunrise-to-sunset length. They are different quantities.",
        "Sun elevation/azimuth are pure astronomy: clouds, terrain and buildings are ignored.",
        "Shading by nearby buildings and trees is NOT included anywhere. PVGIS includes distant terrain horizon only.",
        "typical_day times are UTC (Turkey = UTC+3).",
    ]
    if not pv_requested:
        notes.append("No PV estimate requested: pass peak_power_kwp to add pv_system (optional).")
        if any(v is not None for v in (tilt_deg, azimuth_deg, emission_factor_t_per_mwh)):
            notes.append("PV parameters were ignored because peak_power_kwp was not given.")
    for name, result in (("Open-Meteo", weather), ("PVGIS long-term", climate),
                         ("PVGIS typical day", typical), ("PVGIS PV estimate", pv_result)):
        if isinstance(result, Exception):
            notes.append(f"{name} unavailable: {_status_from(result)[1]}")

    sources = []
    if weather_ok:
        sources.append(open_meteo.SOURCE)
    if climate_ok or typical_ok or pv_ok:
        sources.append(f"{pv.SOURCE} (PVGIS-SARAH3)")
    sources.append("NOAA solar position")

    om_info = OpenMeteoSolarInfo(
        status="ok" if weather_ok else _status_from(weather)[0],
        source=open_meteo.SOURCE,
        model_grid=ModelGrid(**weather["grid"]) if weather_ok else None,
        timezone=weather["timezone"] if weather_ok else None,
        from_cache=weather["from_cache"] if weather_ok else False,
        message=None if weather_ok else _status_from(weather)[1],
    )

    return SolarResponse(
        meta=Meta(source=" + ".join(sources), is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        solar=solar,
        solar_radiation=radiation,
        pv_system=pv_system,
        details=SolarDetails(
            sources=SolarSources(
                open_meteo=om_info,
                pvgis_climate=_pvgis_info("MRcalc", "satellite_based_long_term_average", climate),
                pvgis_typical_day=_pvgis_info("DRcalc", "satellite_based_long_term_average_day", typical),
                astronomy=AstronomyInfo(source=ASTRONOMY_SOURCE, calculated_at_utc=sun.calculated_at_utc),
                pvgis_pv=_pvgis_info("PVcalc", "model_estimate_long_term_average", pv_result,
                                     not_requested=not pv_requested),
            ),
            field_status=field_status,
            field_sources=field_sources,
            units=UNITS,
            notes=notes,
            attribution=ATTRIBUTION,
        ),
    )
