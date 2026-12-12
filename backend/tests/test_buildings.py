"""Offline tests for GET /api/buildings (Overpass mocked; element shapes as returned by `out body geom`)."""

from __future__ import annotations

import asyncio
import math
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from config import get_settings, settings as base_settings
from main import app
from services import buildings_service as bs
from services.cache import cache
from services.http_client import get_http_client
from services.overpass_service import reset_state as reset_overpass

LAT, LON = 41.2049, 32.6277
M_PER_DEG_LAT = 111_034.0  # at 41.2° N (WGS84 meridional), good to ~0.1 %
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(LAT))


def offset(dx_m: float, dy_m: float, lat: float = LAT, lon: float = LON) -> dict[str, float]:
    """Point dx metres east, dy metres north of (lat, lon) -> Overpass {lat, lon}."""
    return {"lat": lat + dy_m / M_PER_DEG_LAT, "lon": lon + dx_m / M_PER_DEG_LON}


def rect(x0, y0, x1, y1, *, clockwise=False):
    pts = [offset(x0, y0), offset(x1, y0), offset(x1, y1), offset(x0, y1)]
    if clockwise:
        pts.reverse()
    return pts + [pts[0]]


def way(osm_id, geometry, **tags):
    tags.setdefault("building", "yes")
    return {"type": "way", "id": osm_id, "geometry": geometry, "tags": {k.replace("__", ":"): v for k, v in tags.items()}}


def part(osm_id, geometry, **tags):
    tags = {k.replace("__", ":"): v for k, v in tags.items()}
    tags.setdefault("building:part", "yes")
    return {"type": "way", "id": osm_id, "geometry": geometry, "tags": tags}


def relation(osm_id, members, **tags):
    tags.setdefault("building", "yes")
    tags["type"] = "multipolygon"
    return {"type": "relation", "id": osm_id, "members": members, "tags": tags}


def member(role, geometry, ref=1):
    return {"type": "way", "ref": ref, "role": role, "geometry": geometry}


def overpass(elements, remark=None):
    payload = {"version": 0.6, "generator": "Overpass API test",
               "osm3s": {"timestamp_osm_base": "2026-12-12T18:00:00Z", "copyright": "ODbL"},
               "elements": elements}
    if remark:
        payload["remark"] = remark
    return payload


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    """Skip the real 2 s back-off between server rounds (behaviour unchanged, only faster)."""
    from services import overpass_service
    monkeypatch.setattr(overpass_service, "ROUND_BACKOFF_S", 0.0)


# A 20 m x 10 m building containing the query point, a neighbour 30 m east, one 60 m north
INSIDE = way(1, rect(-10, -5, 10, 5), name="Test Okulu", building="school", building__levels="4")
EAST = way(2, rect(30, -5, 40, 5), height="12.5")
NORTH = way(3, rect(-5, 60, 5, 70))
DEFAULT_ELEMENTS = [INSIDE, EAST, NORTH]


class Overpass:
    def __init__(self, responses=None, by_id=None):
        """responses: area-query responses, consumed in order (last one repeats);
        item = elements list, Exception, or (status, body[, headers]).
        by_id: {"way(3)": elements} answers for OSM-id queries."""
        self.responses = list(responses) if responses is not None else [DEFAULT_ELEMENTS]
        self.by_id = by_id or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        query = self.query(len(self.requests) - 1)
        for key, elements in self.by_id.items():
            if f"\n{key};" in query:
                return httpx.Response(200, json=overpass(elements))
        spec = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(spec, Exception):
            raise spec
        if isinstance(spec, tuple):
            status, body, *headers = spec
            if isinstance(body, str):
                return httpx.Response(status, text=body, headers=(headers[0] if headers else None))
            return httpx.Response(status, json=body, headers=(headers[0] if headers else None))
        return httpx.Response(200, json=overpass(spec))

    def query(self, i=0) -> str:
        from urllib.parse import parse_qs
        return parse_qs(self.requests[i].content.decode())["data"][0]


def client_for(upstream, **settings_changes) -> TestClient:
    async def override_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            yield client

    patched = replace(base_settings, **{"overpass_urls": ["https://ov-a.test/api/interpreter",
                                                          "https://ov-b.test/api/interpreter"],
                                        "buildings_disk_cache_dir": "",  # never touch the real disk cache
                                        **settings_changes})
    app.dependency_overrides[get_http_client] = override_client
    app.dependency_overrides[get_settings] = lambda: patched
    return TestClient(app)


def get(upstream=None, **params):
    params = {"latitude": LAT, "longitude": LON, **params}
    return client_for(upstream or Overpass()).get("/api/buildings", params=params)


