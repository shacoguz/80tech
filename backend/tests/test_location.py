"""Offline tests for GET /api/location (Nominatim + Open-Meteo Elevation are mocked)."""

from __future__ import annotations

import asyncio
import copy
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from config import get_settings, settings as base_settings
from main import app
from services.http_client import get_http_client
from tests.samples import AQ_HOST, SAMPLE_OPEN_METEO_AQ
from tests.test_api import SAMPLE_OPEN_METEO

NOMINATIM_HOST = "nominatim.openstreetmap.org"
KARABUK = {"latitude": 41.2049, "longitude": 32.6277}

# Real Nominatim jsonv2 responses captured on 2026-12-12
NOMINATIM_KARABUK = {
    "place_id": 206584130,
    "licence": "Data © OpenStreetMap contributors, ODbL 1.0. http://osm.org/copyright",
    "osm_type": "way", "osm_id": 195330072, "lat": "41.2051618", "lon": "32.6275756",
    "category": "highway", "type": "residential", "place_rank": 26, "importance": 0.053,
    "addresstype": "residential", "name": "",
    "display_name": "Yeşil Mahallesi, Karabük Merkez, Karabük, Karadeniz Bölgesi, 78200, Türkiye",
    "address": {
        "suburb": "Yeşil Mahallesi", "city": "Karabük Merkez", "province": "Karabük",
        "ISO3166-2-lvl4": "TR-78", "region": "Karadeniz Bölgesi", "postcode": "78200",
        "country": "Türkiye", "country_code": "tr",
    },
    "boundingbox": ["41.2048526", "41.2056260", "32.6263509", "32.6283838"],
}
NOMINATIM_RURAL = {
    "licence": "Data © OpenStreetMap contributors, ODbL 1.0. http://osm.org/copyright",
    "osm_type": "node", "osm_id": 6797112768, "lat": "41.0519347", "lon": "32.4560145",
    "category": "amenity", "type": "drinking_water", "place_rank": 30, "addresstype": "amenity", "name": "",
    "address": {
        "hamlet": "Sorgun Yaylası", "town": "Yenice", "province": "Karabük", "ISO3166-2-lvl4": "TR-78",
        "region": "Karadeniz Bölgesi", "country": "Türkiye", "country_code": "tr",
    },
    "boundingbox": ["41.0518847", "41.0519847", "32.4559645", "32.4560645"],
}
NOMINATIM_BUILDING = {
    "osm_type": "way", "osm_id": 1, "lat": "41.2050", "lon": "32.6278",
    "category": "building", "type": "apartments", "place_rank": 30, "addresstype": "building",
    "name": "Yıldız Apartmanı",
    "address": {"building": "Yıldız Apartmanı", "house_number": "12", "road": "Hürriyet Caddesi",
                "suburb": "Yeşil Mahallesi", "town": "Karabük Merkez", "province": "Karabük",
                "postcode": "78200", "country": "Türkiye", "country_code": "tr"},
    "boundingbox": ["41.2049", "41.2051", "32.6276", "32.6279"],
}


class Upstream:
    def __init__(self, *, nominatim=None, elevation=None, weather=None, aq=None):
        self.nominatim = nominatim if nominatim is not None else (200, NOMINATIM_KARABUK)
        self.elevation = elevation if elevation is not None else (200, {"elevation": [315.0]})
        self.weather = weather if weather is not None else (200, SAMPLE_OPEN_METEO)
        self.aq = aq if aq is not None else (200, SAMPLE_OPEN_METEO_AQ)
        self.calls: list[tuple[float, httpx.Request]] = []

    @staticmethod
    def _reply(request, spec):
        if isinstance(spec, Exception):
            raise spec
        if callable(spec):
            return spec(request)
        status, body = spec
        return httpx.Response(status, json=body)

    def __call__(self, request):
        self.calls.append((time.monotonic(), request))
        if request.url.host == NOMINATIM_HOST:
            return self._reply(request, self.nominatim)
        if request.url.path.endswith("/elevation"):
            return self._reply(request, self.elevation)
        if request.url.host == AQ_HOST:
            return self._reply(request, self.aq)
        return self._reply(request, self.weather)

    def requests_to(self, host):
        return [r for _, r in self.calls if r.url.host == host]

    def times_to(self, host):
        return [t for t, r in self.calls if r.url.host == host]


