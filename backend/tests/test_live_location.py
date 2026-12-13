"""Live tests against Nominatim and Open-Meteo Elevation. Run explicitly: pytest -m live

Sends only 4 Nominatim requests, paced by the app-wide 1 request/s limiter (usage policy).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app

POINTS = [
    ("Karabuk merkez", 41.2049, 32.6277, "Karabük"),
    ("Safranbolu", 41.2508, 32.6942, "Karabük"),
    ("Ankara", 39.9334, 32.8597, "Ankara"),
    ("Yenice kirsal / yayla", 41.05, 32.45, "Karabük"),
]


@pytest.mark.live
@pytest.mark.parametrize("name,latitude,longitude,province", POINTS)
def test_live_location(name, latitude, longitude, province):
    with TestClient(app) as client:
        response = client.get("/api/location", params={"latitude": latitude, "longitude": longitude})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["details"]["address"]["status"] == "ok", body["details"]["address"]["message"]
    assert body["address"]["province"] == province
    assert body["address"]["country_code"] == "TR"
    obj = body["details"]["address"]["matched_object"]
    assert obj["distance_m"] is not None and obj["distance_m"] < 2000
    assert body["details"]["elevation"]["status"] == "ok"
    assert 0 < body["terrain"]["elevation_m"] < 3000
