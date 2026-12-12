"""PVGIS 5.3 (EU JRC) grid-connected PV estimate - https://re.jrc.ec.europa.eu/api/v5_3/PVcalc

Verified live (2026-12-12) for Karabük: radiation_db PVGIS-SARAH3, meteo_db ERA5,
2005-2023, horizon shading from a DEM ("DEM-calculated"), errors as HTTP 400
{"message": ..., "status": 400} (e.g. "Location over the sea").
- Results are LONG-TERM AVERAGES for a hypothetical system; not a forecast for a year.
- Terrain horizon is included; shading by nearby buildings/trees is NOT.
- Azimuth (aspect) convention: 0 = south, 90 = west, -90 = east.
- Limit: 30 calls/s per IP; browser (AJAX) access is rejected -> must be proxied by the backend.

CO2: avoided emissions = generation x grid emission factor. Default factor is the official
Turkish national grid combined margin for solar/wind generation, 0.6345 tCO2/MWh
(ETKB, "Türkiye Ulusal Elektrik Şebekesi Emisyon Faktörü Bilgi Formu", calculation year 2021,
published 18.03.2024, UNFCCC CDM Tool 07). It is CO2, an estimate, not a measurement.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from config import Settings
from services.cache import cache
from services.http_client import UpstreamError, get_json

SOURCE = "PVGIS 5.3 (EU JRC)"
CITATION = (
    "PVGIS © European Union (Joint Research Centre, PVGIS 5.3); radiation and meteorological "
    "databases as reported in details.pvgis"
)

DEFAULT_EMISSION_FACTOR_T_PER_MWH = 0.6345
EMISSION_FACTOR_SOURCE = (
    "ETKB Türkiye Ulusal Elektrik Şebekesi Emisyon Faktörü Bilgi Formu (ETKB-EVÇED-FRM-039 Rev.03): "
    "combined margin for solar/wind, calculation year 2021, published 18.03.2024, UNFCCC CDM Tool 07"
)
EMISSION_FACTOR_URL = (
    "https://enerji.gov.tr/Media/Dizin/EVCED/tr/%C3%87evreVe%C4%B0klim/%C4%B0klimDe%C4%9Fi%C5%9Fikli%C4%9Fi/"
    "TUESEmisyonFktr/Belgeler/TUESEF_Bilgi_Formu.pdf"
)

CACHE_TTL_S = 7 * 24 * 3600  # long-term averages; inputs fully define the result


class PvgisLocationError(Exception):
    """PVGIS cannot compute for this location/parameters (HTTP 400), e.g. over the sea."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)  # PVGIS returns some numbers as strings (e.g. l_spec)
    except (TypeError, ValueError):
        return None


def build_params(
    latitude: float, longitude: float, *, peak_power_kwp: float, system_loss_pct: float,
    tilt_deg: float | None, azimuth_deg: float | None, mounting: str, technology: str,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "lat": latitude,
        "lon": longitude,
        "peakpower": peak_power_kwp,
        "loss": system_loss_pct,
        "mountingplace": mounting,
        "pvtechchoice": technology,
        "usehorizon": 1,
        "outputformat": "json",
    }
    if tilt_deg is None and azimuth_deg is None:
        params["optimalangles"] = 1
    elif tilt_deg is None:
        params["aspect"] = azimuth_deg
        params["optimalinclination"] = 1
    else:
        params["angle"] = tilt_deg
        params["aspect"] = azimuth_deg if azimuth_deg is not None else 0
    return params


