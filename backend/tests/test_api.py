"""Offline tests: Open-Meteo is replaced by an httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from services.http_client import get_http_client
from tests.samples import AQ_HOST, SAMPLE_OPEN_METEO_AQ

SAMPLE_OPEN_METEO = {
    "latitude": 41.196407,
    "longitude": 32.67764,
    "utc_offset_seconds": 10800,
    "timezone": "Europe/Istanbul",
    "elevation": 315.0,
    "current_units": {
        "time": "iso8601",
        "interval": "seconds",
        "temperature_2m": "°C",
        "relative_humidity_2m": "%",
        "wind_speed_10m": "m/s",
        "wind_direction_10m": "°",
        "wind_gusts_10m": "m/s",
        "precipitation": "mm",
        "shortwave_radiation": "W/m²",
        "cloud_cover": "%",
    },
    "current": {
        "time": "2026-12-12T17:15",
        "interval": 900,
        "temperature_2m": 5.6,
        "relative_humidity_2m": 97,
        "wind_speed_10m": 0.76,
        "wind_direction_10m": 23,
        "wind_gusts_10m": 2.0,
        "precipitation": 0.03,
        "shortwave_radiation": 5.0,
        "cloud_cover": 100,
    },
}


def make_client(handler) -> TestClient:
    async def override():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            yield client

    app.dependency_overrides[get_http_client] = override
    return TestClient(app)


def assert_meta(body: dict) -> None:
    meta = body["meta"]
    assert set(meta) == {"source", "is_mock", "is_simulated", "timestamp"}
    assert meta["timestamp"].endswith("Z")


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert_meta(body)
    assert body["status"] == "ok"


def test_environment_success_maps_contract_fields():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == AQ_HOST:
            return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ)
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=SAMPLE_OPEN_METEO)

    response = make_client(handler).get("/api/environment", params={"latitude": 41.2049, "longitude": 32.6277})
    assert response.status_code == 200
    body = response.json()

    assert seen["params"]["wind_speed_unit"] == "ms"
    assert "shortwave_radiation" in seen["params"]["current"]

    assert_meta(body)
    assert body["meta"] == {
        **body["meta"], "source": "Open-Meteo + Open-Meteo Air Quality (CAMS)",
        "is_mock": False, "is_simulated": False,
    }
    assert body["location"] == {"id": None, "name": None, "latitude": 41.2049, "longitude": 32.6277}
    env = body["environment"]
    assert env["temperature_c"] == 5.6
    assert env["humidity_pct"] == 97
    assert env["wind_speed_ms"] == 0.76
    assert env["wind_direction_deg"] == 23
    assert env["solar_radiation_wm2"] == 5.0
    # Air quality (CAMS model) fills the contract fields
    assert (env["aqi"], env["pm25"], env["pm10"], env["no2"]) == (53, 38.4, 44.9, 7.8)
    # Solar not implemented yet -> null, never invented
    assert all(value is None for value in body["solar"].values())

    details = body["details"]
    assert details["data_type"] == "model"
    assert details["observation_time_utc"] == "2026-12-12T14:15:00Z"  # 17:15 local (UTC+3)
    assert details["averaging_interval_s"] == 900
    assert details["weather"] == {
        "wind_gusts_ms": 2.0, "precipitation_mm": 0.03, "cloud_cover_pct": 100,
        # Additive fields missing from this provider sample stay null (never invented)
        "apparent_temperature_c": None, "weather_code": None, "is_day": None, "solar_radiation_instant_wm2": None,
    }
    assert details["field_status"]["details.weather.apparent_temperature_c"] == "unavailable"
    assert details["today"] is None
    assert details["field_status"]["environment.aqi"] == "ok"
    assert details["field_status"]["solar.annual_generation_mwh"] == "requires_input"
    assert details["field_status"]["solar.suitable_rooftop_m2"] == "not_implemented"
    assert details["field_status"]["environment.temperature_c"] == "ok"
    assert details["forecast"] is None


def test_environment_missing_fields_are_null_and_flagged():
    payload = json.loads(json.dumps(SAMPLE_OPEN_METEO))
    del payload["current"]["shortwave_radiation"]
    payload["current"]["cloud_cover"] = None

    response = make_client(lambda r: httpx.Response(200, json=payload)).get(
        "/api/environment", params={"latitude": 41.2, "longitude": 32.6}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["is_mock"] is False
    assert body["environment"]["solar_radiation_wm2"] is None
    assert body["details"]["weather"]["cloud_cover_pct"] is None
    assert body["details"]["field_status"]["environment.solar_radiation_wm2"] == "unavailable"
    assert body["details"]["field_status"]["details.weather.cloud_cover_pct"] == "unavailable"


@pytest.mark.parametrize(
    "params",
    [
        {"latitude": 91, "longitude": 32.6},
        {"latitude": -90.5, "longitude": 32.6},
        {"latitude": 41.2, "longitude": 181},
        {"latitude": "abc", "longitude": 32.6},
        {"longitude": 32.6},
    ],
)
def test_environment_invalid_coordinates(params):
    def handler(request):  # must never be called
        raise AssertionError("upstream called for invalid input")

    response = make_client(handler).get("/api/environment", params=params)
    assert response.status_code == 422
    body = response.json()
    assert_meta(body)
    assert body["error"]["code"] == "invalid_parameters"


def test_environment_upstream_timeout():
    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    response = make_client(handler).get("/api/environment", params={"latitude": 41.2, "longitude": 32.6})
    assert response.status_code == 504
    body = response.json()
    assert_meta(body)
    assert body["meta"]["source"] == "Open-Meteo"
    assert body["error"]["code"] == "upstream_timeout"


def test_environment_upstream_connection_error():
    def handler(request):
        raise httpx.ConnectError("no route", request=request)

    response = make_client(handler).get("/api/environment", params={"latitude": 41.2, "longitude": 32.6})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"


def test_environment_upstream_http_400_reason_is_passed():
    def handler(request):
        return httpx.Response(400, json={"error": True, "reason": "Cannot initialize WeatherVariable"})

    response = make_client(handler).get("/api/environment", params={"latitude": 41.2, "longitude": 32.6})
    assert response.status_code == 502
    assert "Cannot initialize" in response.json()["error"]["details"]


def test_environment_unexpected_wind_unit_is_rejected():
    payload = json.loads(json.dumps(SAMPLE_OPEN_METEO))
    payload["current_units"]["wind_speed_10m"] = "km/h"
    response = make_client(lambda r: httpx.Response(200, json=payload)).get(
        "/api/environment", params={"latitude": 41.2, "longitude": 32.6}
    )
    assert response.status_code == 502


def test_environment_forecast_block():
    payload = json.loads(json.dumps(SAMPLE_OPEN_METEO))
    payload["hourly"] = {
        "time": ["2026-12-12T00:00", "2026-12-12T01:00"],
        "temperature_2m": [4.0, 3.5],
        "shortwave_radiation": [0.0],  # shorter than time -> padded with null
    }
    payload["daily"] = {"time": ["2026-12-12"], "shortwave_radiation_sum": [5.01]}

    seen = {}

    def handler(request):
        if request.url.host == AQ_HOST:
            return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ)
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=payload)

    response = make_client(handler).get(
        "/api/environment",
        params={"latitude": 41.2, "longitude": 32.6, "include_forecast": True, "forecast_days": 3},
    )
    assert response.status_code == 200
    assert seen["params"]["forecast_days"] == "3"
    forecast = response.json()["details"]["forecast"]
    assert forecast["hourly"]["time_utc"] == ["2026-12-11T21:00:00Z", "2026-12-11T22:00:00Z"]
    assert forecast["hourly"]["solar_radiation_wm2"] == [0.0, None]
    assert forecast["hourly"]["humidity_pct"] == [None, None]
    assert forecast["daily"]["shortwave_radiation_sum_mj_m2"] == [5.01]


def test_cors_preflight_allows_vite_dev_origin():
    with TestClient(app) as client:
        response = client.options(
            "/api/health",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_openapi_docs_available():
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        schema = client.get("/openapi.json").json()
    assert "/api/environment" in schema["paths"]
    assert "/api/health" in schema["paths"]


def test_environment_additive_panel_fields():
    """Feels-like, WMO weather code, is_day, instant GHI and today's sun summary (backward-compatible)."""
    seen = {}
    sample = {
        **SAMPLE_OPEN_METEO,
        "current": {**SAMPLE_OPEN_METEO["current"], "apparent_temperature": 3.1, "weather_code": 61,
                    "is_day": 0, "shortwave_radiation_instant": 0.0},
        "daily": {"time": ["2026-12-12"], "sunshine_duration": [7200.0], "daylight_duration": [33480.0],
                  "sunrise": ["2026-12-12T07:58"], "sunset": ["2026-12-12T17:16"]},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == AQ_HOST:
            return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ)
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=sample)

    body = make_client(handler).get("/api/environment", params={"latitude": 41.2, "longitude": 32.6}).json()
    assert "apparent_temperature" in seen["params"]["current"]
    assert seen["params"]["daily"] == "sunshine_duration,daylight_duration,sunrise,sunset"
    weather = body["details"]["weather"]
    assert weather["apparent_temperature_c"] == 3.1
    assert weather["weather_code"] == 61
    assert weather["is_day"] is False
    assert weather["solar_radiation_instant_wm2"] == 0.0
    assert body["details"]["utc_offset_seconds"] == 10800
    assert body["details"]["today"] == {
        "date_local": "2026-12-12", "sunshine_duration_h": 2.0, "daylight_duration_h": 9.3,
        "sunrise_local": "2026-12-12T07:58", "sunset_local": "2026-12-12T17:16",
    }
    # Contract fields are unchanged
    assert body["environment"]["temperature_c"] == 5.6