def install(upstream, **settings_changes):
    async def override_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            yield client

    changes = {"nominatim_min_interval_s": 0.0, **settings_changes}
    patched = replace(base_settings, **changes)
    app.dependency_overrides[get_http_client] = override_client
    app.dependency_overrides[get_settings] = lambda: patched


def get_location(upstream, params=KARABUK, **settings_changes):
    install(upstream, **settings_changes)
    return TestClient(app).get("/api/location", params=params)


def test_location_success_karabuk():
    upstream = Upstream()
    response = get_location(upstream)
    assert response.status_code == 200
    body = response.json()

    assert set(body) == {"meta", "location", "address", "terrain", "details"}
    assert body["meta"]["is_mock"] is False and body["meta"]["is_simulated"] is False
    assert body["meta"]["source"] == "OpenStreetMap Nominatim + Open-Meteo Elevation (Copernicus DEM)"
    assert body["location"] == {"id": None, "name": None, **KARABUK}
    assert body["address"] == {
        "province": "Karabük", "district": "Karabük Merkez", "neighbourhood": "Yeşil Mahallesi",
        "road": None, "building_name": None, "region": "Karadeniz Bölgesi",
        "country": "Türkiye", "country_code": "TR", "iso3166_2": "TR-78",
    }
    assert "postcode" not in str(body["address"]) and "78200" not in str(body["address"])
    assert body["terrain"] == {"elevation_m": 315.0}

    addr = body["details"]["address"]
    assert addr["status"] == "ok"
    assert addr["address_keys"] == {"province": "province", "district": "city", "neighbourhood": "suburb"}
    obj = addr["matched_object"]
    assert obj["osm_type"] == "way" and obj["osm_id"] == 195330072
    assert obj["latitude"] == 41.2051618 and obj["longitude"] == 32.6275756
    assert 25 < obj["distance_m"] < 35  # ~29 m between request point and road coordinate
    assert obj["request_point_in_bounding_box"] is True
    assert obj["is_building"] is False
    assert addr["retrieved_at_utc"].endswith("Z")
    assert "OpenStreetMap" in addr["licence"]

    elev = body["details"]["elevation"]
    assert elev["status"] == "ok" and elev["resolution"] == "90 m" and "GLO-90" in elev["dem"]
    assert "Copernicus" in elev["attribution"]
    assert body["details"]["field_status"]["address.building_name"] == "unavailable"
    assert body["details"]["field_status"]["terrain.elevation_m"] == "ok"

    nominatim_request = upstream.requests_to(NOMINATIM_HOST)[0]
    assert nominatim_request.headers["User-Agent"].startswith("EcoTwinAI-Backend/")
    assert nominatim_request.url.params["format"] == "jsonv2"
    assert "email" not in nominatim_request.url.params


def test_location_rural_point_without_building_or_road():
    body = get_location(Upstream(nominatim=(200, NOMINATIM_RURAL), elevation=(200, {"elevation": [1304.0]})),
                        params={"latitude": 41.05, "longitude": 32.45}).json()
    assert body["address"]["district"] == "Yenice"
    assert body["address"]["neighbourhood"] == "Sorgun Yaylası"
    assert body["details"]["address"]["address_keys"]["neighbourhood"] == "hamlet"
    assert body["address"]["road"] is None and body["address"]["building_name"] is None
    assert body["terrain"]["elevation_m"] == 1304.0


def test_location_named_building_and_excluded_fields():
    body = get_location(Upstream(nominatim=(200, NOMINATIM_BUILDING))).json()
    assert body["address"]["building_name"] == "Yıldız Apartmanı"
    assert body["address"]["road"] == "Hürriyet Caddesi"
    assert body["address"]["district"] == "Karabük Merkez"  # 'town' preferred
    assert body["details"]["address"]["matched_object"]["is_building"] is True
    text = str(body)
    assert "house_number" not in text and "78200" not in text and "'12'" not in text


def test_location_missing_neighbourhood_and_building():
    payload = copy.deepcopy(NOMINATIM_KARABUK)
    del payload["address"]["suburb"]
    body = get_location(Upstream(nominatim=(200, payload))).json()
    assert body["address"]["neighbourhood"] is None
    assert body["details"]["field_status"]["address.neighbourhood"] == "unavailable"
    assert body["address"]["province"] == "Karabük"


