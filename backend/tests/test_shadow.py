"""Tests for the geometric shadow model and GET /api/shadow (Overpass mocked / real disk cache)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from config import settings as base_settings
from services import shadow_service as ss
from tests.test_buildings import LAT, LON, Overpass, client_for, rect, way

TZ = ss.local_timezone()


def obstacle(x0, y0, x1, y1, height, osm_id=1, reliability="recorded", min_height=0.0):
    from shapely.geometry import box
    return {"osm_type": "way", "osm_id": osm_id, "height_m": height, "height_source": "osm_height_tag",
            "height_reliability": reliability, "is_estimated": reliability != "recorded",
            "min_height_m": min_height, "geom": box(x0, y0, x1, y1)}


# ---------------------------------------------------------------- geometric model


def test_night_is_not_building_shade():
    model = ss.ShadowModel([obstacle(-5, -20, 5, -10, 50)], 0.0, 300)
    result = model.evaluate(-5.0, 180.0)
    assert result == {"is_day": False, "is_shaded": None, "blocking": [], "ray_exceeds_radius": False}


def test_15m_building_at_45_degrees_casts_15m_shadow():
    # sun due south at 45°: a 15 m building whose north wall is d metres south of the point
    for d, shaded in [(10.0, True), (14.9, True), (15.1, False), (20.0, False)]:
        model = ss.ShadowModel([obstacle(-5, -d - 10, 5, -d, 15.0)], 0.0, 300)
        result = model.evaluate(45.0, 180.0)
        assert result["is_shaded"] is shaded, d
        if shaded:
            assert result["blocking"][0]["shadow_length_m"] == pytest.approx(15.0, abs=0.01)
            assert result["blocking"][0]["distance_m"] == pytest.approx(d, abs=0.01)


def test_building_on_the_sun_side_blocks_and_opposite_side_does_not():
    south = obstacle(-5, -20, 5, -10, 30, osm_id=1)
    north = obstacle(-5, 10, 5, 20, 30, osm_id=2)
    model = ss.ShadowModel([south, north], 0.0, 300)
    assert [b["osm_id"] for b in model.evaluate(30.0, 180.0)["blocking"]] == [1]  # sun in the south
    assert [b["osm_id"] for b in model.evaluate(30.0, 0.0)["blocking"]] == [2]    # sun in the north
    assert model.evaluate(30.0, 90.0)["is_shaded"] is False                         # sun in the east


def test_ray_uses_real_polygon_not_centroid_direction():
    # L-shaped footprint: its centroid is south-west, but one arm reaches exactly due east of the point
    from shapely.geometry import Polygon
    l_shape = Polygon([(-30, -30), (20, -30), (20, -2), (10, -2), (10, -20), (-30, -20)])
    arm_east = {**obstacle(0, 0, 1, 1, 20), "geom": Polygon([(8, -3), (15, -3), (15, 3), (8, 3)])}
    model = ss.ShadowModel([arm_east], 0.0, 300)
    assert model.evaluate(30.0, 90.0)["is_shaded"] is True
    model_l = ss.ShadowModel([{**obstacle(0, 0, 1, 1, 20), "geom": l_shape}], 0.0, 300)
    assert model_l.evaluate(30.0, 225.0)["is_shaded"] is True     # towards the L's body
    assert model_l.evaluate(30.0, 90.0)["is_shaded"] is False     # east: the L does not reach y = 0


def test_multiple_blockers_sorted_by_distance():
    near = obstacle(-5, -15, 5, -10, 40, osm_id=1)
    far = obstacle(-5, -40, 5, -30, 60, osm_id=2)
    blocking = ss.ShadowModel([far, near], 0.0, 300).evaluate(30.0, 180.0)["blocking"]
    assert [b["osm_id"] for b in blocking] == [1, 2]


def test_analysis_height_above_building_is_not_shaded():
    model = ss.ShadowModel([obstacle(-5, -15, 5, -10, 15)], 20.0, 300)
    assert model.evaluate(10.0, 180.0)["is_shaded"] is False


def test_raised_structure_ray_passes_underneath():
    bridge = obstacle(-5, -12, 5, -10, 13, min_height=10)  # deck between 10 m and 13 m
    assert ss.ShadowModel([bridge], 0.0, 300).evaluate(10.0, 180.0)["is_shaded"] is False  # ray ~2 m high
    assert ss.ShadowModel([bridge], 0.0, 300).evaluate(46.0, 180.0)["is_shaded"] is True   # ray 10.4-12.4 m


def test_low_sun_flags_buildings_beyond_radius():
    model = ss.ShadowModel([obstacle(-5, -20, 5, -10, 30)], 0.0, 100)
    assert model.evaluate(5.0, 180.0)["ray_exceeds_radius"] is True    # 30 / tan 5° = 343 m > 100 m
    assert model.evaluate(40.0, 180.0)["ray_exceeds_radius"] is False


def test_daily_consistency_and_timeline():
    model = ss.ShadowModel([obstacle(-10, -25, 10, -15, 20)], 0.0, 300)
    summary, timeline = ss.daily(model, LAT, LON, date(2026, 12, 12), TZ)
    assert len(timeline) == 96 and summary["step_minutes"] == 15
    assert timeline[0]["time_local"] == "2026-12-12T00:00:00+03:00" and timeline[0]["time_utc"] == "2026-12-11T21:00:00Z"
    assert summary["sun_access_h"] + summary["building_shade_h"] == pytest.approx(summary["sampled_daylight_h"])
    assert summary["sampled_daylight_h"] == pytest.approx(summary["astronomical_daylight_h"], abs=0.3)
    assert sum(iv["duration_h"] for iv in summary["intervals"]) == pytest.approx(24.0)
    assert summary["sunrise_local"].startswith("2026-12-12T08:05") and summary["sunset_local"].startswith(
        "2026-12-12T17:2")  # Open-Meteo for Karabük: 08:05 / 17:20
    assert summary["building_shade_h"] > 0 and 0 < summary["shade_ratio"] < 1
    assert summary["shading_buildings"][0]["shaded_h"] == summary["building_shade_h"]
    assert all(t["state"] == "night" and t["is_shaded"] is None for t in timeline if not t["is_day"])


def test_open_land_full_sun():
    summary, _ = ss.daily(ss.ShadowModel([], 0.0, 300), LAT, LON, date(2026, 6, 21), TZ)
    assert summary["building_shade_h"] == 0 and summary["sun_access_h"] == summary["sampled_daylight_h"]
    assert summary["astronomical_daylight_h"] == pytest.approx(15.15, abs=0.05)


def test_height_used_prefers_height_m_then_estimate():
    rec = {"height": {"height_m": 12.0, "estimated_height_m": 12.0, "height_source": "estimated_from_levels",
                      "is_estimated": True}}
    est = {"height": {"height_m": None, "estimated_height_m": 15.0, "height_source": "assumed_default_levels",
                      "is_estimated": True}}
    assert ss.height_used(rec) == (12.0, "estimated_from_levels")
    assert ss.height_used(est) == (15.0, "assumed_default_levels")
    assert ss.reliability("assumed_default_levels") == "scenario_assumption"


# ------------------------------------------------------------------------- endpoint

TARGET = way(1, rect(-10, -5, 10, 5), building__levels="4")             # 12 m, contains the query point
SOUTH_TOWER = way(2, rect(-10, -40, 10, -20), height="40")              # 40 m, 15-35 m south of the target
OUTSIDE_LAT = LAT + 30 / 111_034.0                                     # 30 m north of the target (open ground)


def shadow(upstream=None, **params):
    params = {"latitude": LAT, "longitude": LON, **params}
    return client_for(upstream or Overpass([[TARGET, SOUTH_TOWER]])).get("/api/shadow", params=params)


def test_endpoint_structure_and_meta():
    body = shadow(datetime="2026-12-12T12:00").json()
    assert set(body) == {"meta", "location", "analysis_point", "shadow", "details"}
    assert body["meta"]["is_simulated"] is True and body["meta"]["is_mock"] is False
    assert set(body["shadow"]) == {"instant", "daily", "timeline"}
    assert len(body["shadow"]["timeline"]) == 96


def test_roof_level_analysis_excludes_own_building():
    body = shadow(datetime="2026-12-12T12:00").json()
    point = body["analysis_point"]
    assert point["height_basis"] == "roof_of_selected_building" and point["analysis_height_m"] == 12.0
    assert point["selected_building"]["osm_id"] == 1 and point["excluded_self_building"] is True
    assert point["inside_building_volume"] is False
    instant = body["shadow"]["instant"]
    assert instant["is_day"] is True and instant["is_shaded"] is True   # 40 m tower south, winter noon
    assert [b["osm_id"] for b in instant["blocking"]] == [2]
    assert instant["blocking"][0]["height_reliability"] == "recorded"
    assert instant["shadow_direction_deg"] == pytest.approx((instant["sun_azimuth_deg"] + 180) % 360, abs=0.01)


def test_user_height_inside_building_is_flagged_not_outdoor():
    body = shadow(datetime="2026-12-12T12:00", analysis_height_m=1.5).json()
    assert body["analysis_point"]["inside_building_volume"] is True
    assert any("NOT outdoor sunlight" in n for n in body["details"]["notes"])


def test_open_ground_point_outside_buildings():
    body = shadow(latitude=OUTSIDE_LAT, datetime="2026-12-12T12:00").json()
    point = body["analysis_point"]
    assert point["height_basis"] == "ground" and point["analysis_height_m"] == 0
    assert point["selected_building"] is None and point["excluded_self_building"] is False
    blockers = [b["osm_id"] for b in body["shadow"]["instant"]["blocking"]]
    assert 1 in blockers  # the 12 m building 25-35 m south shades the ground at winter noon (~26°)


def test_estimated_heights_are_labelled():
    unknown = way(3, rect(-10, -40, 10, -20))  # no height/levels -> estimated/assumed
    body = shadow(Overpass([[TARGET, unknown]]), datetime="2026-12-12T12:00").json()
    quality = body["details"]["data_quality"]
    assert quality["heights_scenario_assumption"] + quality["heights_estimated_from_neighbours"] == 1
    for b in body["shadow"]["daily"]["shading_buildings"]:
        assert b["is_estimated"] is True and b["height_reliability"] != "recorded"
    assert body["shadow"]["daily"]["shade_h_only_estimated_heights"] == body["shadow"]["daily"]["building_shade_h"]


def test_night_endpoint():
    body = shadow(datetime="2026-12-12T22:00").json()
    instant = body["shadow"]["instant"]
    assert instant["is_day"] is False and instant["is_shaded"] is None and instant["blocking"] == []
    assert instant["shadow_direction_deg"] is None
    assert instant["time_local"] == "2026-12-12T22:00:00+03:00" and instant["time_utc"] == "2026-12-12T19:00:00Z"


def test_datetime_with_utc_offset_and_date_param():
    body = shadow(datetime="2026-06-21T09:00:00Z", date="2026-03-20").json()
    assert body["shadow"]["instant"]["time_local"] == "2026-06-21T12:00:00+03:00"
    assert body["shadow"]["daily"]["date_local"] == "2026-03-20"


def test_no_recorded_buildings_is_not_claimed_as_obstacle_free():
    body = shadow(Overpass([[]]), datetime="2026-12-12T12:00").json()
    assert body["details"]["data_quality"]["result_status"] == "no_recorded_buildings"
    assert body["shadow"]["instant"]["is_shaded"] is False
    assert any("not that the place is free of obstacles" in n for n in body["details"]["notes"])


def test_provider_failure_returns_error_not_no_shadow():
    response = shadow(Overpass([httpx.ConnectError("down")]))
    assert response.status_code == 502
    assert "shadow" not in response.json()


def test_partial_overpass_data_is_flagged():
    from tests.test_buildings import overpass
    remark = "runtime error: Query timed out"
    body = shadow(Overpass([(200, overpass([TARGET, SOUTH_TOWER], remark=remark))]),
                  datetime="2026-12-12T12:00").json()
    assert body["details"]["data_quality"]["result_status"] == "partial_building_data"


def test_one_building_query_for_instant_and_daily():
    upstream = Overpass([[TARGET, SOUTH_TOWER]])
    shadow(upstream, datetime="2026-12-12T12:00")
    assert len(upstream.requests) == 1


@pytest.mark.parametrize("params", [{"radius_m": 10}, {"radius_m": 600}, {"analysis_height_m": -1},
                                    {"date": "2026-13-01"}, {"datetime": "noon"}])
def test_invalid_parameters(params):
    upstream = Overpass()
    response = shadow(upstream, **params)
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_parameters"
    assert upstream.requests == []


# ------------------------------------------------------- real Karabük geometry (disk cache)

CACHE_DIR = Path(base_settings.buildings_disk_cache_dir or "")
KARABUK_FILE = CACHE_DIR / "area_41.20490_32.62770_3000.json"


@pytest.mark.skipif(not KARABUK_FILE.exists(), reason="Karabük pre-load not present (scripts/preload_buildings.py)")
@pytest.mark.parametrize("moment,is_day", [("2026-12-12T22:00", False), ("2026-06-21T12:00", True),
                                           ("2026-12-12T12:30", True)])
def test_karabuk_real_geometry_from_disk_cache(moment, is_day):
    offline = Overpass([httpx.ConnectError("Overpass must not be called")])
    client = client_for(offline, buildings_disk_cache_dir=str(CACHE_DIR))
    before = KARABUK_FILE.stat().st_mtime
    body = client.get("/api/shadow", params={"latitude": 41.204827, "longitude": 32.627623,
                                             "datetime": moment}).json()
    assert offline.requests == []
    assert KARABUK_FILE.stat().st_mtime == before  # cache file is read, never modified
    assert body["analysis_point"]["selected_building"]["osm_id"] == 656328767
    assert body["analysis_point"]["height_basis"] == "roof_of_selected_building"
    assert body["details"]["data_quality"]["cache_layer"] == "disk"
    assert body["details"]["data_quality"]["buildings_analyzed"] > 50
    assert body["shadow"]["instant"]["is_day"] is is_day
    daily = body["shadow"]["daily"]
    assert daily["sun_access_h"] + daily["building_shade_h"] == pytest.approx(daily["sampled_daylight_h"])
