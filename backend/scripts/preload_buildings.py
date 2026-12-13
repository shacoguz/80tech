"""Pre-load OSM buildings of a pilot area into the persistent disk cache (one Overpass query).

Afterwards every /api/buildings click inside the circle is answered locally in milliseconds;
clicks elsewhere in Turkey still query Overpass as usual.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts\\preload_buildings.py                      # Karabük centre, 3000 m
    .venv\\Scripts\\python.exe scripts\\preload_buildings.py 41.2508 32.6942 2000 # Safranbolu
    .venv\\Scripts\\python.exe scripts\\preload_buildings.py --layer green         # green areas (separate files)
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import settings  # noqa: E402
from services import overpass_service as ops  # noqa: E402
from services.http_client import UpstreamError, create_http_client  # noqa: E402

MAX_PRELOAD_RADIUS_M = 5000
PRELOAD_QUERY_TIMEOUT_S = 120


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("latitude", nargs="?", type=float, default=41.2049)
    parser.add_argument("longitude", nargs="?", type=float, default=32.6277)
    parser.add_argument("radius_m", nargs="?", type=float, default=3000.0)
    parser.add_argument("--layer", choices=sorted(ops.LAYERS), default="buildings")
    args = parser.parse_args()
    if not (35.5 <= args.latitude <= 42.5 and 25.5 <= args.longitude <= 45.0):
        parser.error("coordinates outside Turkey")
    if not (100 <= args.radius_m <= MAX_PRELOAD_RADIUS_M):
        parser.error(f"radius_m must be 100-{MAX_PRELOAD_RADIUS_M}")
    if not settings.buildings_disk_cache_dir:
        parser.error("BUILDINGS_DISK_CACHE_DIR is empty (disk cache disabled)")

    lat, lon = round(args.latitude, 5), round(args.longitude, 5)
    long_running = replace(settings, overpass_timeout_s=PRELOAD_QUERY_TIMEOUT_S + 30,
                           overpass_total_budget_s=3 * (PRELOAD_QUERY_TIMEOUT_S + 30))
    client = create_http_client(settings.http_timeout_s)
    started = time.monotonic()
    try:
        value = await ops.run_query(client, long_running,
                                    ops.LAYERS[args.layer][0](lat, lon, args.radius_m, PRELOAD_QUERY_TIMEOUT_S),
                                    max_elements=200_000)
    except UpstreamError as exc:
        print(f"Overpass failed: {exc.message} {exc.details}")
        return 1
    finally:
        await client.aclose()
    if value["partial"] or value["element_cap_reached"]:
        print(f"Incomplete result ({value['remark']}); not saved.")
        return 1
    ops.save_area_to_disk(settings, lat, lon, args.radius_m, value, args.layer)
    path = ops._disk_path(settings, lat, lon, args.radius_m, args.layer)
    print(f"Saved {len(value['elements'])} OSM elements from {value['server']} "
          f"(OSM data {value['osm_base_timestamp']}) in {time.monotonic() - started:.1f} s -> {path} "
          f"({path.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