def test_location_highway_object_name_used_as_road():
    payload = copy.deepcopy(NOMINATIM_KARABUK)
    payload["name"] = "Hürriyet Caddesi"
    body = get_location(Upstream(nominatim=(200, payload))).json()
    assert body["address"]["road"] == "Hürriyet Caddesi"
    assert body["details"]["address"]["address_keys"]["road"] == "matched_object.name (highway)"


def test_location_not_found_keeps_elevation():
    body = get_location(Upstream(nominatim=(200, {"error": "Unable to geocode"}))).json()
    assert body["details"]["address"]["status"] == "not_found"
    assert all(v is None for v in body["address"].values())
    assert body["terrain"]["elevation_m"] == 315.0


@pytest.mark.parametrize("params", [
    {"latitude": 91, "longitude": 32.6},
    {"latitude": 41.2, "longitude": 181},
    {"latitude": "abc", "longitude": 32.6},
    {"latitude": 41.2},
])
def test_location_invalid_coordinates(params):
    upstream = Upstream()
    response = get_location(upstream, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_parameters"
    assert upstream.calls == []


@pytest.mark.parametrize("failure,status", [
    (httpx.ReadTimeout("slow"), "timeout"),
    (httpx.ConnectError("down"), "error"),
    ((429, {"error": "Too many requests"}), "rate_limited"),
    ((403, {"error": "blocked"}), "blocked"),
    ((500, {"error": "boom"}), "error"),
])
def test_location_nominatim_failure_keeps_elevation(failure, status):
    response = get_location(Upstream(nominatim=failure))
    assert response.status_code == 200
    body = response.json()
    assert body["details"]["address"]["status"] == status
    assert body["details"]["address"]["message"]
    assert body["address"]["province"] is None
    assert body["terrain"]["elevation_m"] == 315.0
    assert body["meta"]["source"] == "Open-Meteo Elevation (Copernicus DEM)"


@pytest.mark.parametrize("failure,status", [
    (httpx.ReadTimeout("slow"), "timeout"),
    ((429, {"error": True, "reason": "limit"}), "rate_limited"),
    ((200, {"elevation": []}), "unavailable"),
])
def test_location_elevation_failure_keeps_address(failure, status):
    body = get_location(Upstream(elevation=failure)).json()
    assert body["details"]["elevation"]["status"] == status
    assert body["terrain"]["elevation_m"] is None
    assert body["details"]["field_status"]["terrain.elevation_m"] == "unavailable"
    assert body["address"]["province"] == "Karabük"


def test_location_both_providers_fail_is_an_error():
    response = get_location(Upstream(nominatim=httpx.ConnectError("x"), elevation=httpx.ReadTimeout("y")))
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "upstream_error"
    assert set(body["error"]["details"]) == {"address", "elevation"}


def test_location_results_are_cached():
    upstream = Upstream()
    install(upstream)
    client = TestClient(app)
    first = client.get("/api/location", params=KARABUK).json()
    second = client.get("/api/location", params=KARABUK).json()
    assert len(upstream.requests_to(NOMINATIM_HOST)) == 1
    assert len([r for _, r in upstream.calls if r.url.path.endswith("/elevation")]) == 1
    assert first["details"]["address"]["from_cache"] is False
    assert second["details"]["address"]["from_cache"] is True
    assert second["address"] == first["address"]


def test_location_failures_are_not_cached():
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={})
        return httpx.Response(200, json=NOMINATIM_KARABUK)

    install(Upstream(nominatim=flaky))
    client = TestClient(app)
    assert client.get("/api/location", params=KARABUK).json()["details"]["address"]["status"] == "rate_limited"
    assert client.get("/api/location", params=KARABUK).json()["details"]["address"]["status"] == "ok"


async def _concurrent_get(params_list):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await asyncio.gather(*(client.get("/api/location", params=p) for p in params_list))


def test_concurrent_requests_respect_nominatim_interval():
    upstream = Upstream()
    install(upstream, nominatim_min_interval_s=0.2)
    points = [{"latitude": 41.20 + i / 100, "longitude": 32.62} for i in range(4)]
    responses = asyncio.run(_concurrent_get(points))
    assert all(r.status_code == 200 for r in responses)
    times = upstream.times_to(NOMINATIM_HOST)
    assert len(times) == 4
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert all(gap >= 0.19 for gap in gaps), gaps


