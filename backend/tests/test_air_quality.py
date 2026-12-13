"""Offline tests for /api/air-quality and the air-quality part of /api/environment."""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from config import get_settings, settings as base_settings
from main import app
from services.air_quality_service import eaqi_category
from services.http_client import get_http_client
from tests.samples import AQ_HOST, OPENAQ_HOST, SAMPLE_OPEN_METEO_AQ
from tests.test_api import SAMPLE_OPEN_METEO

KARABUK = {"latitude": 41.2049, "longitude": 32.6277}
CONTRACT_ENV_KEYS = {
    "aqi", "pm25", "pm10", "no2", "temperature_c", "humidity_pct",
    "wind_speed_ms", "wind_direction_deg", "solar_radiation_wm2",
}
CONTRACT_SOLAR_KEYS = {
    "suitable_rooftop_m2", "estimated_capacity_kwp", "annual_generation_mwh", "annual_co2_offset_tons",
}


def utc_iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def openaq_locations(*locations):
    return {"meta": {"found": len(locations)}, "results": list(locations)}


def openaq_location(loc_id, lat, lon, sensors, *, is_mobile=False):
    return {
        "id": loc_id,
        "name": f"Station {loc_id}",
        "provider": {"id": 1, "name": "TestProvider"},
        "coordinates": {"latitude": lat, "longitude": lon},
        "isMobile": is_mobile,
        "isMonitor": True,
        "datetimeLast": {"utc": "2026-12-12T14:00:00Z"},
        "sensors": [
            {"id": sid, "name": f"{name} {units}", "parameter": {"id": sid, "name": name, "units": units}}
            for sid, name, units in sensors
        ],
    }


class Upstream:
    """Routes mocked requests by host/path and records them."""

    def __init__(self, *, weather=None, aq=None, locations=None, latest=None):
        self.weather = weather if weather is not None else (200, SAMPLE_OPEN_METEO)
        self.aq = aq if aq is not None else (200, SAMPLE_OPEN_METEO_AQ)
        self.locations = locations
        self.latest = latest or {}
        self.calls: list[httpx.Request] = []

    @staticmethod
    def _reply(request, spec):
        if isinstance(spec, Exception):
            raise spec
        if callable(spec):
            return spec(request)
        status, body = spec
        return httpx.Response(status, json=body)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if request.url.host == AQ_HOST:
            return self._reply(request, self.aq)
        if request.url.host == OPENAQ_HOST:
            if request.url.path.endswith("/locations"):
                return self._reply(request, self.locations)
            loc_id = int(request.url.path.split("/")[-2])
            return self._reply(request, self.latest[loc_id])
        return self._reply(request, self.weather)

    def hosts(self):
        return [r.url.host for r in self.calls]


def make_client(upstream: Upstream, **settings_changes) -> TestClient:
    async def override_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            yield client

    patched = replace(base_settings, **settings_changes)
    app.dependency_overrides[get_http_client] = override_client
    app.dependency_overrides[get_settings] = lambda: patched
    return TestClient(app)


def assert_meta(body):
    assert set(body["meta"]) == {"source", "is_mock", "is_simulated", "timestamp"}
    assert body["meta"]["is_mock"] is False and body["meta"]["is_simulated"] is False


# ------------------------------------------------------------------ /api/air-quality


def test_air_quality_model_values_and_metadata():
    upstream = Upstream()
    body = make_client(upstream, openaq_api_key=None).get("/api/air-quality", params=KARABUK).json()

    assert_meta(body)
    assert body["meta"]["source"] == "Open-Meteo Air Quality (CAMS)"
    assert body["location"] == {"id": None, "name": None, **KARABUK}
    assert body["air_quality"] == {
        "aqi": 53, "aqi_category": "moderate", "pm25": 38.4, "pm10": 44.9, "no2": 7.8,
        "co": 377.0, "so2": 2.8, "o3": 55.0, "dust": 0.0,
    }
    details = body["details"]
    assert "European Air Quality Index" in details["aqi_standard"]
    model = details["model"]
    assert model["status"] == "ok" and model["data_type"] == "model"
    assert model["domain"] == "cams_europe" and model["resolution"].startswith("0.1°")
    assert model["observation_time_utc"] == "2026-12-12T15:00:00Z"  # 18:00 local (UTC+3)
    assert model["averaging_interval_s"] == 3600
    assert model["model_grid"] == {"latitude": 41.2, "longitude": 32.600002, "elevation_m": 315.0}
    assert details["units"]["pm25"] == "µg/m³"
    assert "not CO2" in details["units"]["co"]
    assert details["history"] is None and details["forecast"] is None

    aq_request = next(r for r in upstream.calls if r.url.host == AQ_HOST)
    assert aq_request.url.params["domains"] == "cams_europe"
    assert "hourly" not in aq_request.url.params


