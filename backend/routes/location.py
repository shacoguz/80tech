"""GET /api/location - reverse geocoded place context (Nominatim) + terrain elevation (DEM).

Called only on demand (e.g. when the user selects a point); /api/environment and
/api/air-quality never call Nominatim.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Query

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import (
    AddressInfo,
    AddressValues,
    ElevationInfo,
    ErrorResponse,
    Location,
    LocationDetails,
    LocationResponse,
    Meta,
    Terrain,
)
from services import location_service as loc
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["location"])

ADDRESS_FIELDS = ("province", "district", "neighbourhood", "road", "building_name",
                  "region", "country", "country_code", "iso3166_2")
HARD_FAILURES = {"rate_limited", "blocked", "timeout", "error"}


@router.get(
    "/location",
    response_model=LocationResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
    summary="Administrative context (nearest OSM object) and terrain elevation for a coordinate",
)
async def get_location(
    latitude: Latitude,
    longitude: Longitude,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> LocationResponse:
    address, elevation = await asyncio.gather(
        loc.fetch_address(client, settings, latitude, longitude),
        loc.fetch_elevation(client, settings, latitude, longitude),
    )

    if address["status"] in HARD_FAILURES and elevation["status"] in HARD_FAILURES:
        raise UpstreamError(
            "EcoTwin Backend",
            "Both location providers failed",
            details={"address": address["message"], "elevation": elevation["message"]},
        )

    values = address["values"]
    field_status: dict[str, str] = {}
    field_sources: dict[str, str] = {}
    for field in ADDRESS_FIELDS:
        field_status[f"address.{field}"] = "ok" if values.get(field) is not None else "unavailable"
        field_sources[f"address.{field}"] = f"{loc.NOMINATIM_SOURCE} - OSM data, nearest object"
    field_status["terrain.elevation_m"] = "ok" if elevation["elevation_m"] is not None else "unavailable"
    field_sources["terrain.elevation_m"] = f"{loc.ELEVATION_SOURCE} - {loc.DEM_NAME}, {loc.DEM_RESOLUTION}"
    field_sources["details.address.matched_object.distance_m"] = "geometric calculation (haversine)"

    notes = [
        "address.* comes from the closest suitable OSM object found by Nominatim, not from an exact "
        "address lookup; see details.address.matched_object (distance_m, request_point_in_bounding_box). "
        "It is not a confirmed building match.",
        "building_name is set only when OSM explicitly names a building; most points have none.",
        "Postcode, house and flat numbers are intentionally not returned.",
        f"terrain.elevation_m is the {loc.DEM_NAME} value ({loc.DEM_RESOLUTION} grid, surface model) at the "
        "point: ground/surface height above the geoid, not building height. It differs in purpose from "
        "details.model_grid.elevation_m in /api/environment (weather model grid cell).",
        "Slope and aspect cannot be derived from a single elevation value and are not provided.",
        "location.latitude/longitude echo the request; their decimal precision does not imply data "
        "resolution (DEM 90 m; address = nearest OSM object).",
    ]

    sources = []
    if address["status"] in ("ok", "not_found"):
        sources.append(loc.NOMINATIM_SOURCE)
    if elevation["status"] == "ok":
        sources.append(f"{loc.ELEVATION_SOURCE} (Copernicus DEM)")

    return LocationResponse(
        meta=Meta(source=" + ".join(sources) or "none", is_mock=False, is_simulated=False),
        location=Location(id=None, name=None, latitude=latitude, longitude=longitude),
        address=AddressValues(**values),
        terrain=Terrain(elevation_m=elevation["elevation_m"]),
        details=LocationDetails(
            address=AddressInfo(**{k: v for k, v in address.items() if k != "values"}),
            elevation=ElevationInfo(**{k: v for k, v in elevation.items() if k != "elevation_m"}),
            field_status=field_status,
            field_sources=field_sources,
            units={"elevation_m": "m (above EGM2008 geoid)", "distance_m": "m"},
            notes=notes,
        ),
    )


@router.get(
    "/geocode",
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    summary="Search a place (province, district, neighbourhood, address) and get its coordinates",
)
async def geocode(
    q: Annotated[str, Query(min_length=2, max_length=200, description="Free-text place query")],
    limit: Annotated[int, Query(ge=1, le=10)] = 6,
    country_codes: Annotated[
        str | None, Query(pattern=r"^[a-zA-Z]{2}(,[a-zA-Z]{2})*$", description="Optional ISO 3166-1 filter, e.g. tr")
    ] = None,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    block = await loc.search_places(client, settings, q, limit, country_codes.lower() if country_codes else None)
    return {
        "meta": Meta(source=loc.NOMINATIM_SOURCE, is_mock=False, is_simulated=False).model_dump(),
        "query": " ".join(q.split()),
        "results": block["results"],
        "details": {
            "count": len(block["results"]),
            "from_cache": block["from_cache"],
            "retrieved_at_utc": block["retrieved_at_utc"],
            "licence": block["licence"],
            "notes": [
                "Coordinates are the OSM object's representative point (not a surveyed address).",
                "Call on explicit user submit only: Nominatim policy forbids search-as-you-type autocomplete.",
            ],
        },
    }
