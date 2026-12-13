"""Live tests against the real Open-Meteo API. Run explicitly: pytest -m live"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app

LOCATIONS = [
    ("Karabuk merkez", 41.2049, 32.6277),
    ("Safranbolu (Karabuk)", 41.2508, 32.6942),
    ("Ankara", 39.9334, 32.8597),
]


@pytest.mark.live
@pytest.mark.parametrize("name,latitude,longitude", LOCATIONS)
def test_live_environment(name, latitude, longitude):
    with TestClient(app) as client:
        response = client.get(
            "/api/environment",
            params={"latitude": latitude, "longitude": longitude, "include_forecast": True, "forecast_days": 2},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["source"].startswith("Open-Meteo")
    assert body["meta"]["is_mock"] is False
    env = body["environment"]
    assert -60 < env["temperature_c"] < 60
    assert 0 <= env["humidity_pct"] <= 100
    assert 0 <= env["wind_speed_ms"] < 80
    assert 0 <= env["wind_direction_deg"] <= 360
    assert env["solar_radiation_wm2"] >= 0
    assert len(body["details"]["forecast"]["hourly"]["time_utc"]) == 48


@pytest.mark.live
@pytest.mark.parametrize("name,latitude,longitude", LOCATIONS)
def test_live_air_quality(name, latitude, longitude):
    with TestClient(app) as client:
        response = client.get(
            "/api/air-quality",
            params={"latitude": latitude, "longitude": longitude, "past_hours": 24, "forecast_hours": 24},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["is_mock"] is False
    aq = body["air_quality"]
    assert aq["aqi"] is not None and aq["aqi"] >= 0
    for key in ("pm25", "pm10", "no2", "co", "so2", "o3", "dust"):
        assert aq[key] is not None and aq[key] >= 0, key
    model = body["details"]["model"]
    assert model["status"] == "ok" and model["averaging_interval_s"] == 3600
    assert len(body["details"]["history"]["time_utc"]) == 25  # 24 h + current hour
    assert len(body["details"]["forecast"]["time_utc"]) == 24
    # Without OPENAQ_API_KEY no OpenAQ call is made and the status says so
    import os
    if not os.getenv("OPENAQ_API_KEY"):
        assert body["details"]["stations"]["status"] == "no_api_key"


@pytest.mark.live
def test_live_environment_has_air_quality_fields():
    with TestClient(app) as client:
        body = client.get("/api/environment", params={"latitude": 41.2049, "longitude": 32.6277}).json()
    env = body["environment"]
    assert all(env[k] is not None for k in ("aqi", "pm25", "pm10", "no2", "temperature_c"))
    assert body["details"]["air_quality"]["status"] == "ok"