def test_air_quality_missing_pollutants_are_null_and_flagged():
    payload = copy.deepcopy(SAMPLE_OPEN_METEO_AQ)
    del payload["current"]["sulphur_dioxide"]
    payload["current"]["european_aqi"] = None
    body = make_client(Upstream(aq=(200, payload)), openaq_api_key=None).get(
        "/api/air-quality", params=KARABUK).json()

    assert body["air_quality"]["so2"] is None
    assert body["air_quality"]["aqi"] is None and body["air_quality"]["aqi_category"] is None
    assert body["details"]["field_status"]["air_quality.so2"] == "unavailable"
    assert body["details"]["field_status"]["air_quality.aqi"] == "unavailable"
    assert body["details"]["field_status"]["air_quality.pm25"] == "ok"
    assert body["meta"]["is_mock"] is False


def test_air_quality_history_and_forecast_split():
    payload = copy.deepcopy(SAMPLE_OPEN_METEO_AQ)
    payload["hourly"] = {
        "time": ["2026-12-12T16:00", "2026-12-12T17:00", "2026-12-12T18:00", "2026-12-12T19:00"],
        "european_aqi": [43, 45, 53, 64],
        "pm2_5": [20.7, 24.3, 38.4],  # shorter -> padded with null
    }
    upstream = Upstream(aq=(200, payload))
    body = make_client(upstream, openaq_api_key=None).get(
        "/api/air-quality", params={**KARABUK, "past_hours": 2, "forecast_hours": 1}).json()

    params = next(r for r in upstream.calls if r.url.host == AQ_HOST).url.params
    assert params["past_hours"] == "2" and params["forecast_hours"] == "2"  # includes current hour
    history, forecast = body["details"]["history"], body["details"]["forecast"]
    assert history["time_utc"] == ["2026-12-12T13:00:00Z", "2026-12-12T14:00:00Z", "2026-12-12T15:00:00Z"]
    assert history["aqi"] == [43, 45, 53]
    assert forecast["time_utc"] == ["2026-12-12T16:00:00Z"]
    assert forecast["aqi"] == [64] and forecast["pm25"] == [None]