async def _fetch_raw(client: httpx.AsyncClient, settings: Settings, params: dict[str, Any],
                     tool: str = "PVcalc") -> dict[str, Any]:
    try:
        payload = await get_json(
            client, SOURCE, f"{settings.pvgis_base_url.rstrip('/')}/{tool}", params,
            timeout_s=settings.pvgis_timeout_s,
        )
    except UpstreamError as exc:
        if exc.upstream_status == 400:
            raise PvgisLocationError(str(exc.details or exc.message)) from exc
        raise
    payload["_retrieved_at_utc"] = (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    return payload


async def fetch_pv_estimate(
    client: httpx.AsyncClient,
    settings: Settings,
    latitude: float,
    longitude: float,
    *,
    peak_power_kwp: float,
    system_loss_pct: float,
    tilt_deg: float | None,
    azimuth_deg: float | None,
    mounting: str,
    technology: str,
) -> dict[str, Any]:
    """Normalised PVGIS result. Raises UpstreamError (network) or PvgisLocationError (400)."""
    params = build_params(
        latitude, longitude, peak_power_kwp=peak_power_kwp, system_loss_pct=system_loss_pct,
        tilt_deg=tilt_deg, azimuth_deg=azimuth_deg, mounting=mounting, technology=technology,
    )
    key = ("pvgis", round(latitude, 4), round(longitude, 4), *sorted(params.items()))
    payload, from_cache = await cache.get_or_fetch(key, CACHE_TTL_S, lambda: _fetch_raw(client, settings, params))

    inputs = payload.get("inputs") or {}
    outputs = payload.get("outputs") or {}
    totals = (outputs.get("totals") or {}).get("fixed") or {}
    monthly_rows = (outputs.get("monthly") or {}).get("fixed") or []
    if not totals and not monthly_rows:
        raise UpstreamError(SOURCE, "PVGIS response has no fixed-system outputs")

    fixed = (inputs.get("mounting_system") or {}).get("fixed") or {}
    slope, azimuth = fixed.get("slope") or {}, fixed.get("azimuth") or {}
    meteo = inputs.get("meteo_data") or {}
    module = inputs.get("pv_module") or {}
    location = inputs.get("location") or {}

    rows = sorted((r for r in monthly_rows if isinstance(r, dict)), key=lambda r: r.get("month", 0))
    monthly = {
        "month": [r.get("month") for r in rows],
        "generation_kwh": [_float(r.get("E_m")) for r in rows],
        "generation_kwh_per_day": [_float(r.get("E_d")) for r in rows],
        "in_plane_irradiation_kwh_m2": [_float(r.get("H(i)_m")) for r in rows],
        "generation_std_kwh": [_float(r.get("SD_m")) for r in rows],
    }

    annual_kwh = _float(totals.get("E_y"))
    capacity = _float(module.get("peak_power")) or peak_power_kwp
    return {
        "annual_generation_kwh": annual_kwh,
        "specific_yield_kwh_per_kwp": round(annual_kwh / capacity, 2) if annual_kwh is not None and capacity else None,
        "annual_in_plane_irradiation_kwh_m2": _float(totals.get("H(i)_y")),
        "annual_generation_std_kwh": _float(totals.get("SD_y")),
        "losses_pct": {
            "angle_of_incidence": _float(totals.get("l_aoi")),
            "spectral": _float(totals.get("l_spec")),
            "temperature_and_low_irradiance": _float(totals.get("l_tg")),
            "system": _float(module.get("system_loss")),
            "total": _float(totals.get("l_total")),
        },
        "tilt_deg": _float(slope.get("value")),
        "tilt_optimal": bool(slope.get("optimal")),
        "azimuth_deg": _float(azimuth.get("value")),
        "azimuth_optimal": bool(azimuth.get("optimal")),
        "mounting_type": fixed.get("type"),
        "technology": module.get("technology"),
        "peak_power_kwp": capacity,
        "monthly": monthly,
        "pvgis": {
            "radiation_db": meteo.get("radiation_db"),
            "meteo_db": meteo.get("meteo_db"),
            "year_min": meteo.get("year_min"),
            "year_max": meteo.get("year_max"),
            "use_horizon": meteo.get("use_horizon"),
            "horizon_db": meteo.get("horizon_db"),
            "pvgis_elevation_m": _float(location.get("elevation")),
            "retrieved_at_utc": payload.get("_retrieved_at_utc"),
            "from_cache": from_cache,
        },
    }


# ------------------------------------------------------- climate: MRcalc / DRcalc
# Horizontal-plane solar climate (no PV system involved), verified live 2026-12-12:
# MRcalc horirrad=1 -> H(h)_m  irradiation on the horizontal plane, kWh/m²/month, per year
#        mr_dni=1   -> Hb(n)_m beam irradiation on a plane normal to the sun, kWh/m²/month
#        d2g=1      -> Kd      diffuse / global ratio
# DRcalc angle=0, global=1, clearsky=1 -> average-day hourly profile per month, W/m², UTC:
#        G(i) global, Gb(i) direct, Gd(i) diffuse, Gcs(i) clear-sky global (all horizontal here)
# PVGIS-SARAH3: 0.05° (~5 km) grid, 2005-2023 (PVGIS user manual).

CLIMATE_CACHE_TTL_S = 30 * 24 * 3600
SARAH3_RESOLUTION = "0.05° (~5 km)"
DAYS_IN_MONTH = (31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


async def _climate_raw(client: httpx.AsyncClient, settings: Settings, tool: str,
                       params: dict[str, Any]) -> dict[str, Any]:
    return await _fetch_raw(client, settings, params, tool=tool)


def _meteo_info(payload: dict[str, Any], from_cache: bool) -> dict[str, Any]:
    meteo = (payload.get("inputs") or {}).get("meteo_data") or {}
    location = (payload.get("inputs") or {}).get("location") or {}
    return {
        "radiation_db": meteo.get("radiation_db"),
        "meteo_db": meteo.get("meteo_db"),
        "year_min": meteo.get("year_min"),
        "year_max": meteo.get("year_max"),
        "use_horizon": meteo.get("use_horizon"),
        "horizon_db": meteo.get("horizon_db") or meteo.get("horizon_data"),
        "pvgis_elevation_m": _float(location.get("elevation")),
        "retrieved_at_utc": payload.get("_retrieved_at_utc"),
        "from_cache": from_cache,
    }


async def fetch_monthly_climate(client: httpx.AsyncClient, settings: Settings,
                                latitude: float, longitude: float) -> dict[str, Any]:
    """Long-term horizontal irradiation (PVGIS MRcalc). Raises UpstreamError / PvgisLocationError."""
    params = {"lat": latitude, "lon": longitude, "horirrad": 1, "mr_dni": 1, "d2g": 1,
              "usehorizon": 1, "outputformat": "json"}
    key = ("pvgis-mr", round(latitude, 4), round(longitude, 4))
    payload, from_cache = await cache.get_or_fetch(
        key, CLIMATE_CACHE_TTL_S, lambda: _climate_raw(client, settings, "MRcalc", params))

    rows = (payload.get("outputs") or {}).get("monthly")
    if not isinstance(rows, list) or not rows:
        raise UpstreamError(SOURCE, "PVGIS MRcalc response has no monthly data")

    by_year: dict[int, dict[int, dict[str, float | None]]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("year"), int) or not isinstance(row.get("month"), int):
            continue
        by_year.setdefault(row["year"], {})[row["month"]] = {
            "ghi": _float(row.get("H(h)_m")), "dni": _float(row.get("Hb(n)_m")), "kd": _float(row.get("Kd")),
        }

    def month_mean(month: int, key_: str) -> float | None:
        values = [m[month][key_] for m in by_year.values() if month in m and m[month][key_] is not None]
        return round(sum(values) / len(values), 2) if values else None

    monthly_ghi = [month_mean(m, "ghi") for m in range(1, 13)]
    complete_years = sorted(
        y for y, months in by_year.items()
        if len(months) == 12 and all(months[m]["ghi"] is not None for m in range(1, 13))
    )
    annual = round(sum(monthly_ghi), 1) if None not in monthly_ghi else None
    return {
        "period": f"{min(by_year)}-{max(by_year)}" if by_year else None,
        "annual_ghi_kwh_m2": annual,
        "daily_mean_ghi_kwh_m2": round(annual / 365.25, 2) if annual is not None else None,
        "monthly": {
            "month": list(range(1, 13)),
            "ghi_kwh_m2": monthly_ghi,
            "ghi_daily_mean_kwh_m2": [
                round(v / DAYS_IN_MONTH[i], 2) if v is not None else None for i, v in enumerate(monthly_ghi)
            ],
            "dni_kwh_m2": [month_mean(m, "dni") for m in range(1, 13)],
            "diffuse_fraction": [month_mean(m, "kd") for m in range(1, 13)],
        },
        "annual_by_year": {
            "year": complete_years,
            "ghi_kwh_m2": [round(sum(by_year[y][m]["ghi"] for m in range(1, 13)), 1) for y in complete_years],
        },
        "pvgis": _meteo_info(payload, from_cache),
    }


async def fetch_typical_day(client: httpx.AsyncClient, settings: Settings,
                            latitude: float, longitude: float, month: int) -> dict[str, Any]:
    """Average-day hourly horizontal irradiance for one month (PVGIS DRcalc, all months fetched once)."""
    params = {"lat": latitude, "lon": longitude, "month": 0, "angle": 0, "aspect": 0, "global": 1,
              "clearsky": 1, "usehorizon": 1, "outputformat": "json"}
    key = ("pvgis-dr", round(latitude, 4), round(longitude, 4))
    payload, from_cache = await cache.get_or_fetch(
        key, CLIMATE_CACHE_TTL_S, lambda: _climate_raw(client, settings, "DRcalc", params))

    rows = (payload.get("outputs") or {}).get("daily_profile")
    if not isinstance(rows, list) or not rows:
        raise UpstreamError(SOURCE, "PVGIS DRcalc response has no daily profile")
    selected = sorted(
        (r for r in rows if isinstance(r, dict) and r.get("month") == month and isinstance(r.get("time"), str)),
        key=lambda r: r["time"],
    )
    return {
        "month": month,
        "time_utc": [r["time"] for r in selected],
        "ghi_wm2": [_float(r.get("G(i)")) for r in selected],
        "direct_horizontal_wm2": [_float(r.get("Gb(i)")) for r in selected],
        "diffuse_horizontal_wm2": [_float(r.get("Gd(i)")) for r in selected],
        "clear_sky_ghi_wm2": [_float(r.get("Gcs(i)")) for r in selected],
        "pvgis": _meteo_info(payload, from_cache),
    }