# -------------------------------------------------------------------- response & selection


def test_point_inside_building():
    body = get().json()
    assert set(body) == {"meta", "location", "selected_building", "nearby_buildings", "summary", "details"}
    assert body["meta"] == {**body["meta"], "source": "OpenStreetMap (Overpass API)", "is_mock": False,
                            "is_simulated": False}
    sel = body["selected_building"]
    assert sel["osm_id"] == 1 and sel["osm_type"] == "way" and sel["name"] == "Test Okulu"
    assert sel["building_type"] == "school"
    assert sel["contains_point"] is True and sel["distance_to_boundary_m"] == 0
    assert sel["point_to_boundary_m"] == pytest.approx(5.0, abs=0.1)
    assert body["details"]["selection"]["status"] == "inside"
    assert body["details"]["selection"]["method"] == "point_in_polygon"
    assert [b["osm_id"] for b in body["nearby_buildings"]] == [2, 3]  # selected excluded, sorted by distance


def test_point_on_boundary():
    body = get(latitude=LAT + 5.0 / M_PER_DEG_LAT).json()  # exactly on the northern edge
    assert body["details"]["selection"]["status"] == "on_boundary"
    assert body["selected_building"]["osm_id"] == 1


def test_point_outside_near_buildings_does_not_select_nearest():
    body = get(latitude=LAT + 20 / M_PER_DEG_LAT).json()  # 15 m north of building 1
    assert body["selected_building"] is None
    selection = body["details"]["selection"]
    assert selection["status"] == "outside_near_buildings"
    assert selection["nearest_building"]["osm_id"] == 1
    assert selection["nearest_building"]["distance_to_boundary_m"] == pytest.approx(15.0, abs=0.2)
    assert len(body["nearby_buildings"]) == 3


def test_no_buildings_recorded():
    body = get(Overpass([[]])).json()
    assert body["selected_building"] is None and body["nearby_buildings"] == []
    assert body["details"]["selection"]["status"] == "no_buildings_recorded"
    assert body["summary"]["total_building_objects"] == 0
    assert body["summary"]["valid_geometry_ratio"] is None
    assert body["summary"]["is_complete_inventory"] is False


def test_overlapping_buildings_are_ambiguous():
    overlapping = way(9, rect(-3, -3, 3, 3))
    body = get(Overpass([[INSIDE, overlapping]])).json()
    assert body["selected_building"] is None
    selection = body["details"]["selection"]
    assert selection["status"] == "multiple_matches"
    assert {c["osm_id"] for c in selection["candidates"]} == {1, 9}


def test_point_on_shared_wall_is_ambiguous():
    left, right = way(11, rect(-10, -5, 0, 5)), way(12, rect(0, -5, 10, 5))
    body = get(Overpass([[left, right]])).json()
    assert body["details"]["selection"]["status"] == "multiple_matches"


def test_select_by_osm_id():
    upstream = Overpass(by_id={"way(3)": [NORTH]})
    body = get(upstream, osm_type="way", osm_id=3).json()
    assert body["details"]["selection"]["status"] == "selected_by_osm_id"
    assert body["details"]["selection"]["method"] == "osm_id"
    assert body["selected_building"]["osm_id"] == 3
    assert body["selected_building"]["contains_point"] is False
    assert sorted("way(3)" in upstream.query(i) for i in range(2)) == [False, True]


def test_select_by_osm_id_not_found_and_not_a_building():
    body = get(Overpass(by_id={"way(999)": []}), osm_type="way", osm_id=999).json()
    assert body["details"]["selection"]["status"] == "osm_id_not_found"
    assert body["selected_building"] is None
    lone_part = part(77, rect(100, 100, 110, 110))
    body = get(Overpass(by_id={"way(77)": [lone_part]}), osm_type="way", osm_id=77).json()
    assert body["details"]["selection"]["status"] == "osm_id_not_a_building"


def test_osm_type_without_id_is_invalid():
    response = get(osm_type="way")
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_parameters"