@pytest.mark.parametrize("params", [
    {"latitude": 91, "longitude": 32.6},
    {"latitude": 41.2, "longitude": -181},
    {"latitude": "x", "longitude": 32.6},
    {**KARABUK, "past_hours": 73},
    {**KARABUK, "forecast_hours": -1},
    {**KARABUK, "station_radius_km": 26},
])
def test_air_quality_invalid_parameters(params):
    upstream = Upstream()
    response = make_client(upstream).get("/api/air-quality", params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_parameters"
    assert upstream.calls == []


def test_air_quality_without_openaq_key_makes_no_openaq_call():
    upstream = Upstream()
    body = make_client(upstream, openaq_api_key=None).get("/api/air-quality", params=KARABUK).json()
    stations = body["details"]["stations"]
    assert stations["status"] == "no_api_key"
    assert "OPENAQ_API_KEY" in stations["message"]
    assert stations["items"] == []
    assert OPENAQ_HOST not in upstream.hosts()


def test_air_quality_openaq_stations_kept_separate_with_distance_and_staleness():
    now = datetime.now(timezone.utc)
    near = openaq_location(10, 41.21, 32.63, [(101, "pm25", "µg/m³"), (102, "no2", "ppm"), (103, "temperature", "c")])
    far = openaq_location(20, 41.30, 32.70, [(201, "pm10", "µg/m³")])
    mobile = openaq_location(30, 41.2049, 32.6277, [(301, "pm25", "µg/m³")], is_mobile=True)
    upstream = Upstream(
        locations=(200, openaq_locations(far, mobile, near)),
        latest={
            10: (200, {"results": [
                {"datetime": {"utc": utc_iso(now - timedelta(hours=1))}, "value": 12.5, "sensorsId": 101},
                {"datetime": {"utc": utc_iso(now - timedelta(days=30))}, "value": 0.02, "sensorsId": 102},
                {"datetime": {"utc": utc_iso(now)}, "value": 7.0, "sensorsId": 103},
            ]}),
            20: (200, {"results": [
                {"datetime": {"utc": utc_iso(now - timedelta(hours=2))}, "value": 30.0, "sensorsId": 201},
            ]}),
        },
    )
    body = make_client(upstream, openaq_api_key="test-key").get("/api/air-quality", params=KARABUK).json()

    openaq_calls = [r for r in upstream.calls if r.url.host == OPENAQ_HOST]
    assert all(r.headers["X-API-Key"] == "test-key" for r in openaq_calls)
    loc_params = openaq_calls[0].url.params
    assert loc_params["coordinates"] == "41.2049,32.6277" and loc_params["radius"] == "25000"

    assert body["meta"]["source"] == "Open-Meteo Air Quality (CAMS) + OpenAQ v3"
    stations = body["details"]["stations"]
    assert stations["status"] == "ok" and stations["data_type"] == "station_measurement"
    items = stations["items"]
    assert [i["location_id"] for i in items] == [10, 20]  # nearest first, mobile excluded
    assert 0 < items[0]["distance_km"] < items[1]["distance_km"]
    measurements = {m["parameter"]: m for m in items[0]["measurements"]}
    assert set(measurements) == {"pm25", "no2"}  # temperature ignored
    assert measurements["pm25"]["is_stale"] is False and measurements["pm25"]["value"] == 12.5
    assert measurements["no2"]["is_stale"] is True  # 30 days old -> never presented as current
    assert measurements["no2"]["units"] == "ppm"  # units kept as reported, no conversion
    # Station values never overwrite the model values
    assert body["air_quality"]["pm25"] == 38.4


def test_air_quality_no_stations_in_radius():
    upstream = Upstream(locations=(200, openaq_locations()))
    body = make_client(upstream, openaq_api_key="k").get("/api/air-quality", params=KARABUK).json()
    assert body["details"]["stations"]["status"] == "no_stations_in_radius"
    assert body["air_quality"]["aqi"] == 53


def test_air_quality_only_stale_station_data():
    loc = openaq_location(10, 41.21, 32.63, [(101, "pm10", "µg/m³")])
    old = utc_iso(datetime.now(timezone.utc) - timedelta(days=400))
    upstream = Upstream(
        locations=(200, openaq_locations(loc)),
        latest={10: (200, {"results": [{"datetime": {"utc": old}, "value": 50, "sensorsId": 101}]})},
    )
    stations = make_client(upstream, openaq_api_key="k").get(
        "/api/air-quality", params=KARABUK).json()["details"]["stations"]
    assert stations["status"] == "no_recent_data"
    assert stations["items"][0]["measurements"][0]["is_stale"] is True


@pytest.mark.parametrize("spec,status", [
    ((429, {"message": "Too many requests"}), "rate_limited"),
    ((401, {"message": "Unauthorized"}), "unauthorized"),
    (httpx.ConnectError("down"), "error"),
    (httpx.ReadTimeout("slow"), "timeout"),
])
def test_air_quality_openaq_failures_do_not_break_model_data(spec, status):
    body_resp = make_client(Upstream(locations=spec), openaq_api_key="k").get("/api/air-quality", params=KARABUK)
    assert body_resp.status_code == 200
    body = body_resp.json()
    assert body["details"]["stations"]["status"] == status
    assert body["air_quality"]["pm25"] == 38.4


@pytest.mark.parametrize("spec,code,http", [
    (httpx.ReadTimeout("slow"), "upstream_timeout", 504),
    (httpx.ConnectError("down"), "upstream_error", 502),
    ((429, {"error": True, "reason": "limit"}), "upstream_rate_limited", 503),
    ((400, {"error": True, "reason": "bad"}), "upstream_error", 502),
])
def test_air_quality_model_failure_without_stations_is_an_error(spec, code, http):
    response = make_client(Upstream(aq=spec), openaq_api_key=None).get("/api/air-quality", params=KARABUK)
    assert response.status_code == http
    body = response.json()
    assert_meta(body)
    assert body["error"]["code"] == code


def test_air_quality_unexpected_unit_is_rejected():
    payload = copy.deepcopy(SAMPLE_OPEN_METEO_AQ)
    payload["current_units"]["nitrogen_dioxide"] = "ppb"
    response = make_client(Upstream(aq=(200, payload)), openaq_api_key=None).get("/api/air-quality", params=KARABUK)
    assert response.status_code == 502


def test_air_quality_model_result_is_cached():
    upstream = Upstream()
    client = make_client(upstream, openaq_api_key=None)
    client.get("/api/air-quality", params=KARABUK)
    client.get("/api/air-quality", params=KARABUK)
    assert upstream.hosts().count(AQ_HOST) == 1


def test_air_quality_upstream_errors_are_not_cached():
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ)

    client = make_client(Upstream(aq=flaky), openaq_api_key=None)
    assert client.get("/api/air-quality", params=KARABUK).status_code == 502
    assert client.get("/api/air-quality", params=KARABUK).status_code == 200


