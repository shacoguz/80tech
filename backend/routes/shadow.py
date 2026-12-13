"""GET /api/shadow - estimated geometric building shade at a point (instant + one day, 15-min steps).

Uses the building service and the NOAA sun position directly (no HTTP self-calls, one building query per
request, then all time steps reuse the same geometry). The result is a SIMULATION: flat terrain,
extruded footprints, many heights estimated. Not a measurement, not a window/flat sunlight duration.
"""

from __future__ import annotations

from datetime import date as date_cls, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import (
    AnalysisPoint,
    ErrorResponse,
    Location,
    Meta,
    ShadowDataQuality,
    ShadowDetails,
    ShadowResponse,
    ShadowResult,
)
from services import buildings_service as bs
from services import overpass_service as ops
from services import shadow_service as ss
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["shadow"])

SOURCE = "OpenStreetMap (Overpass API) + NOAA solar position; EcoTwin geometric shadow model"

FIELD_SOURCES = {
    "sun_elevation_deg, sun_azimuth_deg, sunrise/sunset": "astronomical calculation (NOAA equations)",
    "blocking, is_shaded, sun_access_h, building_shade_h": "geometric simulation: sun ray vs OSM footprints "
                                                          "extruded to the height used",
    "height_m (blockers)": "height_m if recorded/derived from OSM, else estimated_height_m (see height_reliability)",
}
BASE_NOTES = [
    "SIMULATION: flat terrain and extruded building footprints. Trees, terrain slope, real roof shapes, "
    "balconies and buildings outside radius_m are not modelled.",
    "Many building heights are estimates or scenario assumptions (see height_reliability and "
    "details.data_quality); the shade result is only as good as these heights.",
    "sun_access_h is geometric (buildings only). It is NOT the cloud-dependent sunshine duration of "
    "/api/solar (Open-Meteo). Diffuse radiation still reaches shaded points; this endpoint does not change "
    "any radiation values.",
    "Night (sun below the horizon) is reported as night, never as building shade.",
    "No recorded building does not prove there is no obstacle (OSM coverage varies).",
    "This is not the exact sunlight duration of a specific flat or window.",
    "Times: local Europe/Istanbul (UTC+3) and UTC are both given.",
]


def _parse_moment(raw: str | None, tz) -> datetime | None:
    if raw is None:
        return None
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise UpstreamError("EcoTwin Backend", "datetime must be ISO 8601, e.g. 2026-06-21T12:00 or "
                            "2026-06-21T09:00:00Z", status_code=422, code="invalid_parameters") from exc
    return moment.replace(tzinfo=tz) if moment.tzinfo is None else moment


