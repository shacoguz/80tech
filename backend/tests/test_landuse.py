"""Offline tests for GET /api/land-use (Overpass mocked per layer; real Karabük disk cache if present)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest

from config import settings as base_settings
from services import overpass_service as ops
from tests.test_buildings import LAT, LON, client_for, member, offset, overpass, rect, way

CIRCLE_500 = math.pi * 500 ** 2


def area(osm_id, geometry, **tags):
    return {"type": "way", "id": osm_id, "geometry": geometry, "tags": tags}


def multipolygon(osm_id, members, **tags):
    return {"type": "relation", "id": osm_id, "members": members, "tags": {"type": "multipolygon", **tags}}


class Upstream:
    """Routes Overpass queries by layer. Each spec: elements list, Exception, or (status, body)."""

    def __init__(self, green=None, buildings=None):
        self.specs = {"green": green if green is not None else [], "buildings": buildings if buildings is not None else []}
        self.requests: list[tuple[str, httpx.Request]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        layer = "green" if "leisure" in request.content.decode() else "buildings"
        self.requests.append((layer, request))
        spec = self.specs[layer]
        if isinstance(spec, Exception):
            raise spec
        if isinstance(spec, tuple):
            return httpx.Response(spec[0], json=spec[1])
        return httpx.Response(200, json=overpass(spec))

    def count(self, layer):
        return sum(1 for name, _ in self.requests if name == layer)


def land_use(upstream, **params):
    settings_changes = params.pop("_settings", {})
    params = {"latitude": LAT, "longitude": LON, **params}
    return client_for(upstream, **settings_changes).get("/api/land-use", params=params)


# ------------------------------------------------------------------------- green areas


def test_known_area_and_ratio():
    park = area(10, rect(-50, -50, 50, 50), leisure="park", name="Test Parkı")
    body = land_use(Upstream(green=[park])).json()
    green = body["green_spaces"]
    assert set(body) == {"meta", "location", "green_spaces", "urban_density", "details"}
    assert body["meta"]["is_mock"] is False and body["meta"]["is_simulated"] is False
    assert green["status"] == "ok" and green["error"] is None
    assert green["analysis_area_m2"] == pytest.approx(CIRCLE_500, rel=1e-4)
    assert green["park_area_m2"] == pytest.approx(10_000, rel=0.005)
    assert green["green_area_m2"] == pytest.approx(10_000, rel=0.005)
    assert green["green_ratio"] == pytest.approx(10_000 / CIRCLE_500, rel=0.01)
    assert green["green_feature_count"] == 1 and green["nearest_park_distance_m"] == 0.0
    assert "features" in green and "geometry" not in green["features"][0]


def test_overlapping_green_areas_counted_once():
    park = area(10, rect(-50, -50, 50, 50), leisure="park")
    wood_in_park = area(11, rect(0, 0, 50, 50), natural="wood")
    grass_a = area(12, rect(100, 0, 200, 100), landuse="grass")
    grass_b = area(13, rect(150, 0, 250, 100), landuse="grass")  # half overlaps grass_a
    green = land_use(Upstream(green=[park, wood_in_park, grass_a, grass_b])).json()["green_spaces"]
    assert green["park_area_m2"] == pytest.approx(10_000, rel=0.005)
    assert green["forest_area_m2"] == pytest.approx(2_500, rel=0.005)
    assert green["categories"]["grass_meadow"]["area_m2"] == pytest.approx(15_000, rel=0.005)
    assert green["green_area_m2"] == pytest.approx(25_000, rel=0.005)            # not 10000 + 2500 + 20000
    assert green["category_overlap_m2"] == pytest.approx(2_500, rel=0.01)       # wood inside park
    assert green["meadow_and_other_green_m2"] == pytest.approx(15_000, rel=0.005)
    assert green["green_feature_count"] == 4


def test_geometry_outside_radius_is_clipped_and_ratio_capped():
    huge_forest = area(20, rect(-800, -800, 800, 800), landuse="forest")
    green = land_use(Upstream(green=[huge_forest]), radius_m=200).json()["green_spaces"]
    circle = math.pi * 200 ** 2
    assert green["forest_area_m2"] == pytest.approx(circle, rel=1e-3)
    assert green["green_ratio"] <= 1.0 and green["green_ratio"] == pytest.approx(1.0, abs=1e-3)
    feature = green["features"][0]
    assert feature["is_clipped"] is True and feature["total_area_m2"] == pytest.approx(1600 ** 2, rel=0.005)


def test_partially_outside_geometry():
    strip = area(21, rect(150, -10, 250, 10), landuse="meadow")  # x 150..250, circle r = 200
    green = land_use(Upstream(green=[strip]), radius_m=200).json()["green_spaces"]
    # exact clipped area: x from 150 to sqrt(200² - y²) for |y| <= 10, ≈ 20 * (199.92 - 150)
    assert green["green_area_m2"] == pytest.approx(20 * (math.sqrt(200 ** 2 - 33) - 150), rel=0.01)


def test_multipolygon_with_hole_and_two_outers():
    rel = multipolygon(30, [member("outer", rect(-50, -50, 50, 50), ref=1),
                            member("inner", rect(-10, -10, 10, 10), ref=2),
                            member("outer", rect(100, 100, 120, 120), ref=3)], leisure="park")
    green = land_use(Upstream(green=[rel])).json()["green_spaces"]
    assert green["park_area_m2"] == pytest.approx(10_000 - 400 + 400, rel=0.005)
    assert green["features"][0]["geometry_type"] == "MultiPolygon"
    assert green["nearest_park_distance_m"] == pytest.approx(10.0, abs=0.1)  # point sits in the hole


def test_park_distance_and_nearest_green():
    garden = area(40, rect(100, -10, 120, 10), leisure="garden")
    park = area(41, rect(200, -10, 250, 10), leisure="park", name="Uzak Park")
    green = land_use(Upstream(green=[park, garden])).json()["green_spaces"]
    assert green["nearest_green_distance_m"] == pytest.approx(100, abs=0.3)
    assert green["nearest_green"]["osm_id"] == 40
    assert green["nearest_park_distance_m"] == pytest.approx(200, abs=0.5)
    assert green["nearest_park"]["name"] == "Uzak Park"


def test_recreation_agriculture_and_trees_are_not_green():
    rec = area(50, rect(-50, -50, 50, 50), landuse="recreation_ground")
    farm = area(51, rect(100, 100, 200, 200), landuse="farmland")
    tree = {"type": "node", "id": 52, "lat": LAT, "lon": LON, "tags": {"natural": "tree"}}
    green = land_use(Upstream(green=[rec, farm, tree])).json()["green_spaces"]
    assert green["green_area_m2"] == 0 and green["green_feature_count"] == 0
    assert green["categories"]["recreation_ground"]["area_m2"] == pytest.approx(10_000, rel=0.005)
    assert green["categories"]["recreation_ground"]["counted_in_green_total"] is False
    assert green["categories"]["agricultural"]["area_m2"] == pytest.approx(10_000, rel=0.005)
    assert green["nearest_green_distance_m"] is None and green["nearest_park_distance_m"] is None


def test_include_geometry_returns_clipped_geojson():
    forest = area(60, rect(-800, -50, 800, 50), landuse="forest")
    green = land_use(Upstream(green=[forest]), include_geometry=True).json()["green_spaces"]
    geom = green["features"][0]["geometry"]
    assert geom["type"] == "Polygon"
    lons = [c[0] for c in geom["coordinates"][0]]
    assert max(lons) <= offset(501, 0)["lon"] and min(lons) >= offset(-501, 0)["lon"]


# ---------------------------------------------------------------------- urban density


def test_built_up_ratio_merges_and_clips_footprints():
    a = way(1, rect(-10, -5, 10, 5))                       # 200 m²
    b = way(2, rect(0, -5, 20, 5))                         # overlaps a by 100 m²
    edge = way(3, rect(95, -5, 105, 5))                    # half outside r = 100
    far = way(4, rect(300, 0, 310, 10))                    # outside the circle
    density = land_use(Upstream(buildings=[a, b, edge, far]), radius_m=100).json()["urban_density"]
    circle = math.pi * 100 ** 2
    assert density["building_count"] == 3
    assert density["built_up_area_m2"] == pytest.approx(300 + 50, rel=0.01)
    assert density["built_up_ratio"] == pytest.approx(350 / circle, rel=0.01)
    assert density["buildings_per_ha"] == pytest.approx(3 / (circle / 10_000), abs=0.01)
    assert density["classification"] == "suburban"  # 0.95 buildings/ha, 1.1 % coverage
    assert density["area_context_150m"]["radius_m"] == 100.0


def test_estimated_heights_are_used_and_labelled():
    recorded = way(1, rect(-10, -5, 10, 5), height="10")
    from_levels = way(2, rect(30, -5, 40, 5), building__levels="4")            # 12 m
    unknown = way(3, rect(-5, 60, 5, 70))                                     # estimated / assumed
    density = land_use(Upstream(buildings=[recorded, from_levels, unknown])).json()["urban_density"]
    dist = density["height_distribution"]
    assert dist["recorded"] == 1 and dist["from_recorded_levels"] == 1
    assert dist["estimated_from_neighbours"] + dist["scenario_assumption"] == 1 and dist["unknown"] == 0
    assert density["average_height_osm_only_m"] == pytest.approx(11.0)
    assert density["average_height_osm_only_count"] == 2
    assert density["average_height_m"] is not None and "1 of them estimated" in density["average_height_basis"]
    assert density["average_levels_recorded_count"] == 1


def test_empty_data_has_no_fake_averages():
    body = land_use(Upstream(green=[], buildings=[])).json()
    green, density = body["green_spaces"], body["urban_density"]
    assert green["status"] == "ok" and green["green_area_m2"] == 0 and green["nearest_green_distance_m"] is None
    assert density["building_count"] == 0 and density["built_up_ratio"] == 0
    assert density["average_height_m"] is None and density["average_levels"] is None
    assert density["average_height_basis"] is None


# --------------------------------------------------------------------- failures & cache


def test_green_failure_keeps_density_and_is_not_zero():
    upstream = Upstream(green=httpx.ConnectError("down"), buildings=[way(1, rect(-10, -5, 10, 5))])
    response = land_use(upstream)
    assert response.status_code == 200
    body = response.json()
    green = body["green_spaces"]
    assert green["status"] == "unavailable" and green["error"]["code"] == "upstream_error"
    assert green["green_area_m2"] is None and green["green_ratio"] is None
    assert body["urban_density"]["status"] == "ok" and body["urban_density"]["building_count"] == 1
    assert body["details"]["data_quality"]["green_spaces"]["status"] == "failed"
    assert any("unknown (not zero)" in n for n in body["details"]["notes"])


def test_building_failure_keeps_green():
    upstream = Upstream(green=[area(1, rect(-5, -5, 5, 5), leisure="garden")], buildings=(504, {"x": 1}))
    body = land_use(upstream).json()
    assert body["green_spaces"]["status"] == "ok"
    assert body["urban_density"]["status"] == "unavailable" and body["urban_density"]["building_count"] is None


def test_both_failing_returns_error():
    response = land_use(Upstream(green=httpx.ConnectError("x"), buildings=httpx.ConnectError("y")))
    assert response.status_code == 502 and response.json()["error"]["code"] == "upstream_error"


def test_partial_green_result_is_flagged():
    body = land_use(Upstream(green=(200, overpass([area(1, rect(-5, -5, 5, 5), leisure="park")],
                                                  remark="runtime error: Query timed out")))).json()
    assert body["green_spaces"]["status"] == "partial"
    assert body["details"]["data_quality"]["green_spaces"]["status"] == "partial"


def test_green_disk_cache_is_separate_from_buildings(tmp_path):
    from services.cache import cache
    upstream = Upstream(green=[area(1, rect(-50, -50, 50, 50), leisure="park")],
                        buildings=[way(2, rect(100, 0, 110, 10))])
    first = land_use(upstream, _settings={"buildings_disk_cache_dir": str(tmp_path)}).json()
    assert upstream.count("green") == 1 and upstream.count("buildings") == 1
    green_files = list((tmp_path / "green").glob("area_*.json"))
    building_files = list(tmp_path.glob("area_*.json"))
    assert len(green_files) == 1 and len(building_files) == 1
    assert "leisure" in json.dumps(json.loads(green_files[0].read_text(encoding="utf-8")))
    assert "leisure" not in building_files[0].read_text(encoding="utf-8")

    cache.clear()
    ops.reset_state()
    offline = Upstream(green=httpx.ConnectError("no"), buildings=httpx.ConnectError("no"))
    second = land_use(offline, _settings={"buildings_disk_cache_dir": str(tmp_path)}).json()
    assert offline.requests == []
    assert second["details"]["data_quality"]["green_spaces"]["cache_layer"] == "disk"
    assert second["details"]["data_quality"]["buildings"]["cache_layer"] == "disk"
    assert second["green_spaces"]["park_area_m2"] == first["green_spaces"]["park_area_m2"]


def test_memory_cache_reuses_both_layers():
    upstream = Upstream(green=[], buildings=[])
    land_use(upstream, radius_m=400)
    land_use(upstream, radius_m=300)  # inside the first circle
    assert upstream.count("green") == 1 and upstream.count("buildings") == 1


@pytest.mark.parametrize("params", [{"radius_m": 50}, {"radius_m": 501}, {"latitude": 95}])
def test_invalid_parameters(params):
    upstream = Upstream()
    response = land_use(upstream, **params)
    assert response.status_code == 422 and upstream.requests == []


# ------------------------------------------------------- real Karabük data (disk cache)

CACHE_DIR = Path(base_settings.buildings_disk_cache_dir or "")


def _karabuk_green_cached() -> bool:
    return bool(base_settings.buildings_disk_cache_dir) and ops._find_on_disk(
        base_settings, LAT, LON, 500, "green") is not None and ops._find_on_disk(base_settings, LAT, LON, 500) is not None


@pytest.mark.skipif(not _karabuk_green_cached(), reason="Karabük green/buildings pre-load not present")
def test_karabuk_from_disk_cache():
    building_file = CACHE_DIR / "area_41.20490_32.62770_3000.json"
    before = building_file.stat().st_mtime
    offline = Upstream(green=httpx.ConnectError("no"), buildings=httpx.ConnectError("no"))
    body = land_use(offline, _settings={"buildings_disk_cache_dir": str(CACHE_DIR)}).json()
    assert offline.requests == []
    assert building_file.stat().st_mtime == before
    green, density = body["green_spaces"], body["urban_density"]
    assert green["status"] == "ok" and 0 < green["green_ratio"] < 1
    assert density["status"] == "ok" and density["building_count"] > 100
    assert 0 < density["built_up_ratio"] < 1 and density["classification"] in ("urban", "suburban", "rural")
