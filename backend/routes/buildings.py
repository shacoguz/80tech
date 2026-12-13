"""GET /api/buildings - OSM building footprints and heights around a clicked point.

Selection uses a real point-in-polygon test (Shapely), never bounding boxes or address matching,
and never falls back to the nearest building. An OSM id from the map can select a building directly.
No shading, density or roof suitability is computed here.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import (
    Building,
    BuildingSelection,
    BuildingsDetails,
    BuildingsResponse,
    BuildingsSummary,
    ErrorResponse,
    HeightCounts,
    Location,
    Meta,
    OverpassInfo,
)
from services import buildings_service as bs
from services import overpass_service as ops
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["buildings"])

MAX_LIMIT = 500

FIELD_SOURCES = {
    "geometry, building_type, name, levels, roof.*, osm_tags": "OpenStreetMap (recorded by mappers)",
    "height.recorded_height_m": "OpenStreetMap height=* (recorded, not verified by EcoTwin)",
    "height.estimated_height_m": "estimate: building:levels x floor_height_m (+ roof:height if recorded); "
                                 "else estimated_levels x floor_height_m",
    "height.estimated_levels": "estimate: median OSM building:levels of similar nearby buildings, else "
                               "scenario default by type and area context (details.default_levels)",
    "details.area_context": "geometric calculation from recorded OSM footprints (density, coverage)",
    "footprint_area_m2, perimeter_m": "geometric calculation (geodesic, WGS84, pyproj)",
    "centroid, distance_*, bearing_*, footprint_long_axis_bearing_deg":
        "geometric calculation (local azimuthal equidistant projection, Shapely)",
    "details.selection": "point-in-polygon test (Shapely) or OSM id",
    "details.floor_height_m": "assumption (default or user-given), not data",
}
UNITS = {
    "*_m": "m", "*_m2": "m²", "*_deg": "° (0 = north, clockwise)", "levels": "floors above ground",
    "geometry.coordinates": "[longitude, latitude] WGS84 (RFC 7946)",
}
NOTES = [
    "OpenStreetMap is volunteer-mapped: coverage, accuracy and up-to-dateness vary by area. It is not a "
    "cadastre, title-deed or municipal survey.",
    "No recorded building does not prove that no building exists there.",
    "footprint_area_m2 is the ground footprint, not the roof surface area.",
    "footprint_long_axis_bearing_deg is geometry only; the real roof direction is only roof.direction_deg "
    "when recorded in OSM.",
    "height_m and levels come only from OSM data and stay null when OSM has neither height nor "
    "building:levels. For those buildings estimated_levels / estimated_height_m hold an ESTIMATE "
    "(is_estimated=true, height_source and assumptions say how). Terrain elevation (DEM) is not used.",
    "building:part elements are attached to their outline and never counted as separate buildings.",
    "Buildings with building=construction/proposed/demolished/destroyed/ruins are excluded and counted "
    "in summary.excluded_non_active.",
]
SELECTION_MESSAGES = {
    "inside": "The point lies inside exactly one building footprint.",
    "on_boundary": "The point lies on (within the tolerance of) one building outline.",
    "multiple_matches": "The point matches several overlapping or adjacent footprints; no building was "
                        "selected. Choose one from details.selection.candidates (osm_type + osm_id).",
    "outside_near_buildings": "The point is not inside any recorded building. The nearest building was NOT "
                              "selected automatically.",
    "no_buildings_recorded": "No building is recorded in OpenStreetMap within the radius.",
    "selected_by_osm_id": "The building was selected by OSM id.",
    "osm_id_not_found": "The given OSM id was not found (or has no usable geometry).",
    "osm_id_not_a_building": "The given OSM object is not an active building outline.",
}


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


@router.get(
    "/buildings",
    response_model=BuildingsResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse},
               503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="OSM building footprints, heights and the building at the clicked point",
)
async def get_buildings(
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float | None, Query(
        ge=10, le=500, description="Search radius around the point (default 150 m, max 500 m)")] = None,
    include_geometry: Annotated[bool, Query(description="Include GeoJSON geometries")] = True,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Max nearby buildings returned")] = 200,
    osm_type: Annotated[Literal["way", "relation"] | None, Query(
        description="Select a building by OSM id (from the map) instead of point-in-polygon")] = None,
    osm_id: Annotated[int | None, Query(gt=0, description="OSM id, used together with osm_type")] = None,
    floor_height_m: Annotated[float | None, Query(
        ge=2.0, le=6.0, description="Assumed height per level for estimates (default 3 m)")] = None,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> BuildingsResponse:
    if (osm_type is None) != (osm_id is None):
        raise UpstreamError("EcoTwin Backend", "osm_type and osm_id must be given together", status_code=422,
                            code="invalid_parameters")
    radius = radius_m or settings.buildings_default_radius_m
    floor_h = floor_height_m or settings.buildings_floor_height_m
    select_id = (osm_type, osm_id) if osm_type else None

    if select_id:
        area, by_id = await asyncio.gather(
            ops.fetch_area(client, settings, latitude, longitude, radius),
            ops.fetch_element(client, settings, osm_type, osm_id),
        )
        elements = area["elements"] + [e for e in by_id["elements"] if (e.get("type"), e.get("id")) == select_id]
    else:
        area = await ops.fetch_area(client, settings, latitude, longitude, radius)
        elements = area["elements"]

    result = bs.analyse(elements, latitude, longitude, radius, floor_height_m=floor_h,
                        floor_height_is_default=floor_height_m is None, select_id=select_id,
                        default_levels=settings.buildings_default_levels)
    records = result["buildings"]

    if select_id:
        selected = next((r for r in records if (r["osm_type"], r["osm_id"]) == select_id), None)
        raw = next((e for e in elements if (e.get("type"), e.get("id")) == select_id), None)
        if selected is not None:
            status = "selected_by_osm_id"
        elif raw is None or bs.classify(raw) == "building":
            status = "osm_id_not_found"
        else:
            status = "osm_id_not_a_building"
        point_sel = bs.select([r for r in records if selected is None or r is not selected])
        selection = {"status": status, "selected": selected, "candidates": [], "nearest": point_sel["nearest"]}
        method = "osm_id"
    else:
        selection = bs.select(records)
        method = "point_in_polygon"
    selected = selection["selected"]

    in_radius = [r for r in records if r["distance_to_boundary_m"] <= radius]
    nearby = [r for r in in_radius if r is not selected]
    truncated = len(nearby) > limit
    nearby = nearby[:limit]
    if not include_geometry:
        for r in ([selected] if selected else []) + nearby:
            r["geometry"] = None
            for part in r["parts"]:
                part["geometry"] = None

    heights = [r["height"] for r in in_radius]
    counts = HeightCounts(
        with_recorded_height=sum(h["recorded_height_m"] is not None for h in heights),
        with_levels=sum(r["levels"] is not None for r in in_radius),
        height_estimated_from_levels=sum(h["height_source"] == "estimated_from_levels" for h in heights),
        height_from_building_parts=sum(h["height_source"] == "osm_building_parts" for h in heights),
        height_unknown=sum(h["height_m"] is None for h in heights),  # no OSM height / levels / part heights
        height_estimated_from_nearby_levels=sum(h["height_source"] == "estimated_from_nearby_levels"
                                                for h in heights),
        height_assumed_default=sum(h["height_source"] == "assumed_default_levels" for h in heights),
    )
    valid, invalid = len(in_radius), len(result["invalid"])
    active = valid + invalid
    summary = BuildingsSummary(
        radius_m=radius,
        total_building_objects=active + sum(result["excluded"].values()),
        active_buildings=active,
        valid_geometry=valid,
        invalid_geometry=invalid,
        valid_geometry_ratio=_ratio(valid, active),
        excluded_non_active=result["excluded"],
        heights=counts,
        recorded_height_ratio=_ratio(counts.with_recorded_height, valid),
        levels_ratio=_ratio(counts.with_levels, valid),
        building_parts_total=result["parts_total"],
        building_parts_unattached=result["parts_unattached"],
        nearby_returned=len(nearby),
        nearby_truncated=truncated,
        nearest_building_distance_m=in_radius[0]["distance_to_boundary_m"] if in_radius else None,
    )

    notes = list(NOTES)
    if area.get("partial"):
        notes.append(f"Overpass reported a problem; results may be incomplete: {area.get('remark')}")
    if area.get("element_cap_reached"):
        notes.append(f"Overpass returned more than {ops.MAX_ELEMENTS} objects; only the first were processed.")
    if truncated:
        notes.append(f"nearby_buildings limited to {limit} closest buildings (summary counts include all).")
    if counts.height_unknown:
        notes.append(f"{counts.height_unknown} of {valid} buildings have no recorded height or levels "
                     "(height_m = null). Their estimated_levels / estimated_height_m are estimates "
                     f"({counts.height_estimated_from_nearby_levels} from neighbour medians, "
                     f"{counts.height_assumed_default} from scenario defaults), not measurements.")

    partial = bool(area.get("partial") or area.get("element_cap_reached"))
    return BuildingsResponse(
        meta=Meta(source=ops.SOURCE, is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        selected_building=Building(**selected) if selected else None,
        nearby_buildings=[Building(**r) for r in nearby],
        summary=summary,
        details=BuildingsDetails(
            area_context=result["context"],
            default_levels=settings.buildings_default_levels,
            selection=BuildingSelection(
                status=selection["status"], method=method, boundary_tolerance_m=bs.BOUNDARY_TOLERANCE_M,
                candidates=selection["candidates"], nearest_building=selection["nearest"],
                message=SELECTION_MESSAGES[selection["status"]],
            ),
            source=OverpassInfo(
                status="partial" if partial else "ok", source=ops.SOURCE, server=area["server"],
                osm_base_timestamp=area.get("osm_base_timestamp"), retrieved_at_utc=area.get("retrieved_at_utc"),
                from_cache=area["from_cache"], cache_layer=area.get("cache_layer"),
                fetched_center=area["fetched_center"],
                fetched_radius_m=area["fetched_radius_m"],
                remark=str(area["remark"]) if area.get("remark") else None,
                element_cap_reached=area.get("element_cap_reached", False),
                failed_attempts=area.get("failed_attempts", []),
            ),
            floor_height_m=floor_h,
            floor_height_source="default_assumption" if floor_height_m is None else "user_assumption",
            invalid_geometries=result["invalid"],
            field_sources=FIELD_SOURCES,
            units=UNITS,
            notes=notes,
            attribution=[ops.ATTRIBUTION],
        ),
    )