@router.get(
    "/shadow",
    response_model=ShadowResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
               503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="Estimated building shade at a point: instant and daily (15-minute steps)",
)
async def get_shadow(
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float, Query(ge=50, le=500, description="Buildings considered (max = building service)")]
    = 300.0,
    date: Annotated[date_cls | None, Query(description="Local date (Europe/Istanbul), default today")] = None,
    datetime_: Annotated[str | None, Query(
        alias="datetime", description="Instant to analyse, ISO 8601; without offset = local time. Default now")]
    = None,
    analysis_height_m: Annotated[float | None, Query(
        ge=0, le=500, description="Height above ground of the analysed point. Default: 0 m outside buildings, "
                                  "roof level (height used) inside a building")] = None,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> ShadowResponse:
    tz = ss.local_timezone()
    moment = _parse_moment(datetime_, tz) or datetime.now(tz)
    day = date or moment.astimezone(tz).date()

    area = await ops.fetch_area(client, settings, latitude, longitude, radius_m)  # errors -> 502/503/504
    result = bs.analyse(area["elements"], latitude, longitude, radius_m,
                        floor_height_m=settings.buildings_floor_height_m, floor_height_is_default=True,
                        default_levels=settings.buildings_default_levels)
    records = result["buildings"]
    selection = bs.select(records)
    selected = selection["selected"]
    notes = list(BASE_NOTES)

    # ---- analysis point and its own building ----------------------------------------
    own: list[dict] = [selected] if selected else []
    if selection["status"] == "multiple_matches":
        ids = {(c["osm_type"], c["osm_id"]) for c in selection["candidates"]}
        own = [r for r in records if (r["osm_type"], r["osm_id"]) in ids]
        notes.append("The point matches several building footprints; all of them were treated as the point's "
                     "own building. Select one via /api/buildings (osm_type, osm_id) for a precise answer.")
    own_height = max((ss.height_used(r)[0] or 0.0 for r in own), default=None)
    if analysis_height_m is not None:
        z0, basis = analysis_height_m, "user_input"
    elif own:
        z0, basis = own_height or 0.0, "roof_of_selected_building"
    else:
        z0, basis = 0.0, "ground"
    inside_volume = bool(own) and own_height is not None and z0 < own_height
    if inside_volume:
        notes.append(f"analysis_height_m ({z0:g} m) is below the roof of the building at this point "
                     f"({own_height:g} m): the result is NOT outdoor sunlight (facades and windows are not "
                     "modelled; the point's own building is ignored).")
    if basis == "roof_of_selected_building":
        notes.append(f"Point inside a building: analysed at its roof level ({z0:g} m, "
                     f"{ss.height_used(own[0])[1] if own else 'unknown'}); the building itself is not an obstacle.")

    exclude = {(r["osm_type"], r["osm_id"]) for r in own}
    obstacles, skipped = ss.build_obstacles([r for r in records if (r["osm_type"], r["osm_id"]) not in exclude],
                                            latitude, longitude, None)
    model = ss.ShadowModel(obstacles, z0, radius_m)
    instant = ss.instant(model, latitude, longitude, moment, tz)
    daily, timeline = ss.daily(model, latitude, longitude, day, tz)

    if instant["ray_exceeds_radius"] or daily["steps_ray_exceeds_radius"]:
        notes.append("At low sun angles shadows are longer than radius_m: buildings outside the radius "
                     "could shade the point but are not modelled (see ray_exceeds_radius).")

    # ---- data quality ----------------------------------------------------------------
    rel = [o["height_reliability"] for o in obstacles]
    partial = bool(area.get("partial") or area.get("element_cap_reached"))
    status = "no_recorded_buildings" if not records else ("partial_building_data" if partial else "ok")
    if status == "no_recorded_buildings":
        notes.append("No buildings are recorded in OSM within the radius: 'no shade' here means no MODELLED "
                     "obstacle, not that the place is free of obstacles.")
    quality = ShadowDataQuality(
        radius_m=radius_m,
        buildings_analyzed=len(obstacles),
        heights_recorded=rel.count("recorded"),
        heights_from_recorded_levels=rel.count("from_recorded_levels"),
        heights_estimated_from_neighbours=rel.count("estimated_from_neighbours"),
        heights_scenario_assumption=rel.count("scenario_assumption"),
        buildings_excluded=len(exclude) + skipped,
        invalid_geometries=len(result["invalid"]),
        overpass_status="partial" if partial else "ok",
        cache_layer=area.get("cache_layer"),
        from_cache=area["from_cache"],
        result_status=status,
    )

    own_summary = None
    if selected:
        h, src = ss.height_used(selected)
        own_summary = {"osm_type": selected["osm_type"], "osm_id": selected["osm_id"],
                       "height_used_m": h, "height_source": src, "height_reliability": ss.reliability(src),
                       "footprint_area_m2": selected["footprint_area_m2"]}

    return ShadowResponse(
        meta=Meta(source=SOURCE, is_mock=False, is_simulated=True),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        analysis_point=AnalysisPoint(
            latitude=latitude, longitude=longitude, analysis_height_m=z0, height_basis=basis,
            selection_status=selection["status"], selected_building=own_summary,
            inside_building_volume=inside_volume, excluded_self_building=bool(exclude),
        ),
        shadow=ShadowResult(instant=instant, daily=daily, timeline=timeline),
        details=ShadowDetails(
            data_quality=quality,
            method=("Ray from the analysis point towards the sun (NOAA azimuth/elevation) in a local azimuthal "
                    "equidistant projection; blocked when it enters a footprint polygon below the building top: "
                    "z0 + d·tan(elevation) < height. Shadow length = (height - z0) / tan(elevation), direction = "
                    "azimuth + 180°. Daily: 96 steps of 15 min, same building data."),
            field_sources=FIELD_SOURCES,
            notes=notes,
            attribution=[ops.ATTRIBUTION, "Sun position: NOAA Solar Calculator equations"],
        ),
    )