def test_concurrent_identical_requests_hit_nominatim_once():
    upstream = Upstream()
    install(upstream, nominatim_min_interval_s=0.1)
    responses = asyncio.run(_concurrent_get([KARABUK] * 3))
    assert all(r.json()["address"]["province"] == "Karabük" for r in responses)
    assert len(upstream.requests_to(NOMINATIM_HOST)) == 1


def test_local_queue_limit_returns_rate_limited_without_calling_nominatim():
    upstream = Upstream()
    install(upstream, nominatim_min_interval_s=5.0, nominatim_max_wait_s=1.0)
    points = [{"latitude": 41.20, "longitude": 32.62}, {"latitude": 41.30, "longitude": 32.62}]
    first, second = asyncio.run(_concurrent_get(points))
    statuses = sorted([first.json()["details"]["address"]["status"], second.json()["details"]["address"]["status"]])
    assert statuses == ["ok", "rate_limited"]
    assert len(upstream.requests_to(NOMINATIM_HOST)) == 1
    assert all(r.json()["terrain"]["elevation_m"] == 315.0 for r in (first, second))


def test_environment_and_air_quality_never_call_nominatim():
    upstream = Upstream()
    install(upstream, openaq_api_key=None)
    client = TestClient(app)
    assert client.get("/api/environment", params=KARABUK).status_code == 200
    assert client.get("/api/air-quality", params=KARABUK).status_code == 200
    assert upstream.requests_to(NOMINATIM_HOST) == []


NOMINATIM_SEARCH_KARABUK = {
    "type": "FeatureCollection",
    "licence": "Data © OpenStreetMap contributors, ODbL 1.0. http://osm.org/copyright",
    "features": [
        {
            "type": "Feature",
            "properties": {"name": "Karabük", "display_name": "Karabük, Karabük Merkez, Karabük, Türkiye",
                           "category": "boundary", "type": "administrative", "addresstype": "town",
                           "address": {"town": "Karabük Merkez", "province": "Karabük", "country": "Türkiye",
                                       "country_code": "tr"}},
            "bbox": [32.55, 41.15, 32.70, 41.25],
            "geometry": {"type": "Point", "coordinates": [32.6277, 41.2049]},
        },
        {"type": "Feature", "properties": {"name": "broken"}, "geometry": {"type": "Polygon", "coordinates": []}},
    ],
}


def test_geocode_search_parses_results_and_caches():
    upstream = Upstream(nominatim=(200, NOMINATIM_SEARCH_KARABUK))
    install(upstream)
    client = TestClient(app)
    response = client.get("/api/geocode", params={"q": "  Karabük  ", "country_codes": "TR"})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["is_mock"] is False and body["meta"]["source"] == "OpenStreetMap Nominatim"
    assert body["query"] == "Karabük"
    assert len(body["results"]) == 1  # non-point features are dropped, never invented
    first = body["results"][0]
    assert (first["latitude"], first["longitude"]) == (41.2049, 32.6277)
    assert first["address"]["province"] == "Karabük" and first["address"]["country_code"] == "TR"
    assert first["bounding_box"] == [32.55, 41.15, 32.70, 41.25]
    request = upstream.requests_to(NOMINATIM_HOST)[0]
    assert request.url.path == "/search"
    assert request.url.params["format"] == "geojson"
    assert request.url.params["countrycodes"] == "tr"
    assert request.headers["User-Agent"].startswith("EcoTwinAI-Backend/")
    # Same query again -> served from cache, no second upstream call
    again = client.get("/api/geocode", params={"q": "karabük", "country_codes": "tr"}).json()
    assert again["details"]["from_cache"] is True
    assert len(upstream.requests_to(NOMINATIM_HOST)) == 1


@pytest.mark.parametrize("params", [{"q": "a"}, {"q": "x" * 201}, {"q": "Ankara", "country_codes": "tur"}])
def test_geocode_invalid_parameters(params):
    install(Upstream())
    assert TestClient(app).get("/api/geocode", params=params).status_code == 422


def test_geocode_provider_failure_is_an_error_not_fake_results():
    install(Upstream(nominatim=(500, {"error": "boom"})))
    response = TestClient(app).get("/api/geocode", params={"q": "Ankara"})
    assert response.status_code == 502
    assert response.json()["error"]["code"]
