"""Offline tests for GET /api/location-profile (weather/air/solar/location faked; Overpass mocked)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from routes import profile
from services.http_client import UpstreamError
from tests.test_buildings import LAT, LON, client_for, rect, way
from tests.test_landuse import Upstream, area

ENV = {"aqi": 64.0, "pm25": 58.0, "pm10": 59.5, "no2": 9.5, "temperature_c": 3.2, "humidity_pct": 100.0,
       "wind_speed_ms": 0.6, "wind_direction_deg": 72.0, "solar_radiation_wm2": 0.0}
SOLAR = {"suitable_rooftop_m2": None, "estimated_capacity_kwp": None, "annual_generation_mwh": None,
         "annual_co2_offset_tons": None}


class Fake:
    def __init__(self, **blocks):
        self.blocks = blocks

    def model_dump(self):
        meta = {"source": "Fake", "is_mock": False, "is_simulated": False, "timestamp": "2026-12-12T00:00:00Z"}
        return {"meta": meta, "location": {"id": None, "name": "Karabük", "latitude": LAT, "longitude": LON},
                "details": {"forecast": {"hourly": [], "daily": []}}, **self.blocks}


def fake(result=None, error=None, delay=0.0):
    async def fn(*args, **kwargs):
        await asyncio.sleep(delay)
        if error:
            raise error
        return result
    return fn


@pytest.fixture
def providers(monkeypatch):
    calls = {}

    def install(**overrides):
        defaults = {
            "get_location": fake(Fake(address={"province": "Karabük"}, terrain={"elevation_m": 300})),
            "get_environment": fake(Fake(environment=ENV, solar=SOLAR)),
            "get_air_quality": fake(Fake(air_quality={"aqi": 64.0, "pm25": 58.0})),
            "get_solar": fake(Fake(solar=SOLAR, solar_radiation={"now": {}, "daily": []}, pv_system=None)),
        }
        defaults.update(overrides)
        for name, fn in defaults.items():
            async def counted(*a, _fn=fn, _name=name, **k):
                calls[_name] = calls.get(_name, 0) + 1
                return await _fn(*a, **k)
            monkeypatch.setattr(profile, name, counted)
        return calls
    return install


BUILDINGS = [way(1, rect(-10, -5, 10, 5), building__levels="4"), way(2, rect(-10, -40, 10, -20), height="40"),
             way(3, rect(40, -5, 50, 5))]
GREEN = [area(9, rect(100, 100, 150, 150), leisure="park")]


def get(upstream=None, **params):
    upstream = upstream or Upstream(green=GREEN, buildings=BUILDINGS)
    return client_for(upstream).get("/api/location-profile",
                                    params={"latitude": LAT, "longitude": LON, "date": "2026-12-12", **params})


def test_all_blocks_ok_and_contract(providers):
    calls = providers()
    upstream = Upstream(green=GREEN, buildings=BUILDINGS)
    body = get(upstream).json()
    assert list(body) == ["meta", "location", "address", "terrain", "environment", "forecast", "air_quality",
                          "solar", "solar_radiation", "buildings", "shadow", "green_spaces", "urban_density",
                          "details"]
    assert body["environment"] == ENV and body["solar"] == SOLAR  # team contract blocks unchanged
    assert body["details"]["status"] == "ok" and body["details"]["is_partial"] is False
    assert all(b["status"] == "ok" for b in body["details"]["blocks"].values())
    assert body["meta"]["is_simulated"] is True and body["meta"]["is_mock"] is False
    assert body["location"]["latitude"] == LAT
    # one Overpass query per layer for buildings + shadow + land-use, one call per provider
    assert upstream.count("buildings") == 1 and upstream.count("green") == 1
    assert all(n == 1 for n in calls.values()) and len(calls) == 4


def test_shadow_and_estimated_heights_forwarded(providers):
    providers()
    body = get().json()
    shadow = body["shadow"]
    assert set(shadow) == {"analysis_point", "instant", "daily", "timeline", "data_quality"}
    assert shadow["analysis_point"]["height_basis"] == "roof_of_selected_building"
    assert shadow["daily"]["date_local"] == "2026-12-12" and len(shadow["timeline"]) == 96
    assert 2 in {b["osm_id"] for b in shadow["daily"]["shading_buildings"]}
    nearby = {b["osm_id"]: b for b in body["buildings"]["nearby_buildings"]}
    assert nearby[3]["height"]["height_m"] is None and nearby[3]["height"]["is_estimated"] is True
    assert nearby[3]["height"]["estimated_height_m"] is not None
    assert body["urban_density"]["building_count"] == 3


def test_geometry_parameter(providers):
    providers()
    without = get().json()
    assert without["buildings"]["selected_building"]["geometry"] is None
    assert all("geometry" not in f for f in without["green_spaces"]["features"])
    with_geom = get(include_geometry=True).json()
    assert with_geom["buildings"]["selected_building"]["geometry"]["type"] == "Polygon"
    assert with_geom["green_spaces"]["features"][0]["geometry"]["type"] == "Polygon"


def test_one_provider_failing(providers):
    providers(get_air_quality=fake(error=UpstreamError("Open-Meteo Air Quality", "down")))
    body = get().json()
    assert body["air_quality"] is None and body["details"]["status"] == "partial"
    info = body["details"]["blocks"]["air_quality"]
    assert info["status"] == "unavailable" and info["error"]["code"] == "upstream_error"
    assert body["environment"] == ENV and body["shadow"] is not None


def test_overpass_down_keeps_weather_air_solar(providers):
    providers()
    body = get(Upstream(green=httpx.ConnectError("x"), buildings=httpx.ConnectError("y"))).json()
    blocks = body["details"]["blocks"]
    for name in ("buildings", "shadow", "green_spaces", "urban_density"):
        assert body[name] is None and blocks[name]["status"] == "unavailable", name
    assert body["environment"] == ENV and blocks["solar_radiation"]["status"] == "ok"


def test_multiple_providers_failing(providers):
    err = UpstreamError("X", "down", status_code=504)
    providers(get_environment=fake(error=err), get_solar=fake(error=err))
    body = get(Upstream(green=httpx.ConnectError("x"), buildings=BUILDINGS)).json()
    blocks = body["details"]["blocks"]
    assert body["environment"] is None and blocks["environment"]["error"]["code"] == "upstream_timeout"
    assert body["solar"] is None and body["solar_radiation"] is None
    assert body["green_spaces"]["status"] == "unavailable" and body["green_spaces"]["green_area_m2"] is None
    assert blocks["green_spaces"]["status"] == "unavailable" and blocks["urban_density"]["status"] == "ok"
    assert body["details"]["status"] == "partial"


def test_no_buildings_recorded(providers):
    providers()
    body = get(Upstream(green=[], buildings=[])).json()
    assert body["urban_density"]["building_count"] == 0 and body["urban_density"]["average_height_m"] is None
    assert body["shadow"]["data_quality"]["result_status"] == "no_recorded_buildings"
    assert body["buildings"]["selected_building"] is None


def test_timeout_gives_partial_response(providers, monkeypatch):
    monkeypatch.setattr(profile, "TIMEOUT_FAST_S", 0.05)
    providers(get_location=fake(Fake(address={}, terrain={}), delay=1.0))
    body = get().json()
    assert body["address"] is None and body["terrain"] is None
    assert body["details"]["blocks"]["address"]["error"]["code"] == "timeout"
    assert body["environment"] == ENV and body["details"]["status"] == "partial"


def test_forecast_optional(providers):
    providers()
    body = get(include_forecast=False).json()
    assert body["forecast"] is None and body["details"]["blocks"]["forecast"]["error"]["code"] == "not_requested"
    assert body["details"]["status"] == "ok"


@pytest.mark.parametrize("params", [{"radius_m": 50}, {"radius_m": 600}, {"latitude": 99}])
def test_invalid_parameters(providers, params):
    providers()
    assert get(**params).status_code == 422
