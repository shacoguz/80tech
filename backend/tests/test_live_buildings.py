"""Live tests against public Overpass servers. Run explicitly: pytest -m live tests/test_live_buildings.py

Public Overpass instances are often at capacity; a 502/503/504 here means the provider was busy,
not that the code is wrong. Such runs are reported as skipped with the provider's message.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app

POINTS = [
    ("Karabuk merkez", 41.2049, 32.6277),
    ("Safranbolu", 41.2508, 32.6942),
    ("Ankara", 39.9334, 32.8597),
    ("Yenice", 41.05, 32.45),
]
# Inside OSM way 656328767 (Karabük, building=yes, ~662 m²), found from a real query on 2026-12-12
KARABUK_INSIDE = (41.204827, 32.627623, 656328767)


@pytest.fixture(autouse=True)
def live_overpass_only():
    """Live tests must hit Overpass, not a pre-loaded disk cache."""
    from dataclasses import replace

    from config import get_settings, settings

    app.dependency_overrides[get_settings] = lambda: replace(settings, buildings_disk_cache_dir="")
    yield
    app.dependency_overrides.clear()


def _get(client, **params):
    response = client.get("/api/buildings", params=params)
    if response.status_code in (502, 503, 504):
        pytest.skip(f"Overpass unavailable: {response.json()['error']}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.live
@pytest.mark.parametrize("name,latitude,longitude", POINTS)
def test_live_buildings(name, latitude, longitude):
    with TestClient(app) as client:
        body = _get(client, latitude=latitude, longitude=longitude, include_geometry="false")
    summary = body["summary"]
    assert body["meta"]["is_mock"] is False
    assert summary["valid_geometry"] + summary["invalid_geometry"] == summary["active_buildings"]
    assert summary["is_complete_inventory"] is False
    for b in body["nearby_buildings"]:
        assert b["footprint_area_m2"] > 0 and b["distance_to_boundary_m"] <= 150
        if b["height"]["height_source"] == "unknown":
            assert b["height"]["height_m"] is None


@pytest.mark.live
def test_live_karabuk_point_inside_building():
    lat, lon, osm_id = KARABUK_INSIDE
    with TestClient(app) as client:
        body = _get(client, latitude=lat, longitude=lon, radius_m=100)
        by_id = _get(client, latitude=41.2049, longitude=32.6277, osm_type="way", osm_id=osm_id)
    assert body["details"]["selection"]["status"] == "inside"
    selected = body["selected_building"]
    assert selected["osm_id"] == osm_id and selected["contains_point"] is True
    assert 600 < selected["footprint_area_m2"] < 720
    ring = selected["geometry"]["coordinates"][0]
    assert 32 < ring[0][0] < 33 and 41 < ring[0][1] < 42  # [lon, lat]
    assert by_id["details"]["selection"]["status"] == "selected_by_osm_id"
    assert by_id["selected_building"]["osm_id"] == osm_id
