"""Location context: OSM Nominatim reverse geocoding + Open-Meteo Elevation (Copernicus DEM).

Nominatim reverse - https://nominatim.org/release-docs/latest/api/Reverse/
- Returns the *closest suitable OSM object*, not an exact address of the coordinate.
  The returned object may be a road, POI, or area near the point; it is never treated
  as a confirmed building match.
- Usage policy (https://operations.osmfoundation.org/policies/nominatim/): absolute max
  1 request/second for the whole application, identifying User-Agent, cache results,
  no systematic/grid queries, attribution "© OpenStreetMap contributors" (ODbL 1.0).
- Turkish address keys seen live: province (il), town/city (ilçe), suburb (mahalle),
  quarter, village/hamlet (köy/yayla), road, ISO3166-2-lvl4 (TR-78).
- Excluded on purpose: postcode, house number, flat/door numbers.

Open-Meteo Elevation - https://open-meteo.com/en/docs/elevation-api
- Copernicus DEM 2021 release GLO-90, 90 m resolution; attribution to Copernicus required.
- Copernicus DEM is a surface model (DSM, from TanDEM-X); heights refer to the EGM2008
  geoid (Copernicus DEM product documentation; not restated on the Open-Meteo page).
- Ground/surface elevation, NOT building height. One value cannot give slope or aspect.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from config import Settings
from services.air_quality_service import haversine_km
from services.cache import cache
from services.http_client import UpstreamError, get_json
from services.rate_limit import RateLimitExceeded, nominatim_limiter

NOMINATIM_SOURCE = "OpenStreetMap Nominatim"
NOMINATIM_LICENCE = "Data © OpenStreetMap contributors, ODbL 1.0. https://osm.org/copyright"
ELEVATION_SOURCE = "Open-Meteo Elevation"
DEM_NAME = "Copernicus DEM GLO-90 (2021 release)"
DEM_RESOLUTION = "90 m"
DEM_ATTRIBUTION = (
    "Copernicus DEM GLO-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
    "provided under COPERNICUS by the European Union and ESA; via Open-Meteo (CC BY 4.0)"
)

NOMINATIM_CACHE_TTL_S = 24 * 3600
ELEVATION_CACHE_TTL_S = 30 * 24 * 3600  # static DEM

# Preferred OSM address keys per field, first match wins. The key actually used is reported.
ADDRESS_KEYS = {
    "province": ("province", "state"),
    "district": ("town", "county", "city_district", "municipality", "city"),
    "neighbourhood": ("suburb", "neighbourhood", "village", "quarter", "hamlet", "isolated_dwelling"),
    "road": ("road", "pedestrian", "footway", "path", "track"),
    "building_name": ("building",),
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _pick(address: dict[str, Any], keys: tuple[str, ...]) -> tuple[str | None, str | None]:
    for key in keys:
        value = _text(address.get(key))
        if value:
            return value, key
    return None, None


# ------------------------------------------------------------------------ Nominatim


def _status_from_error(exc: UpstreamError) -> str:
    return {
        "upstream_rate_limited": "rate_limited",
        "upstream_unauthorized": "blocked",
        "upstream_timeout": "timeout",
    }.get(exc.code, "error")


def address_block(status: str, message: str | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "source": NOMINATIM_SOURCE,
        "data_type": "reverse_geocoded_nearest_osm_object",
        "values": {key: None for key in ("province", "district", "neighbourhood", "road",
                                         "building_name", "region", "country", "country_code",
                                         "iso3166_2")},
        "address_keys": {},
        "matched_object": None,
        "retrieved_at_utc": None,
        "from_cache": False,
        "licence": NOMINATIM_LICENCE,
        "message": message,
    }


def parse_nominatim(payload: dict[str, Any], latitude: float, longitude: float) -> dict[str, Any]:
    if payload.get("error"):
        return address_block("not_found", f"Nominatim: {payload.get('error')}")

    address = payload.get("address") if isinstance(payload.get("address"), dict) else {}
    values: dict[str, Any] = {}
    used_keys: dict[str, str] = {}
    for field, keys in ADDRESS_KEYS.items():
        values[field], key = _pick(address, keys)
        if key:
            used_keys[field] = key

    category, osm_kind = _text(payload.get("category")), _text(payload.get("type"))
    name = _text(payload.get("name"))
    # The matched object itself may be the road or the building (then it has no address key for itself).
    if values["road"] is None and category == "highway" and name:
        values["road"], used_keys["road"] = name, "matched_object.name (highway)"
    if values["building_name"] is None and category == "building" and name:
        values["building_name"], used_keys["building_name"] = name, "matched_object.name (building)"

    values["region"] = _text(address.get("region"))
    values["country"] = _text(address.get("country"))
    code = _text(address.get("country_code"))
    values["country_code"] = code.upper() if code else None
    values["iso3166_2"] = _text(address.get("ISO3166-2-lvl4"))

    obj_lat, obj_lon = _float(payload.get("lat")), _float(payload.get("lon"))
    bbox_raw = payload.get("boundingbox")
    bbox = [_float(v) for v in bbox_raw] if isinstance(bbox_raw, list) and len(bbox_raw) == 4 else None
    in_bbox = None
    if bbox and None not in bbox:
        south, north, west, east = bbox
        in_bbox = south <= latitude <= north and west <= longitude <= east
    distance_m = (
        round(haversine_km(latitude, longitude, obj_lat, obj_lon) * 1000, 1)
        if obj_lat is not None and obj_lon is not None else None
    )

    block = address_block("ok")
    block.update(
        values=values,
        address_keys=used_keys,
        matched_object={
            "osm_type": _text(payload.get("osm_type")),
            "osm_id": payload.get("osm_id") if isinstance(payload.get("osm_id"), int) else None,
            "category": category,
            "type": osm_kind,
            "addresstype": _text(payload.get("addresstype")),
            "name": name,
            "place_rank": payload.get("place_rank") if isinstance(payload.get("place_rank"), int) else None,
            "latitude": obj_lat,
            "longitude": obj_lon,
            "bounding_box": bbox,
            "distance_m": distance_m,
            "request_point_in_bounding_box": in_bbox,
            "is_building": category == "building" or "building" in address,
        },
        licence=_text(payload.get("licence")) or NOMINATIM_LICENCE,
    )
    return block


async def fetch_address(
    client: httpx.AsyncClient, settings: Settings, latitude: float, longitude: float
) -> dict[str, Any]:
    """Reverse geocode one coordinate. Never raises: failures become a status."""
    key = ("nominatim", round(latitude, 5), round(longitude, 5))
    cached = cache.get(key)
    if cached is not None:
        return {**cached, "from_cache": True}

    try:
        await nominatim_limiter.wait_turn(settings.nominatim_min_interval_s, settings.nominatim_max_wait_s)
    except RateLimitExceeded as exc:
        return address_block(
            "rate_limited",
            f"Local Nominatim limit (1 request/s for the whole app): queue too long ({exc.wait_s:.1f} s). Retry later.",
        )

    cached = cache.get(key)  # a concurrent request for the same point may have filled it meanwhile
    if cached is not None:
        return {**cached, "from_cache": True}

    params: dict[str, Any] = {
        "lat": latitude,
        "lon": longitude,
        "format": "jsonv2",
        "zoom": 18,
        "addressdetails": 1,
        "accept-language": "tr",
    }
    if settings.nominatim_email:
        params["email"] = settings.nominatim_email
    try:
        payload = await get_json(
            client, NOMINATIM_SOURCE, f"{settings.nominatim_base_url.rstrip('/')}/reverse", params,
            headers={"User-Agent": settings.nominatim_user_agent},
        )
    except UpstreamError as exc:
        detail = f" ({exc.details})" if exc.details else ""
        return address_block(_status_from_error(exc), f"{exc.message}{detail}")

    block = parse_nominatim(payload, latitude, longitude)
    block["retrieved_at_utc"] = _utc_now_iso()
    if block["status"] in ("ok", "not_found"):
        cache.set(key, block, NOMINATIM_CACHE_TTL_S)
    return block


# ------------------------------------------------------------------------ Elevation


def elevation_block(status: str, message: str | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "source": ELEVATION_SOURCE,
        "data_type": "digital_elevation_model",
        "elevation_m": None,
        "dem": DEM_NAME,
        "resolution": DEM_RESOLUTION,
        "surface_type": "DSM (surface model: may include buildings and vegetation)",
        "vertical_reference": "EGM2008 geoid (Copernicus DEM specification)",
        "retrieved_at_utc": None,
        "from_cache": False,
        "attribution": DEM_ATTRIBUTION,
        "message": message,
    }


async def fetch_elevation(
    client: httpx.AsyncClient, settings: Settings, latitude: float, longitude: float
) -> dict[str, Any]:
    """Elevation of one coordinate from the DEM. Never raises: failures become a status."""
    key = ("elevation", round(latitude, 5), round(longitude, 5))
    cached = cache.get(key)
    if cached is not None:
        return {**cached, "from_cache": True}
    try:
        payload = await get_json(
            client, ELEVATION_SOURCE, settings.open_meteo_elevation_url,
            {"latitude": latitude, "longitude": longitude},
        )
    except UpstreamError as exc:
        detail = f" ({exc.details})" if exc.details else ""
        return elevation_block(_status_from_error(exc), f"{exc.message}{detail}")

    values = payload.get("elevation")
    value = _float(values[0]) if isinstance(values, list) and values else None
    if value is None:
        return elevation_block("unavailable", "Open-Meteo Elevation returned no value")

    block = elevation_block("ok")
    block.update(elevation_m=value, retrieved_at_utc=_utc_now_iso())
    cache.set(key, block, ELEVATION_CACHE_TTL_S)
    return block


# ------------------------------------------------------------------- Forward search

SEARCH_CACHE_TTL_S = 24 * 3600


def _parse_search_feature(feature: dict[str, Any]) -> dict[str, Any] | None:
    geometry = feature.get("geometry") if isinstance(feature.get("geometry"), dict) else {}
    coords = geometry.get("coordinates")
    if geometry.get("type") != "Point" or not isinstance(coords, list) or len(coords) < 2:
        return None
    lon, lat = _float(coords[0]), _float(coords[1])
    if lat is None or lon is None:
        return None
    props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
    address = props.get("address") if isinstance(props.get("address"), dict) else {}
    fields = {field: _pick(address, keys)[0] for field, keys in ADDRESS_KEYS.items() if field != "building_name"}
    bbox_raw = feature.get("bbox")
    bbox = [_float(v) for v in bbox_raw] if isinstance(bbox_raw, list) and len(bbox_raw) == 4 else None
    return {
        "name": _text(props.get("name")),
        "display_name": _text(props.get("display_name")),
        "latitude": lat,
        "longitude": lon,
        "category": _text(props.get("category")),
        "type": _text(props.get("type")),
        "addresstype": _text(props.get("addresstype")),
        "address": {**fields, "country": _text(address.get("country")),
                    "country_code": (_text(address.get("country_code")) or "").upper() or None},
        # GeoJSON bbox order: [west, south, east, north]
        "bounding_box": bbox if bbox and None not in bbox else None,
    }


async def search_places(
    client: httpx.AsyncClient, settings: Settings, query: str, limit: int, country_codes: str | None
) -> dict[str, Any]:
    """Forward geocoding (place name -> coordinates) via Nominatim /search.

    Same app-wide 1 request/s limiter and identifying User-Agent as reverse geocoding; results are cached.
    Nominatim policy forbids search-as-you-type autocomplete: the frontend calls this only on submit.
    Raises UpstreamError on provider failure (no invented results).
    """
    normalized = " ".join(query.split())
    key = ("nominatim-search", normalized.casefold(), limit, country_codes or "")
    cached = cache.get(key)
    if cached is not None:
        return {**cached, "from_cache": True}

    try:
        await nominatim_limiter.wait_turn(settings.nominatim_min_interval_s, settings.nominatim_max_wait_s)
    except RateLimitExceeded as exc:
        raise UpstreamError(NOMINATIM_SOURCE, "Too many search requests; please retry shortly",
                            status_code=503, code="upstream_rate_limited",
                            details={"retry_after_s": round(exc.wait_s, 1)}) from exc

    params: dict[str, Any] = {
        "q": normalized,
        "format": "geojson",
        "addressdetails": 1,
        "limit": limit,
        "accept-language": "tr",
    }
    if country_codes:
        params["countrycodes"] = country_codes
    if settings.nominatim_email:
        params["email"] = settings.nominatim_email
    payload = await get_json(
        client, NOMINATIM_SOURCE, f"{settings.nominatim_base_url.rstrip('/')}/search", params,
        headers={"User-Agent": settings.nominatim_user_agent},
    )
    features = payload.get("features") if isinstance(payload.get("features"), list) else []
    results = [r for r in (_parse_search_feature(f) for f in features if isinstance(f, dict)) if r]
    block = {
        "results": results,
        "retrieved_at_utc": _utc_now_iso(),
        "from_cache": False,
        "licence": _text(payload.get("licence")) or NOMINATIM_LICENCE,
    }
    cache.set(key, block, SEARCH_CACHE_TTL_S)
    return block
