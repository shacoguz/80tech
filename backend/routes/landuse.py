"""GET /api/land-use - OSM-recorded green areas and building density around a point.

Two independent Overpass layers (green areas, buildings), each with its own memory/disk cache. If one
fails, the other is still returned and the failed block is marked "unavailable" (never shown as zero).
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import ErrorResponse, LandUseDetails, LandUseResponse, Location, Meta
from services import buildings_service as bs
from services import landuse_service as ls
from services import overpass_service as ops
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["land-use"])

DEFAULT_RADIUS_M = 500.0
SOURCE = "OpenStreetMap (Overpass API); EcoTwin geometric analysis"
UNITS = {"*_m2": "square metres (local AEQD projection)", "*_m": "metres", "*_ratio": "0-1",
         "*_percent": "0-100", "buildings_per_ha": "buildings per hectare", "average_height_m": "metres"}
NOTES = [
    "green_ratio is the share of the circle covered by OSM-RECORDED green polygons (park, garden, forest/wood, "
    "grass/meadow/grassland, scrub). It is not a satellite vegetation (NDVI) measurement; unmapped green "
    "areas are missing, and parks also contain paths and paved areas.",
    "recreation_ground and agricultural land (farmland, orchard, vineyard, greenhouse, nursery) are reported "
    "separately and are not counted as green area. Single trees are not used.",
    "Geometries are clipped to the analysis circle; overlaps are merged so no area is counted twice.",
    "Building density counts OSM buildings intersecting the circle; footprints are merged and clipped. "
    "Missing OSM buildings make an area look less built-up.",
    "average_height_m mixes recorded and estimated heights (height_m, else estimated_height_m); see "
    "height_distribution and average_height_osm_only_m.",
    "urban_density.classification uses the analysis radius; urban_density.area_context_150m is the separate "
    "150 m context used for building-height estimation. Do not mix them.",
    "nearest_*_distance_m are straight-line distances to the polygon edge (0 = inside), searched within "
    "nearest_search_radius_m; null means none recorded within that radius, not none at all.",
]


def _unavailable(exc: UpstreamError) -> dict[str, Any]:
    return {"status": "unavailable", "error": {"code": exc.code, "message": exc.message, "source": exc.source}}


def _search_radius(area: dict[str, Any], latitude: float, longitude: float) -> float:
    lat, lon = area["fetched_center"]
    return max(0.0, area["fetched_radius_m"] - ops.haversine_m(latitude, longitude, lat, lon))


def _layer_quality(area: dict[str, Any] | None, exc: UpstreamError | None) -> dict[str, Any]:
    if exc is not None:
        return {"status": "failed", "error_code": exc.code, "from_cache": False, "cache_layer": None}
    partial = bool(area.get("partial") or area.get("element_cap_reached"))
    return {"status": "partial" if partial else "ok", "from_cache": area["from_cache"],
            "cache_layer": area.get("cache_layer"), "server": area.get("server"),
            "osm_base_timestamp": area.get("osm_base_timestamp"), "elements": len(area["elements"]),
            "remark": area.get("remark")}


@router.get(
    "/land-use",
    response_model=LandUseResponse,
    response_model_exclude_none=False,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
               503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="OSM-recorded green areas and building density within a radius",
)
async def get_land_use(
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float, Query(ge=100, le=500, description="Analysis radius in metres")] = DEFAULT_RADIUS_M,
    include_geometry: Annotated[bool, Query(description="Green-area GeoJSON (clipped to the circle)")] = False,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> LandUseResponse:
    green_res, build_res = await asyncio.gather(
        ops.fetch_area(client, settings, latitude, longitude, radius_m, layer="green"),
        ops.fetch_area(client, settings, latitude, longitude, radius_m, layer="buildings"),
        return_exceptions=True,
    )
    for res in (green_res, build_res):
        if isinstance(res, BaseException) and not isinstance(res, UpstreamError):
            raise res
    green_err = green_res if isinstance(green_res, UpstreamError) else None
    build_err = build_res if isinstance(build_res, UpstreamError) else None
    if green_err and build_err:
        raise build_err

    notes = list(NOTES)
    if green_err:
        green = _unavailable(green_err)
        notes.append("Green-area query failed: green values are unknown (not zero).")
    else:
        green = ls.analyse_green(green_res["elements"], latitude, longitude, radius_m,
                                 search_radius_m=_search_radius(green_res, latitude, longitude),
                                 include_geometry=include_geometry)
        partial = green_res.get("partial") or green_res.get("element_cap_reached")
        green = {"status": "partial" if partial else "ok", "error": None, **green}
        if partial:
            notes.append("Green-area data is incomplete (Overpass partial result): values are lower bounds.")

    if build_err:
        density = _unavailable(build_err)
        notes.append("Building query failed: density values are unknown (not zero).")
    else:
        result = bs.analyse(build_res["elements"], latitude, longitude, radius_m,
                            floor_height_m=settings.buildings_floor_height_m, floor_height_is_default=True,
                            default_levels=settings.buildings_default_levels)
        partial = build_res.get("partial") or build_res.get("element_cap_reached")
        density = {"status": "partial" if partial else "ok", "error": None,
                   **ls.analyse_density(result["buildings"], latitude, longitude, radius_m),
                   "area_context_150m": result["context"], "invalid_geometries": len(result["invalid"])}
        if partial:
            notes.append("Building data is incomplete (Overpass partial result): density values are lower bounds.")

    return LandUseResponse(
        meta=Meta(source=SOURCE, is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        green_spaces=green,
        urban_density=density,
        details=LandUseDetails(
            data_quality={"green_spaces": _layer_quality(None if green_err else green_res, green_err),
                          "buildings": _layer_quality(None if build_err else build_res, build_err),
                          "invalid_green_geometries": len(green.get("invalid_geometries", []))},
            units=UNITS,
            field_sources={
                "green_spaces": "OSM tags leisure=park|garden, landuse=forest|grass|meadow|recreation_ground|"
                                "farmland|orchard|vineyard|greenhouse_horticulture|plant_nursery, "
                                "natural=wood|grassland|scrub (ways and multipolygon relations)",
                "urban_density": "OSM building footprints (/api/buildings data) and its height estimates",
            },
            method=("Local azimuthal equidistant projection centred on the point; clip to circle; union per "
                    "category and in total; ratio = area / circle area."),
            notes=notes,
            attribution=[ops.ATTRIBUTION],
        ),
    )