@pytest.mark.parametrize("value,label", [
    (0, "good"), (20, "good"), (20.5, "fair"), (53, "moderate"), (80, "poor"),
    (100, "very_poor"), (101, "extremely_poor"), (None, None),
])
def test_eaqi_category(value, label):
    assert eaqi_category(value) == label


# -------------------------------------------------------------- /api/environment


def test_environment_fills_contract_air_quality_fields():
    body = make_client(Upstream()).get("/api/environment", params=KARABUK).json()
    assert set(body) == {"meta", "location", "environment", "solar", "details"}
    assert set(body["environment"]) == CONTRACT_ENV_KEYS
    assert set(body["solar"]) == CONTRACT_SOLAR_KEYS
    env = body["environment"]
    assert (env["aqi"], env["pm25"], env["pm10"], env["no2"]) == (53, 38.4, 44.9, 7.8)
    air = body["details"]["air_quality"]
    assert air["status"] == "ok" and air["data_type"] == "model"
    assert air["aqi_category"] == "moderate"
    assert air["pollutants"] == {"co": 377.0, "so2": 2.8, "o3": 55.0, "dust": 0.0}
    assert air["observation_time_utc"] == "2026-12-12T15:00:00Z"
    assert body["details"]["field_sources"]["environment.pm25"].startswith("Open-Meteo Air Quality")
    assert body["details"]["field_sources"]["environment.temperature_c"].startswith("Open-Meteo -")


@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("slow"),
    httpx.ConnectError("down"),
    (429, {"error": True, "reason": "limit"}),
    (500, {"error": True, "reason": "boom"}),
])
def test_environment_keeps_weather_when_air_quality_fails(failure):
    response = make_client(Upstream(aq=failure)).get("/api/environment", params=KARABUK)
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["source"] == "Open-Meteo"
    assert body["meta"]["is_mock"] is False
    assert body["environment"]["temperature_c"] == 5.6
    assert body["environment"]["aqi"] is None and body["environment"]["pm25"] is None
    assert body["details"]["air_quality"]["status"] == "unavailable"
    assert body["details"]["air_quality"]["error"]
    assert body["details"]["field_status"]["environment.aqi"] == "unavailable"
    assert body["details"]["field_status"]["environment.temperature_c"] == "ok"


def test_environment_air_quality_can_be_disabled():
    upstream = Upstream()
    body = make_client(upstream, open_meteo_aq_enabled=False).get("/api/environment", params=KARABUK).json()
    assert AQ_HOST not in upstream.hosts()
    assert body["environment"]["aqi"] is None
    assert body["details"]["field_status"]["environment.aqi"] == "disabled"
    assert body["details"]["air_quality"]["status"] == "disabled"


def test_environment_weather_failure_is_still_an_error():
    response = make_client(Upstream(weather=httpx.ReadTimeout("slow"))).get("/api/environment", params=KARABUK)
    assert response.status_code == 504
    assert response.json()["meta"]["source"] == "Open-Meteo"
