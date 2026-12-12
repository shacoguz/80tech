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
    assert body["meta"]["source"] == "Open-Meteo"
    assert body["meta"]["is_mock"] is False
    env = body["environment"]
    assert -60 < env["temperature_c"] < 60
    assert 0 <= env["humidity_pct"] <= 100
    assert 0 <= env["wind_speed_ms"] < 80
    assert 0 <= env["wind_direction_deg"] <= 360
    assert env["solar_radiation_wm2"] >= 0
    assert len(body["details"]["forecast"]["hourly"]["time_utc"]) == 48
