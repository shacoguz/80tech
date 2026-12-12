"""OpenStreetMap building and green-area data via the Overpass API.

- POST [out:json] queries; servers from settings.overpass_urls are tried in order, one attempt each,
  within settings.overpass_total_budget_s (no unbounded retries).
- Overpass sometimes answers HTTP 200 with an HTML error page ("runtime error: ... too busy"):
  this is treated as an error, never as "no buildings".
- A JSON "remark" with a runtime error means the result may be incomplete -> partial=True.
- Results are cached per (centre, fetched radius). A later request whose circle lies inside an
  already fetched circle reuses it (no new Overpass query). Identical concurrent requests share one
  in-flight query.

Data © OpenStreetMap contributors, ODbL 1.0.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import math
import os
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import httpx

from config import Settings
from services.cache import cache
from services.http_client import UpstreamError

SOURCE = "OpenStreetMap (Overpass API)"
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)"
QUERY_TIMEOUT_S = 25
QUERY_MAXSIZE_BYTES = 64 * 1024 * 1024
MAX_ELEMENTS = 5000  # hard cap on processed elements per area
FETCH_PADDING_M = 50.0
MAX_ROUNDS = 2  # passes over the server list
ROUND_BACKOFF_S = 2.0  # fetch a bit more so nearby clicks reuse the cached area
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_HTML_ERROR_RE = re.compile(r"<strong[^>]*>\s*Error\s*</strong>\s*:?\s*(.*?)</p>", re.S | re.I)

logger = logging.getLogger(__name__)
_region_index: list[tuple[float, float, float, tuple]] = []  # (lat, lon, radius_m, cache key)
_in_flight: dict[tuple, asyncio.Future] = {}
_REGION_INDEX_MAX = 256


def reset_state() -> None:
    """Test helper: forget region index and in-flight queries (cache is cleared separately)."""
    _region_index.clear()
    _in_flight.clear()


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def area_query(latitude: float, longitude: float, radius_m: float, timeout_s: int = QUERY_TIMEOUT_S) -> str:
    around = f"(around:{radius_m:.0f},{latitude:.6f},{longitude:.6f})"
    return (
        f"[out:json][timeout:{timeout_s}][maxsize:{QUERY_MAXSIZE_BYTES}];\n"
        f"(\n"
        f'  way["building"]{around};\n'
        f'  relation["building"]["type"="multipolygon"]{around};\n'
        f'  way["building:part"]{around};\n'
        f'  relation["building:part"]["type"="multipolygon"]{around};\n'
        f");\n"
        f"out body geom qt;"
    )


GREEN_TAGS = {
    "leisure": ("park", "garden"),
    "landuse": ("forest", "grass", "meadow", "recreation_ground",
                "farmland", "orchard", "vineyard", "greenhouse_horticulture", "plant_nursery"),
    "natural": ("wood", "grassland", "scrub"),
}


def green_query(latitude: float, longitude: float, radius_m: float, timeout_s: int = QUERY_TIMEOUT_S) -> str:
    """Recorded green / recreation / agricultural areas (ways + multipolygon relations). No single trees."""
    around = f"(around:{radius_m:.0f},{latitude:.6f},{longitude:.6f})"
    lines = []
    for key, values in GREEN_TAGS.items():
        regex = "^(" + "|".join(values) + ")$"
        lines.append(f'  way["{key}"~"{regex}"]{around};')
        lines.append(f'  relation["{key}"~"{regex}"]["type"="multipolygon"]{around};')
    return (f"[out:json][timeout:{timeout_s}][maxsize:{QUERY_MAXSIZE_BYTES}];\n(\n" + "\n".join(lines)
            + "\n);\nout body geom qt;")


# layer -> (query builder, memory-cache key prefix, disk sub-folder). Buildings keep the original layout.
LAYERS: dict[str, tuple[Callable[..., str], str, str]] = {
    "buildings": (area_query, "overpass-area", ""),
    "green": (green_query, "overpass-green", "green"),
}


def element_query(osm_type: str, osm_id: int) -> str:
    return f"[out:json][timeout:{QUERY_TIMEOUT_S}];\n{osm_type}({osm_id});\nout body geom;"


def _attempt_error(url: str, exc: UpstreamError) -> dict[str, Any]:
    return {"server": url, "code": exc.code, "message": exc.message, "details": exc.details,
            "upstream_status": exc.upstream_status}


async def _post_once(client: httpx.AsyncClient, settings: Settings, url: str, query: str,
                     timeout_s: float) -> dict[str, Any]:
    try:
        response = await client.post(
            url, data={"data": query}, timeout=timeout_s,
            headers={"User-Agent": settings.overpass_user_agent, "Accept": "application/json"},
        )
    except httpx.TimeoutException as exc:
        raise UpstreamError(SOURCE, "Overpass request timed out", status_code=504) from exc
    except httpx.HTTPError as exc:
        raise UpstreamError(SOURCE, f"Overpass is unreachable: {type(exc).__name__}") from exc

    if response.status_code == 429:
        raise UpstreamError(SOURCE, "Overpass rate limit exceeded", status_code=503,
                            code="upstream_rate_limited", upstream_status=429,
                            details={"retry_after_s": response.headers.get("retry-after")})
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        match = _HTML_ERROR_RE.search(response.text or "")
        message = html.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip() if match else None
        if not message:
            message = (response.text or "").strip().splitlines()[0][:200] if response.text else "empty body"
        lowered = message.lower()
        is_busy = ("timeout" in lowered or "too busy" in lowered or "capacity" in lowered
                   or response.status_code in (502, 503, 504))
        raise UpstreamError(
            SOURCE, "Overpass server busy or at capacity" if is_busy else "Overpass returned an error instead of JSON",
            status_code=504 if is_busy else 502, details=message, upstream_status=response.status_code,
        )
    if response.status_code >= 400:
        raise UpstreamError(SOURCE, f"Overpass HTTP {response.status_code}",
                            status_code=504 if response.status_code == 504 else 502,
                            details=payload.get("remark"), upstream_status=response.status_code)
    if not isinstance(payload.get("elements"), list):
        raise UpstreamError(SOURCE, "Overpass response has no elements list")
    return payload


async def run_query(client: httpx.AsyncClient, settings: Settings, query: str,
                    max_elements: int = MAX_ELEMENTS) -> dict[str, Any]:
    """Try configured servers in order within the total time budget.

    At most MAX_ROUNDS passes over the server list; between passes a short fixed back-off
    (the public instance asks clients to back off when it is at capacity). Never unbounded.
    """
    urls = [u for u in settings.overpass_urls if u] or ["https://overpass-api.de/api/interpreter"]
    deadline = time.monotonic() + settings.overpass_total_budget_s
    attempts: list[dict[str, Any]] = []
    last: UpstreamError | None = None
    for round_no in range(MAX_ROUNDS):
        if round_no:
            if deadline - time.monotonic() < ROUND_BACKOFF_S + 5:
                break
            await asyncio.sleep(ROUND_BACKOFF_S)
        for url in urls:
            remaining = deadline - time.monotonic()
            if remaining < 2:
                break
            try:
                payload = await _post_once(client, settings, url, query,
                                           min(settings.overpass_timeout_s, remaining))
            except UpstreamError as exc:
                attempts.append(_attempt_error(url, exc))
                last = exc
                if exc.upstream_status is not None and exc.upstream_status not in _RETRYABLE_STATUSES \
                        and exc.upstream_status != 200:
                    raise _final_error(last, attempts) from exc  # e.g. 400 bad query: retrying cannot help
                continue
            remark = payload.get("remark")
            elements = payload["elements"]
            partial = bool(remark and "error" in str(remark).lower())
            if partial and not elements:
                exc = UpstreamError(SOURCE, "Overpass query failed", status_code=504, details=remark)
                attempts.append(_attempt_error(url, exc))
                last = exc
                continue
            truncated = len(elements) > max_elements
            return {
                "elements": elements[:max_elements],
                "server": url,
                "osm_base_timestamp": (payload.get("osm3s") or {}).get("timestamp_osm_base"),
                "remark": remark,
                "partial": partial,
                "element_cap_reached": truncated,
                "failed_attempts": attempts,
                "retrieved_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()
                .replace("+00:00", "Z"),
            }
    if last is None:
        last = UpstreamError(SOURCE, "No Overpass server could be tried within the time budget", status_code=504)
    raise _final_error(last, attempts)


def _final_error(last: UpstreamError, attempts: list[dict[str, Any]]) -> UpstreamError:
    return UpstreamError(SOURCE, last.message, status_code=last.status_code, code=last.code,
                         details={"attempts": attempts}, upstream_status=last.upstream_status)


async def _coalesced(key: tuple, ttl_s: float, fetch: Callable[[], Awaitable[Any]]) -> tuple[Any, bool]:
    cached = cache.get(key)
    if cached is not None:
        return cached, True
    pending = _in_flight.get(key)
    if pending is not None:
        return await asyncio.shield(pending), True
    future: asyncio.Future = asyncio.get_running_loop().create_future()
    _in_flight[key] = future
    try:
        value = await fetch()
    except BaseException as exc:
        if not future.done():
            future.set_exception(exc)
            future.exception()  # mark retrieved: waiters re-raise it, nobody logs "never retrieved"
        raise
    else:
        cache.set(key, value, ttl_s)
        future.set_result(value)
        return value, False
    finally:
        _in_flight.pop(key, None)


# ---------------------------------------------------------------- persistent disk cache
# One JSON file per fetched circle: area_<lat>_<lon>_<radius>.json. Written atomically. Any disk
# problem is logged and ignored (the API then simply queries Overpass).

_DISK_NAME_RE = re.compile(r"^area_(-?\d+\.\d+)_(-?\d+\.\d+)_(\d+(?:\.\d+)?)\.json$")


def _layer_dir(settings: Settings, layer: str = "buildings") -> Path | None:
    if not settings.buildings_disk_cache_dir:
        return None
    sub = LAYERS[layer][2]
    return Path(settings.buildings_disk_cache_dir) / sub if sub else Path(settings.buildings_disk_cache_dir)


def _disk_path(settings: Settings, lat: float, lon: float, radius_m: float,
               layer: str = "buildings") -> Path | None:
    folder = _layer_dir(settings, layer)
    if folder is None:
        return None
    return folder / f"area_{lat:.5f}_{lon:.5f}_{radius_m:g}.json"


def save_area_to_disk(settings: Settings, lat: float, lon: float, radius_m: float, value: dict[str, Any],
                      layer: str = "buildings") -> None:
    path = _disk_path(settings, lat, lon, radius_m, layer)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"saved_at_unix": time.time(), "value": value}, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        logger.warning("Could not write building cache %s: %s", path, exc)


def _find_on_disk(settings: Settings, latitude: float, longitude: float, radius_m: float,
                  layer: str = "buildings"):
    """Smallest valid disk circle covering the requested circle -> (lat, lon, radius, value) or None."""
    folder = _layer_dir(settings, layer)
    if folder is None:
        return None
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    covering = []
    for name in names:
        match = _DISK_NAME_RE.match(name)
        if not match:
            continue
        lat, lon, r = (float(g) for g in match.groups())
        if haversine_m(latitude, longitude, lat, lon) + radius_m <= r:
            covering.append((r, lat, lon, folder / name))
    for r, lat, lon, path in sorted(covering):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring unreadable building cache %s: %s", path, exc)
            continue
        if time.time() - float(data.get("saved_at_unix", 0)) > settings.buildings_disk_cache_ttl_s:
            continue
        value = data.get("value")
        if isinstance(value, dict) and isinstance(value.get("elements"), list):
            return lat, lon, r, value
    return None


def _remember(settings: Settings, lat: float, lon: float, radius_m: float, key: tuple, value: dict) -> None:
    cache.set(key, value, settings.buildings_cache_ttl_s)
    _region_index.append((lat, lon, radius_m, key))
    del _region_index[:-_REGION_INDEX_MAX]


async def fetch_area(client: httpx.AsyncClient, settings: Settings, latitude: float, longitude: float,
                     radius_m: float, layer: str = "buildings") -> dict[str, Any]:
    """All building/building:part elements (layer="buildings") or green areas (layer="green") around a point.

    Order: memory (any cached circle covering the request) -> disk (persistent, e.g. pre-loaded pilot
    area) -> Overpass. Successful Overpass results are written to memory and disk.
    """
    query_fn, prefix, _ = LAYERS[layer]
    for lat, lon, fetched_r, key in reversed(_region_index):
        if key[0] == prefix and haversine_m(latitude, longitude, lat, lon) + radius_m <= fetched_r:
            cached = cache.get(key)
            if cached is not None:
                return {**cached, "from_cache": True, "cache_layer": "memory",
                        "fetched_center": [lat, lon], "fetched_radius_m": fetched_r}

    disk = await asyncio.to_thread(_find_on_disk, settings, latitude, longitude, radius_m, layer)
    if disk is not None:
        lat, lon, r, value = disk
        _remember(settings, lat, lon, r, (prefix, lat, lon, r), value)
        return {**value, "from_cache": True, "cache_layer": "disk", "fetched_center": [lat, lon],
                "fetched_radius_m": r}

    fetch_r = min(radius_m + FETCH_PADDING_M, settings.buildings_max_radius_m + FETCH_PADDING_M)
    lat_r, lon_r = round(latitude, 5), round(longitude, 5)
    key = (prefix, lat_r, lon_r, fetch_r)
    value, from_cache = await _coalesced(
        key, settings.buildings_cache_ttl_s,
        lambda: run_query(client, settings, query_fn(lat_r, lon_r, fetch_r)),
    )
    if not from_cache:
        _region_index.append((lat_r, lon_r, fetch_r, key))
        del _region_index[:-_REGION_INDEX_MAX]
        await asyncio.to_thread(save_area_to_disk, settings, lat_r, lon_r, fetch_r, value, layer)
    return {**value, "from_cache": from_cache, "cache_layer": "memory" if from_cache else None,
            "fetched_center": [lat_r, lon_r], "fetched_radius_m": fetch_r}


async def fetch_element(client: httpx.AsyncClient, settings: Settings, osm_type: str,
                        osm_id: int) -> dict[str, Any]:
    key = ("overpass-element", osm_type, osm_id)
    value, from_cache = await _coalesced(
        key, settings.buildings_cache_ttl_s, lambda: run_query(client, settings, element_query(osm_type, osm_id)))
    return {**value, "from_cache": from_cache}