@pytest.mark.parametrize("params", [
    {"latitude": 95}, {"longitude": -200}, {"radius_m": 5}, {"radius_m": 501}, {"limit": 0},
    {"limit": 501}, {"osm_type": "node", "osm_id": 1}, {"osm_id": -3, "osm_type": "way"},
    {"floor_height_m": 1}, {"floor_height_m": 7},
])
def test_invalid_parameters(params):
    upstream = Overpass()
    response = get(upstream, **params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_parameters"
    assert upstream.requests == []


# ---------------------------------------------------------------------- geometry


def test_known_area_and_perimeter():
    sel = get().json()["selected_building"]
    assert sel["footprint_area_m2"] == pytest.approx(200.0, rel=0.005)  # 20 m x 10 m
    assert sel["perimeter_m"] == pytest.approx(60.0, rel=0.005)
    assert sel["footprint_long_axis_bearing_deg"] == pytest.approx(90.0, abs=1.0)  # east-west long side


def test_metric_distance_and_direction():
    east = get().json()["nearby_buildings"][0]
    assert east["osm_id"] == 2
    assert east["distance_to_boundary_m"] == pytest.approx(30.0, abs=0.1)
    assert east["distance_to_centroid_m"] == pytest.approx(35.0, abs=0.3)  # test offsets are approximate
    assert east["bearing_from_point_deg"] == pytest.approx(90.0, abs=0.5)
    assert east["direction_from_point"] == "E"
    north = get().json()["nearby_buildings"][1]
    assert north["direction_from_point"] == "N" and north["distance_to_boundary_m"] == pytest.approx(60, abs=0.1)


def test_geojson_coordinate_order_and_orientation():
    clockwise = way(1, rect(-10, -5, 10, 5, clockwise=True))
    geom = get(Overpass([[clockwise]])).json()["selected_building"]["geometry"]
    assert geom["type"] == "Polygon"
    ring = geom["coordinates"][0]
    lon, lat = ring[0]
    assert 32 < lon < 33 and 41 < lat < 42  # [longitude, latitude]
    assert ring[0] == ring[-1]
    signed = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
    assert signed > 0  # exterior ring counter-clockwise (RFC 7946)


def test_include_geometry_false():
    body = get(include_geometry=False).json()
    assert body["selected_building"]["geometry"] is None
    assert all(b["geometry"] is None for b in body["nearby_buildings"])
    assert body["selected_building"]["footprint_area_m2"] > 0


def test_multipolygon_with_courtyard_hole():
    outer = rect(-20, -20, 20, 20)
    inner = rect(-5, -5, 5, 5, clockwise=True)
    building = relation(50, [member("outer", outer, 501), member("inner", inner, 502)], name="Avlulu bina")
    body = get(Overpass([[building]])).json()
    # the query point is in the courtyard -> outside the building
    assert body["selected_building"] is None
    assert body["details"]["selection"]["status"] == "outside_near_buildings"
    b = body["nearby_buildings"][0]
    assert b["osm_type"] == "relation" and b["holes"] == 1 and b["geometry_type"] == "Polygon"
    assert len(b["geometry"]["coordinates"]) == 2  # exterior + hole kept
    assert b["footprint_area_m2"] == pytest.approx(1600 - 100, rel=0.005)
    assert b["distance_to_boundary_m"] == pytest.approx(5.0, abs=0.1)


def test_multipolygon_two_outers_and_split_ring():
    # outer ring split into two open ways (common in OSM) + a second separate outer
    a = [offset(-10, -5), offset(10, -5), offset(10, 5)]
    b = [offset(10, 5), offset(-10, 5), offset(-10, -5)]
    second = rect(50, 50, 60, 60)
    building = relation(60, [member("outer", a, 1), member("outer", b, 2), member("outer", second, 3)])
    sel = get(Overpass([[building]])).json()["selected_building"]
    assert sel["osm_id"] == 60 and sel["geometry_type"] == "MultiPolygon"
    assert sel["geometry"]["type"] == "MultiPolygon" and len(sel["geometry"]["coordinates"]) == 2
    assert sel["footprint_area_m2"] == pytest.approx(300.0, rel=0.005)


@pytest.mark.parametrize("element,reason", [
    (way(70, [offset(-10, -5), offset(10, -5), offset(10, 5)]), "unclosed_way"),
    (way(71, [offset(0, 0), offset(10, 10), offset(10, 0), offset(0, 10), offset(0, 0)]),
     "invalid_polygon_self_intersection"),
    (way(72, [offset(0, 0), None, offset(5, 5), offset(0, 0)]), "missing_node_coordinates"),
    (relation(73, [member("inner", rect(-1, -1, 1, 1))]), "no_outer_ring"),
    (relation(74, [member("outer", [offset(-10, -5), offset(10, -5)])]), "outer_ring_not_closed"),
])
def test_invalid_geometries_are_counted_not_returned(element, reason):
    body = get(Overpass([[element, EAST]])).json()
    summary = body["summary"]
    assert summary["invalid_geometry"] == 1 and summary["valid_geometry"] == 1
    assert summary["valid_geometry_ratio"] == 0.5
    assert body["details"]["invalid_geometries"] == [
        {"osm_type": element["type"], "osm_id": element["id"], "reason": reason}]
    assert [b["osm_id"] for b in body["nearby_buildings"]] == [2]


def test_buildings_outside_radius_are_dropped():
    far = way(80, rect(170, 0, 180, 10))  # fetched because of padding, but 170 m away
    body = get(Overpass([[INSIDE, far]]), radius_m=150).json()
    assert body["summary"]["valid_geometry"] == 1
    assert body["nearby_buildings"] == []


def test_nearby_limit_truncates_with_flag():
    many = [way(100 + i, rect(20 + 12 * i, 0, 30 + 12 * i, 10)) for i in range(6)]
    body = get(Overpass([[INSIDE, *many]]), limit=3).json()
    assert body["summary"]["nearby_returned"] == 3 and body["summary"]["nearby_truncated"] is True
    assert body["summary"]["valid_geometry"] == 7
    assert any("limited to 3" in n for n in body["details"]["notes"])


# ------------------------------------------------------------------------- heights


def test_recorded_height_has_priority_over_levels():
    b = way(1, rect(-10, -5, 10, 5), height="15", building__levels="10")
    h = get(Overpass([[b]])).json()["selected_building"]["height"]
    assert h["height_m"] == 15 and h["recorded_height_m"] == 15 and h["estimated_height_m"] is None
    assert h["height_source"] == "osm_height_tag" and h["is_estimated"] is False


def test_height_estimated_from_levels_default_and_user_floor_height():
    sel = get().json()["selected_building"]
    h = sel["height"]
    assert sel["levels"] == 4
    assert h["height_m"] == 12.0 and h["estimated_height_m"] == 12.0 and h["recorded_height_m"] is None
    assert h["height_source"] == "estimated_from_levels" and h["is_estimated"] is True
    assert "default assumption" in h["assumptions"][0]
    body = get(floor_height_m=3.5).json()
    assert body["selected_building"]["height"]["estimated_height_m"] == 14.0
    assert body["details"]["floor_height_source"] == "user_assumption"
    assert "user assumption" in body["selected_building"]["height"]["assumptions"][0]


def test_levels_plus_roof_height_not_double_counted():
    b = way(1, rect(-10, -5, 10, 5), building__levels="3", roof__height="2", roof__levels="1",
            roof__shape="gabled")
    sel = get(Overpass([[b]])).json()["selected_building"]
    assert sel["height"]["estimated_height_m"] == 11.0  # 3 x 3 m + roof:height 2 m (roof:levels not added again)
    assert sel["roof"]["shape"] == "gabled" and sel["roof"]["height_m"] == 2 and sel["roof"]["levels"] == 1
    cache.clear()
    reset_overpass()
    b2 = way(1, rect(-10, -5, 10, 5), height="14", building__levels="3", roof__height="2")
    assert get(Overpass([[b2]])).json()["selected_building"]["height"]["height_m"] == 14  # height already includes roof


def test_missing_height_stays_null_and_estimate_is_separate():
    h = get().json()["nearby_buildings"][1]["height"]  # building 3: no height, no levels
    assert h["height_m"] is None and h["recorded_height_m"] is None  # recorded fields untouched
    assert h["is_estimated"] is True
    assert h["estimated_levels"] is not None
    assert h["estimated_height_m"] == h["estimated_levels"] * 3.0
    assert h["height_source"] in ("estimated_from_nearby_levels", "assumed_default_levels")


@pytest.mark.parametrize("raw,expected", [
    ("12", 12.0), ("12.5", 12.5), ("12,5", 12.5), ("12 m", 12.0), ("12m", 12.0), ("40 ft", 12.19),
    ("40'", 12.19), ("7'4\"", 2.24), ("-3", None), ("0", None), ("tall", None), ("5000", None), (None, None),
])
def test_height_parsing(raw, expected):
    assert bs.parse_length_m(raw) == expected


def test_uninterpretable_height_falls_back_to_levels_with_note():
    b = way(1, rect(-10, -5, 10, 5), height="approx 10", building__levels="2")
    h = get(Overpass([[b]])).json()["selected_building"]["height"]
    assert h["height_source"] == "estimated_from_levels" and h["height_m"] == 6.0
    assert "could not be interpreted" in h["notes"][0]


def test_roof_and_min_height_tags():
    b = way(1, rect(-10, -5, 10, 5), roof__shape="skillion", roof__angle="25", roof__direction="SE",
            roof__orientation="across", min_height="3", height="9")
    sel = get(Overpass([[b]])).json()["selected_building"]
    assert sel["roof"] == {"shape": "skillion", "height_m": None, "angle_deg": 25.0, "direction_deg": 135.0,
                           "orientation": "across", "levels": None, "source": "osm_tags"}
    assert sel["min_height_m"] == 3.0 and sel["min_height_source"] == "osm_min_height_tag"


def test_height_counts_in_summary():
    summary = get().json()["summary"]
    assert summary["heights"] == {"with_recorded_height": 1, "with_levels": 1, "height_estimated_from_levels": 1,
                                  "height_from_building_parts": 0, "height_unknown": 1,
                                  "height_estimated_from_nearby_levels": 0, "height_assumed_default": 1}
    assert summary["recorded_height_ratio"] == pytest.approx(1 / 3, abs=0.001)


# ------------------------------------------------------------- building parts / lifecycle


def test_building_parts_not_counted_as_buildings():
    tower = part(201, rect(-4, -4, 4, 4), height="30", building__levels="10")
    podium = part(202, rect(-10, -5, 10, 5), building__levels="2", building__min_level="0")
    orphan = part(203, rect(100, 100, 110, 110))
    outline = way(1, rect(-10, -5, 10, 5))  # outline without height
    body = get(Overpass([[outline, tower, podium, orphan]])).json()
    summary = body["summary"]
    assert summary["active_buildings"] == 1 and summary["valid_geometry"] == 1
    assert summary["building_parts_total"] == 3 and summary["building_parts_unattached"] == 1
    sel = body["selected_building"]
    assert {p["osm_id"] for p in sel["parts"]} == {201, 202}
    assert sel["height"]["height_source"] == "osm_building_parts" and sel["height"]["height_m"] == 30
    assert sel["height"]["is_estimated"] is False
    assert summary["heights"]["height_from_building_parts"] == 1


def test_non_active_buildings_are_excluded():
    elements = [INSIDE, way(301, rect(30, 0, 40, 10), building="construction"),
                way(302, rect(50, 0, 60, 10), building="demolished"),
                way(303, rect(70, 0, 80, 10), building="ruins")]
    summary = get(Overpass([elements])).json()["summary"]
    assert summary["total_building_objects"] == 4 and summary["active_buildings"] == 1
    assert summary["excluded_non_active"] == {"under_construction": 1, "demolished": 1, "ruins": 1}


def test_duplicate_elements_are_counted_once():
    assert get(Overpass([[INSIDE, INSIDE, EAST]])).json()["summary"]["valid_geometry"] == 2


# ---------------------------------------------------------- upstream behaviour & caching


def test_query_contains_ways_relations_parts_and_radius():
    upstream = Overpass()
    get(upstream, radius_m=120)
    q = upstream.query()
    assert "[out:json]" in q and "[timeout:25]" in q and "out body geom" in q
    assert 'way["building"](around:170,41.204900,32.627700)' in q  # radius + 50 m padding
    assert 'relation["building"]["type"="multipolygon"]' in q and 'way["building:part"]' in q
    assert upstream.requests[0].method == "POST"


def test_cache_and_contained_area_reuse():
    upstream = Overpass()
    client = client_for(upstream)
    first = client.get("/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    second = client.get("/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    near = client.get("/api/buildings", params={"latitude": LAT + 30 / M_PER_DEG_LAT, "longitude": LON,
                                                "radius_m": 100}).json()
    assert len(upstream.requests) == 1
    assert first["details"]["source"]["from_cache"] is False
    assert second["details"]["source"]["from_cache"] is True and near["details"]["source"]["from_cache"] is True
    # a circle not covered by the cached one triggers a new query
    client.get("/api/buildings", params={"latitude": LAT + 0.01, "longitude": LON})
    assert len(upstream.requests) == 2


def test_concurrent_identical_requests_are_coalesced():
    calls = []

    async def slow_handler(request):
        calls.append(request)
        await asyncio.sleep(0.2)
        return httpx.Response(200, json=overpass(DEFAULT_ELEMENTS))

    patched = replace(base_settings, overpass_urls=["https://ov-a.test/api/interpreter"],
                      buildings_disk_cache_dir="")

    async def run():
        transport = httpx.MockTransport(slow_handler)
        async with httpx.AsyncClient(transport=transport) as upstream_client:
            app.dependency_overrides[get_http_client] = lambda: upstream_client
            app.dependency_overrides[get_settings] = lambda: patched
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
                params = {"latitude": LAT, "longitude": LON}
                return await asyncio.gather(*[c.get("/api/buildings", params=params) for _ in range(4)])

    responses = asyncio.run(run())
    assert all(r.status_code == 200 for r in responses)
    assert len(calls) == 1


def test_fallback_to_second_server_on_capacity_error():
    upstream = Overpass([(502, "# 502 Gateway Timeout\n\nThis Overpass API server is currently at capacity."),
                         DEFAULT_ELEMENTS])
    body = get(upstream).json()
    source = body["details"]["source"]
    assert source["server"] == "https://ov-b.test/api/interpreter"
    assert source["failed_attempts"][0]["upstream_status"] == 502
    assert [r.url.host for r in upstream.requests] == ["ov-a.test", "ov-b.test"]


def test_html_error_with_status_200_is_an_error_not_empty_result():
    html_page = ('<html><body><p>The data included in this document is from www.openstreetmap.org.</p>'
                 '<p><strong style="color:#FF0000">Error</strong>: runtime error: open64: 0 Success '
                 '/osm3s_osm_base Dispatcher_Client::request_read_and_idx::timeout. The server is probably '
                 'too busy to handle your request. </p></body></html>')
    response = get(Overpass([(200, html_page)]))
    assert response.status_code == 504
    attempts = response.json()["error"]["details"]["attempts"]
    assert "too busy" in attempts[0]["details"]


def test_timeout_on_all_servers():
    upstream = Overpass([httpx.ReadTimeout("slow")])
    response = get(upstream)
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "upstream_timeout"
    assert len(upstream.requests) == 4  # 2 servers x 2 rounds, bounded


def test_rate_limit_on_all_servers():
    upstream = Overpass([(429, {"remark": "rate limited"}, {"retry-after": "30"})])
    response = get(upstream)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "upstream_rate_limited"
    assert len(upstream.requests) == 4


def test_bad_request_is_not_retried():
    upstream = Overpass([(400, "<html><p><strong>Error</strong>: line 1: parse error</p></html>")])
    response = get(upstream)
    assert response.status_code == 502
    assert len(upstream.requests) == 1


def test_errors_are_not_cached():
    upstream = Overpass([httpx.ConnectError("down"), httpx.ConnectError("down"), httpx.ConnectError("down"),
                         httpx.ConnectError("down"), DEFAULT_ELEMENTS])
    client = client_for(upstream)
    assert client.get("/api/buildings", params={"latitude": LAT, "longitude": LON}).status_code == 502
    assert client.get("/api/buildings", params={"latitude": LAT, "longitude": LON}).status_code == 200


def test_time_budget_limits_attempts():
    upstream = Overpass([httpx.ConnectError("down")])
    response = client_for(upstream, overpass_total_budget_s=3.0).get(
        "/api/buildings", params={"latitude": LAT, "longitude": LON})
    assert response.status_code == 502
    assert len(upstream.requests) == 2  # first round only: no time left for the back-off round


def test_partial_response_with_remark_is_flagged():
    remark = "runtime error: Query timed out in \"query\" at line 3 after 26 seconds."
    upstream = Overpass([(200, overpass([INSIDE], remark=remark))])
    body = get(upstream).json()
    assert body["details"]["source"]["status"] == "partial"
    assert body["details"]["source"]["remark"] == remark
    assert any("may be incomplete" in n for n in body["details"]["notes"])
    assert body["selected_building"]["osm_id"] == 1


def test_remark_without_elements_is_an_error():
    remark = "runtime error: Query run out of memory using about 2048 MB of RAM."
    response = get(Overpass([(200, overpass([], remark=remark))]))
    assert response.status_code == 504


def test_non_json_garbage_is_an_error():
    assert get(Overpass([(200, "")])).status_code in (502, 504)


def test_other_endpoints_do_not_call_overpass():
    from tests.samples import AQ_HOST, SAMPLE_OPEN_METEO_AQ
    from tests.test_api import SAMPLE_OPEN_METEO

    def handler(request):
        if "interpreter" in request.url.path:
            raise AssertionError("must not call Overpass")
        return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ if request.url.host == AQ_HOST else SAMPLE_OPEN_METEO)

    assert client_for(handler).get("/api/environment", params={"latitude": LAT, "longitude": LON}).status_code == 200


# ------------------------------------------------------------------ persistent disk cache


def test_disk_cache_survives_restart(tmp_path):
    upstream = Overpass()
    first = client_for(upstream, buildings_disk_cache_dir=str(tmp_path)).get(
        "/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    assert first["details"]["source"]["from_cache"] is False
    assert len(list(tmp_path.glob("area_*.json"))) == 1
    cache.clear()  # simulate a server restart: memory cache and region index gone
    reset_overpass()
    offline = Overpass([httpx.ConnectError("must not be called")])
    second = client_for(offline, buildings_disk_cache_dir=str(tmp_path)).get(
        "/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    assert offline.requests == []
    assert second["details"]["source"]["cache_layer"] == "disk"
    assert second["selected_building"]["osm_id"] == 1


def test_preloaded_large_area_serves_clicks_inside_it(tmp_path):
    from services.overpass_service import save_area_to_disk
    far_building = way(90, rect(1500, 0, 1510, 10))
    value = {"elements": DEFAULT_ELEMENTS + [far_building], "server": "preload", "osm_base_timestamp": None,
             "remark": None, "partial": False, "element_cap_reached": False, "failed_attempts": [],
             "retrieved_at_utc": None}
    save_area_to_disk(replace(base_settings, buildings_disk_cache_dir=str(tmp_path)), LAT, LON, 2000.0, value)
    offline = Overpass([httpx.ConnectError("must not be called")])
    client = client_for(offline, buildings_disk_cache_dir=str(tmp_path))
    body = client.get("/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    assert offline.requests == []
    assert body["details"]["source"]["fetched_radius_m"] == 2000.0
    assert body["summary"]["valid_geometry"] == 3  # far building outside 150 m is not counted
    far_click = client.get("/api/buildings", params={"latitude": LAT + 5 / M_PER_DEG_LAT,
                                                     "longitude": LON + 1505 / M_PER_DEG_LON}).json()
    assert far_click["selected_building"]["osm_id"] == 90
    # outside the pre-loaded circle -> normal Overpass query
    outside = client.get("/api/buildings", params={"latitude": LAT + 0.05, "longitude": LON})
    assert outside.status_code == 502 and len(offline.requests) >= 1


def test_expired_or_corrupt_disk_cache_is_ignored(tmp_path):
    (tmp_path / f"area_{LAT:.5f}_{LON:.5f}_5000.json").write_text("{not json", encoding="utf-8")
    import json as _json
    import time as _time
    (tmp_path / f"area_{LAT:.5f}_{LON:.5f}_4000.json").write_text(
        _json.dumps({"saved_at_unix": _time.time() - 400 * 86400, "value": {"elements": []}}), encoding="utf-8")
    upstream = Overpass()
    body = client_for(upstream, buildings_disk_cache_dir=str(tmp_path)).get(
        "/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    assert len(upstream.requests) == 1 and body["selected_building"]["osm_id"] == 1


# --------------------------------------------------------------- height estimation (3 & 4)

# 120 m x 100 m footprint (12 000 m², ~17 % of a 150 m circle) -> urban context in tests
BIG = way(500, rect(20, 20, 140, 120), building="industrial", height="8")


def _target(**tags):
    return way(1, rect(-10, -5, 10, 5), **tags)


def test_neighbour_median_same_type():
    neighbours = [way(600 + i, rect(30 + 15 * i, -5, 40 + 15 * i, 5), building="apartments",
                      building__levels=str(lv)) for i, lv in enumerate([4, 6, 7, 8])]
    house = way(610, rect(-40, -5, -30, 5), building="house", building__levels="1")
    h = get(Overpass([[_target(building="apartments"), *neighbours, house]])).json()["selected_building"]["height"]
    assert h["height_source"] == "estimated_from_nearby_levels"
    assert h["estimated_levels"] == 7  # median of 4, 6, 7, 8 = 6.5 -> 7 (half up); the house is ignored
    assert h["estimated_height_m"] == 21.0 and h["height_m"] is None and h["is_estimated"] is True
    assert "same type (apartment)" in h["height_method"]


def test_neighbour_median_any_type_when_same_type_is_scarce():
    neighbours = [way(700 + i, rect(15 + 12 * i, -5, 25 + 12 * i, 5), building__levels=str(lv))
                  for i, lv in enumerate([2, 3, 3, 4, 9])]
    h = get(Overpass([[_target(), *neighbours]])).json()["selected_building"]["height"]  # type unknown
    assert h["height_source"] == "estimated_from_nearby_levels"
    assert h["estimated_levels"] == 3 and "any type" in h["height_method"]


def test_typed_building_ignores_other_types():
    one_storey = [way(750 + i, rect(15 + 12 * i, -5, 25 + 12 * i, 5), building="garage", building__levels="1")
                  for i in range(6)]
    h = get(Overpass([[_target(building="apartments"), *one_storey]])).json()["selected_building"]["height"]
    assert h["height_source"] == "assumed_default_levels" and h["estimated_levels"] == 5


def test_too_few_neighbours_falls_back_to_default():
    neighbours = [way(800, rect(30, -5, 40, 5), building__levels="9")]
    h = get(Overpass([[_target(), *neighbours]])).json()["selected_building"]["height"]
    assert h["height_source"] == "assumed_default_levels"


@pytest.mark.parametrize("building,urban,expected", [
    ("yes", True, 5), ("apartments", True, 5), ("apartments", False, 5), ("house", True, 2),
    ("school", False, 3), ("retail", False, 3), ("garage", True, 1),
    ("yes", False, 2),            # rural context (only the target building around)
    ("residential", False, 2),
    ("mosque", True, 3),          # other types -> general scenario
])
def test_default_levels_by_type_and_context(building, urban, expected):
    elements = [_target(building=building)] + ([BIG] if urban else [])
    body = get(Overpass([elements])).json()
    assert body["details"]["area_context"]["classification"] == ("urban" if urban else "rural")
    h = body["selected_building"]["height"]
    assert h["height_source"] == "assumed_default_levels"
    assert h["estimated_levels"] == expected and h["estimated_height_m"] == expected * 3.0
    assert any("not data" in a for a in h["assumptions"])


def test_suburban_context_default():
    spread = [way(900 + i, rect(-140 + 25 * i, 60, -130 + 25 * i, 70)) for i in range(10)]  # ~1.4 per ha
    body = get(Overpass([[_target(), *spread]])).json()
    assert body["details"]["area_context"]["classification"] == "suburban"
    assert body["selected_building"]["height"]["estimated_levels"] == 3


def test_undetermined_context_uses_general_default():
    body = get(Overpass([[_target(), BIG]]), radius_m=50).json()
    assert body["details"]["area_context"]["classification"] == "undetermined"
    assert body["selected_building"]["height"]["estimated_levels"] == 3


def test_context_does_not_depend_on_request_radius():
    a = get(Overpass([[_target(), BIG]]), radius_m=150).json()["details"]["area_context"]
    cache.clear()
    reset_overpass()
    b = get(Overpass([[_target(), BIG]]), radius_m=500).json()["details"]["area_context"]
    assert a == {**b, "radius_m": a["radius_m"]} and a["radius_m"] == b["radius_m"] == 150


def test_default_levels_are_configurable():
    custom = {**base_settings.buildings_default_levels, "urban_unknown": 7}
    body = client_for(Overpass([[_target(), BIG]]), buildings_default_levels=custom).get(
        "/api/buildings", params={"latitude": LAT, "longitude": LON}).json()
    assert body["selected_building"]["height"]["estimated_levels"] == 7
    assert body["details"]["default_levels"]["urban_unknown"] == 7


def test_recorded_data_is_never_replaced_by_estimates():
    recorded_levels = way(1, rect(-10, -5, 10, 5), building__levels="2")
    recorded_height = way(2, rect(30, -5, 40, 5), height="7")
    many = [way(950 + i, rect(-60 + 12 * i, 30, -50 + 12 * i, 40), building__levels="10") for i in range(6)]
    body = get(Overpass([[recorded_levels, recorded_height, *many]])).json()
    sel = body["selected_building"]
    assert sel["levels"] == 2 and sel["height"]["height_m"] == 6.0
    assert sel["height"]["height_source"] == "estimated_from_levels" and sel["height"]["estimated_levels"] is None
    other = next(b for b in body["nearby_buildings"] if b["osm_id"] == 2)["height"]
    assert other["height_m"] == 7 and other["height_source"] == "osm_height_tag"
    assert other["estimated_levels"] is None and other["estimated_height_m"] is None
    for b in body["nearby_buildings"]:
        if b["osm_id"] >= 950:
            assert b["levels"] == 10 and b["height"]["height_source"] == "estimated_from_levels"


def test_estimates_only_use_recorded_levels_not_other_estimates():
    # four unknown buildings around the target, one recorded building -> not enough recorded neighbours
    unknowns = [way(1000 + i, rect(20 + 12 * i, -5, 30 + 12 * i, 5)) for i in range(4)]
    recorded = way(1100, rect(-40, -5, -30, 5), building__levels="9")
    body = get(Overpass([[_target(), *unknowns, recorded]])).json()
    assert body["selected_building"]["height"]["height_source"] == "assumed_default_levels"
    assert body["summary"]["heights"]["height_estimated_from_nearby_levels"] == 0


def test_building_parts_heights_are_not_overridden_by_estimates():
    outline = way(1, rect(-10, -5, 10, 5))
    tower = part(201, rect(-4, -4, 4, 4), height="30")
    h = get(Overpass([[outline, tower]])).json()["selected_building"]["height"]
    assert h["height_source"] == "osm_building_parts" and h["height_m"] == 30 and h["estimated_levels"] is None
