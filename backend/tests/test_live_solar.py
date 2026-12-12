"""Live tests against Open-Meteo + PVGIS 5.3. Run explicitly: pytest -m live"""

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


@pytest.mark.live
@pytest.mark.parametrize("name,latitude,longitude", POINTS)
def test_live_solar_radiation_without_pv(name, latitude, longitude):
    with TestClient(app) as client:
        response = client.get("/api/solar", params={"latitude": latitude, "longitude": longitude})
    assert response.status_code == 200, response.text
    body = response.json()
    sources = body["details"]["sources"]
    assert sources["open_meteo"]["status"] == "ok"
    assert sources["pvgis_climate"]["status"] == "ok"
    assert sources["pvgis_climate"]["radiation_db"] == "PVGIS-SARAH3"
    assert sources["pvgis_pv"]["status"] == "not_requested"
    assert body["pv_system"] is None
    assert all(v is None for v in body["solar"].values())

    sr = body["solar_radiation"]
    lt = sr["long_term"]
    assert 1200 < lt["annual_ghi_kwh_m2"] < 2000  # plausible horizontal GHI for Turkey
    assert lt["annual_ghi_kwh_m2"] == pytest.approx(sum(lt["monthly"]["ghi_kwh_m2"]), abs=0.5)
    monthly = lt["monthly"]["ghi_kwh_m2"]
    assert monthly.index(max(monthly)) + 1 in (6, 7)  # summer peak
    assert monthly.index(min(monthly)) + 1 in (12, 1)  # winter minimum
    assert len(sr["typical_day"]["ghi_wm2"]) == 24
    assert 0 <= sr["today"]["ghi_total_kwh_m2"] < 9
    assert 0 <= sr["today"]["sunshine_duration_h"] <= sr["today"]["daylight_duration_h"]
    assert 8.5 < sr["today"]["daylight_duration_h"] < 15.5
    assert len(sr["hourly_today"]["ghi_wm2"]) == 24
    assert -90 <= sr["sun"]["elevation_deg"] <= 90


@pytest.mark.live
def test_live_optional_pv_and_sea():
    with TestClient(app) as client:
        pv = client.get("/api/solar", params={"latitude": 41.2049, "longitude": 32.6277,
                                              "peak_power_kwp": 5}).json()
        east = client.get("/api/solar", params={"latitude": 41.2049, "longitude": 32.6277, "peak_power_kwp": 5,
                                                "tilt_deg": 30, "azimuth_deg": -90}).json()
        sea = client.get("/api/solar", params={"latitude": 42.3, "longitude": 33.5})
    yield_kwh = pv["pv_system"]["potential"]["specific_yield_kwh_per_kwp"]
    assert 900 < yield_kwh < 2000
    assert pv["solar"]["annual_generation_mwh"] == pytest.approx(5 * yield_kwh / 1000, rel=0.01)
    assert east["pv_system"]["potential"]["specific_yield_kwh_per_kwp"] < yield_kwh
    # Over the sea PVGIS has no data, but weather-model radiation is still returned
    assert sea.status_code == 200
    assert sea.json()["details"]["sources"]["pvgis_climate"]["status"] == "location_not_supported"
    assert sea.json()["solar_radiation"]["today"] is not None
