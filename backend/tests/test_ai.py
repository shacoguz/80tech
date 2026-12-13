"""Offline tests for the backend <-> AI integration (/api/recommendations, /api/assistant/chat, /api/simulate)."""

from __future__ import annotations

import copy

import pytest

from services import ai_adapter
from tests.test_buildings import LAT, LON, client_for, rect, way
from tests.test_landuse import Upstream, area
from tests.test_profile import providers  # noqa: F401 - pytest fixture

OTHER = (39.9334, 32.8597)  # Ankara (offline fixture data only)


@pytest.fixture(autouse=True)
def no_llm_keys(monkeypatch):
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)


def make_profile(lat=LAT, lon=LON, *, aqi=64.0, pm25=58.0, temp=3.2, wind=0.6, co=526.0, solar=0.0,
                 env_ok=True, air_ok=True, history_n=25, green=2.84, selected=True, tmin=-1.9):
    hist_times = [f"2026-12-12T{h % 24:02d}:00:00Z" for h in range(history_n)]
    blocks = {name: {"status": "ok"} for name in (
        "address", "terrain", "environment", "forecast", "air_quality", "solar", "solar_radiation", "buildings",
        "shadow", "green_spaces", "urban_density")}
    if not env_ok:
        blocks["environment"] = {"status": "unavailable"}
    if not air_ok:
        blocks["air_quality"] = {"status": "unavailable"}
    building = {"osm_id": 1, "levels": None, "footprint_area_m2": 661.7, "building_type": "yes",
                "height": {"height_m": None, "estimated_height_m": 15.0, "estimated_levels": 5, "is_estimated": True,
                           "height_source": "assumed_default_levels"}} if selected else None
    return {
        "meta": {"source": "test", "is_mock": False, "is_simulated": True},
        "location": {"id": None, "name": None, "latitude": lat, "longitude": lon},
        "address": {"province": "Karabük", "district": "Merkez", "neighbourhood": "Yeşil Mahallesi"},
        "terrain": {"elevation_m": 315.0},
        "environment": None if not env_ok else {"aqi": aqi, "pm25": pm25, "pm10": 59.5, "no2": 9.5,
                                                "temperature_c": temp, "humidity_pct": 90.0, "wind_speed_ms": wind,
                                                "wind_direction_deg": 72.0, "solar_radiation_wm2": solar},
        "forecast": {"hourly": {}, "daily": {"date_local": ["d1", "d2"], "precipitation_sum_mm": [1.7, 10.7],
                                             "temperature_min_c": [tmin, 0.5], "temperature_max_c": [8.5, 5.2],
                                             "wind_gusts_max_ms": [9.0, 16.0]}},
        "air_quality": None if not air_ok else {"aqi": aqi, "pm25": pm25, "pm10": 59.5, "no2": 9.5, "co": co,
                                                "so2": 4.2, "o3": 47.0, "dust": 0.0},
        "solar": {}, "solar_radiation": {"sun": {"azimuth_deg": 288.6, "elevation_deg": -54.0},
                                         "today": {"sunshine_duration_h": 2.63, "daylight_duration_h": 9.25,
                                                   "ghi_total_kwh_m2": 1.39},
                                         "long_term": {"annual_ghi_kwh_m2": 1541.0}},
        "buildings": {"selected_building": building, "nearby_buildings": [{"osm_id": 2, "levels": 9}], "summary": {}},
        "shadow": {"daily": {"sun_access_h": 0.25, "building_shade_h": 9.0, "shade_ratio": 0.973,
                             "sampled_daylight_h": 9.25}, "data_quality": {"result_status": "ok"}},
        "green_spaces": {"status": "ok", "green_ratio_percent": green, "green_area_m2": 22269.7,
                         "nearest_park_distance_m": 421.9},
        "urban_density": {"status": "ok", "building_count": 160, "buildings_per_ha": 2.04,
                          "built_up_ratio_percent": 5.87, "average_height_m": 14.78, "classification": "suburban",
                          "height_distribution": {"scenario_assumption": 158}},
        "details": {"status": "ok", "blocks": blocks, "source_details": {"air_quality": {
            "history": {"time_utc": hist_times, "pm25": [40.0 + i for i in range(history_n)]},
            "forecast": {"time_utc": ["2026-12-13T01:00:00Z", "2026-12-13T02:00:00Z"], "pm25": [70.0, 71.0]}}}},
    }


@pytest.fixture
def profiles(monkeypatch):
    calls = []
    store = {}

    def install(**by_coord):
        store.update(by_coord)

    async def fake_load(lat, lon, client, settings):
        calls.append((lat, lon))
        return copy.deepcopy(store.get(f"{lat},{lon}") or make_profile(lat, lon))

    monkeypatch.setattr(ai_adapter, "_load_profile", fake_load)
    install.calls = calls
    return install


def client():
    return client_for(Upstream())


def recs(**params):
    return client().get("/api/recommendations", params={"latitude": LAT, "longitude": LON, **params})


# ----------------------------------------------------------------- data transfer


def test_backend_data_transferred_with_explicit_paths(profiles):
    record = ai_adapter.to_ai_record(make_profile())
    assert record["temperature_c"] == 3.2 and record["humidity_pct"] == 90.0 and record["wind_speed_ms"] == 0.6
    assert record["aqi"] == 64.0 and record["pm25"] == 58.0 and record["altitude_m"] == 315.0
    assert record["building_density"] == 2.04 and record["built_up_ratio_pct"] == 5.87  # kept separate
    assert record["green_area_ratio_pct"] == 2.84 and record["nearest_park_m"] == 421.9
    assert record["annual_solar_irradiance"] == 1541.0 and record["sunshine_duration_hours"] == 2.63
    assert record["sun_access_hours"] == 0.25 and record["shade_ratio"] == 0.973
    assert record["building_height_m"] == 15.0 and record["floor_count"] == 5
    assert record["building_height_is_estimated"] is True
    assert record["precipitation_forecast_7d_mm"] == 12.4 and record["precipitation_mm"] is None
    assert record["suitable_rooftop_m2"] is None and record["location_name"] == "Yeşil Mahallesi, Merkez, Karabük"


def test_co_converted_once_to_mg(profiles):
    body = recs().json()
    assert body["ai_input"]["co"] == pytest.approx(0.526)
    assert body["health_checks"]["co"]["value"] == pytest.approx(0.526)
    assert body["health_checks"]["co"]["status"] == "healthy"  # 0.526 mg/m3 < 4 mg/m3


def test_no_selected_building_does_not_borrow_neighbour(profiles):
    record = ai_adapter.to_ai_record(make_profile(selected=False))
    assert record["building_height_m"] is None and record["floor_count"] is None
    assert record["building_count"] == 160  # area statistics still available


def test_night_radiation_is_real_zero(profiles):
    body = recs().json()
    assert body["ai_input"]["solar_radiation_wm2"] == 0.0
    assert body["solar_potential"]["inputs"]["solar_radiation_wm2_now"] == 0.0
    assert body["solar_potential"]["suitability_score"] == pytest.approx(54.1)  # from annual 1541 kWh/m2


# ------------------------------------------------------------------------- modes


def test_three_modes(profiles):
    konut, tarim, belediye = (recs(mode=m).json() for m in ("konut", "tarim", "belediye"))
    assert konut["mode_focus"][0] == "sunlight_and_shade" and "precipitation" in tarim["mode_focus"]
    assert {s["topic"] for s in tarim["recommendations"]["topic_scores"]} == {"solar_energy_benefit"}
    agri = tarim["recommendations"]["agri_assessment"]
    assert agri["frost_risk"]["level"] == "high" and agri["precipitation"]["level"] == "moderate"
    assert agri["humidity"]["level"] == "high" and agri["wind"]["level"] == "strong"  # gust 16 m/s forecast
    assert agri["solar_energy"]["level"] == "medium" and "toprak" in agri["not_assessed"]
    assert "building_density" not in str(agri["wind"]) and konut["recommendations"]["agri_assessment"] is None
    assert tarim["recommendations"]["architectural_guidance"] is None
    tarim_ids = {r["id"] for r in tarim["recommendations"]["recommendations"]}
    assert "rec-frost" in tarim_ids and not tarim_ids & {"rec-green", "rec-shade", "rec-density"}
    assert "rec-density" in {r["id"] for r in belediye["recommendations"]["recommendations"]}
    assert "sunlight_access" in {s["topic"] for s in konut["recommendations"]["topic_scores"]}
    text = str(tarim).lower()
    assert "soil_ph" not in str(tarim["recommendations"]) and "toprak analizi" not in text


def test_without_api_key_rule_based_on_real_data(profiles):
    body = recs().json()
    assert body["generation_method"] == "rule_based" and body["provider"] == "rule_based"
    assert body["meta"]["is_mock"] is False and body["recommendations"]["is_mock"] is False
    air = next(r for r in body["recommendations"]["recommendations"] if r["id"] == "rec-air")
    assert air["based_on"]["aqi"] == 64.0 and air["based_on"]["pm25_ugm3"] == 58.0


# --------------------------------------------------------------- missing data & mock


def test_missing_data_stays_null_and_no_fake_score(profiles):
    profiles(**{f"{LAT},{LON}": make_profile(env_ok=False, air_ok=False)})
    body = recs().json()
    assert body["eco_risk"]["eco_risk_score"] is None and body["eco_risk"]["risk_level"] is None
    assert set(body["eco_risk"]["missing_components"]) == {"aqi", "pm25", "no2", "heat", "stagnation"}
    assert body["ai_input"]["temperature_c"] is None and body["ai_input"]["aqi"] is None
    scores = {s["topic"]: s["score_0_100"] for s in body["recommendations"]["topic_scores"]}
    assert scores["air_pollution_mitigation_priority"] is None and scores["wind_corridor_openness"] is None
    assert "rec-air" not in {r["id"] for r in body["recommendations"]["recommendations"]}
    assert body["health_checks"]["aqi"]["status"] == "unknown"  # missing is not healthy


def test_partial_risk_inputs_are_renormalised(profiles):
    import analyzer
    risk = analyzer.compute_eco_risk(100.0, None, None, None, None)  # only AQI (35 %) -> below 50 % coverage
    assert risk["eco_risk_score"] is None
    risk = analyzer.compute_eco_risk(100.0, 37.5, None, None, None)  # 60 % coverage
    assert risk["eco_risk_score"] == pytest.approx((0.35 * 100 + 0.25 * 50) / 0.6, abs=0.01)  # European AQI 100
    assert risk["data_coverage"] == 0.6 and risk["missing_components"] == ["no2", "heat", "stagnation"]


def test_sample_data_never_mixed_into_real_analysis(profiles):
    ai_adapter.load_ai_modules()
    import analyzer
    import predictor
    assert analyzer.analyze_environment([])["status"] == "insufficient_data"
    assert analyzer.analyze_environment([])["meta"]["is_mock"] is False
    assert predictor.predict_series(None)["status"] == "insufficient_data"
    body = str(recs().json())
    for sample in ("Söğütlüçeşme", "SampleData", "41.0082", "28.9784", "2000.0"):
        assert sample not in body


# ------------------------------------------------------------- history vs forecast


def test_history_and_forecast_kept_apart(profiles):
    body = recs().json()
    trend = body["air_quality_trend"]["experimental_trend"]
    assert trend["status"] == "ok" and trend["history_count"] == 25 and trend["step_hours"] == 1.0
    assert trend["is_experimental"] is True and "not a calibrated" in trend["interval_note"]
    assert body["air_quality_trend"]["cams_model_forecast"] == [
        {"timestamp": "2026-12-13T01:00:00Z", "value": 70.0}, {"timestamp": "2026-12-13T02:00:00Z", "value": 71.0}]
    assert "model" in trend["series_kind"]
    assert trend["horizon_steps"] == 6 and trend["horizon_hours"] == 6 and trend["horizon_days"] == 0.25
    cmp = trend["comparison_with_cams"]
    assert cmp["preferred_source"] == "cams_model_forecast" and cmp["cams_direction"] == "increasing"


def test_short_history_is_insufficient(profiles):
    profiles(**{f"{LAT},{LON}": make_profile(history_n=5)})
    trend = recs().json()["air_quality_trend"]["experimental_trend"]
    assert trend["status"] == "insufficient_data" and trend["forecasts"] == []


# ------------------------------------------------------------------ parameters


@pytest.mark.parametrize("params", [{"mode": "sanayi"}, {"latitude": 95}, {"max_items": 0}])
def test_invalid_parameters(profiles, params):
    assert recs(**params).status_code == 422


def test_different_coordinates_give_different_results(profiles):
    profiles(**{f"{OTHER[0]},{OTHER[1]}": make_profile(*OTHER, aqi=20.0, pm25=8.0, temp=18.0, wind=4.0, green=30.0)})
    a = recs().json()
    b = client().get("/api/recommendations", params={"latitude": OTHER[0], "longitude": OTHER[1]}).json()
    assert a["location"]["latitude"] == LAT and b["location"]["latitude"] == OTHER[0]
    assert a["eco_risk"]["eco_risk_score"] != b["eco_risk"]["eco_risk_score"]
    assert b["ai_input"]["aqi"] == 20.0 and "rec-air" not in {r["id"] for r in b["recommendations"]["recommendations"]}


# -------------------------------------------------------------------------- chat


def test_chat_grounded_and_cached(profiles):
    c = client()
    first = c.post("/api/assistant/chat", json={"latitude": LAT, "longitude": LON, "message": ""}).json()
    # Açılış: kısa karşılama, LLM çağrısı ve kapsamlı veri listesi yok.
    assert first["generation_method"] == "rule_based" and first["message_kind"] == "welcome"
    assert "AQI" not in first["reply"] and len(first["reply"].split()) < 40
    second = c.post("/api/assistant/chat", json={"latitude": LAT, "longitude": LON, "mode": "konut",
                                                 "message": "Balkona ne ekleyebilirim?",
                                                 "history": [{"role": "assistant", "content": first["reply"]}]}).json()
    assert "PM2.5 58.0" in second["reply"] and second["context_used"]["history_turns"] == 1
    assert second["details"]["profile_from_cache"] is True
    assert len(profiles.calls) == 1  # one profile load for both turns


def test_chat_validation(profiles):
    c = client()
    assert c.post("/api/assistant/chat", json={"latitude": LAT, "longitude": LON, "message": "x" * 2001}).status_code == 422
    assert c.post("/api/assistant/chat", json={"longitude": LON, "message": "hi"}).status_code == 422


# ---------------------------------------------------------------------- simulate


def test_simulate_before_after(profiles):
    body = client().post("/api/simulate", json={"latitude": LAT, "longitude": LON, "changes": {
        "pm25": {"delta": -20}, "green_area_ratio_pct": {"value": 25}}}).json()
    assert set(body) >= {"baseline", "simulated", "changes", "assumptions", "limitations", "meta"}
    assert body["meta"]["is_simulated"] is True
    assert body["baseline"]["inputs"]["pm25"] == 58.0 and body["simulated"]["inputs"]["pm25"] == 38.0
    assert body["eco_risk_score_change"] < 0
    green = next(c for c in body["changes"] if c["variable"] == "green_area_ratio_pct")
    assert green["affects_eco_risk"] is False and green["health_check_after"]["status"] == "healthy"


def test_simulate_green_only_does_not_change_risk(profiles):
    body = client().post("/api/simulate", json={"latitude": LAT, "longitude": LON,
                                                "changes": {"green_area_ratio_pct": {"value": 40}}}).json()
    assert body["eco_risk_score_change"] == 0 and body["simulated"]["inputs"] == body["baseline"]["inputs"]


def test_simulate_does_not_modify_cached_profile(profiles):
    c = client()
    c.post("/api/simulate", json={"latitude": LAT, "longitude": LON, "changes": {"aqi": {"value": 10}}})
    assert recs().json()["ai_input"]["aqi"] == 64.0


@pytest.mark.parametrize("changes", [
    {"pm25": {"delta": -100}},                       # below 0
    {"wind_speed_ms": {"value": 99}},                # above range
    {"pm25": {"delta": 1, "value": 2}},              # both given
    {"ndvi": {"value": 0.5}},                        # out of scope variable
    {},                                              # nothing to change
])
def test_simulate_validation(profiles, changes):
    r = client().post("/api/simulate", json={"latitude": LAT, "longitude": LON, "changes": changes})
    assert r.status_code == 422


def test_simulate_delta_with_unknown_baseline(profiles):
    profiles(**{f"{LAT},{LON}": make_profile(env_ok=False, air_ok=False)})
    r = client().post("/api/simulate", json={"latitude": LAT, "longitude": LON, "changes": {"pm25": {"delta": -5}}})
    assert r.status_code == 422 and "baseline value is unknown" in r.json()["error"]["message"]


# ------------------------------------------------- end-to-end through the real profile


def test_end_to_end_through_location_profile(providers):  # noqa: F811
    providers()
    upstream = Upstream(green=[area(9, rect(100, 100, 150, 150), leisure="park")],
                        buildings=[way(1, rect(-10, -5, 10, 5), building__levels="4"),
                                   way(2, rect(-10, -40, 10, -20), height="40")])
    body = client_for(upstream).get("/api/recommendations", params={"latitude": LAT, "longitude": LON,
                                                                    "mode": "belediye"}).json()
    record = body["ai_input"]
    assert record["temperature_c"] == 3.2 and record["aqi"] == 64.0       # faked weather/air providers
    assert record["building_height_m"] == 12.0 and record["floor_count"] == 4  # real building pipeline
    assert record["building_count"] == 2 and record["green_area_ratio_pct"] is not None
    assert record["sun_access_hours"] is not None
    assert body["eco_risk"]["eco_risk_score"] is not None and body["generation_method"] == "rule_based"


def test_conflicting_trend_is_not_presented_as_result(profiles):
    prof = make_profile()
    prof["details"]["source_details"]["air_quality"]["forecast"]["pm25"] = [20.0, 19.0]  # CAMS: falling
    profiles(**{f"{LAT},{LON}": prof})
    cmp = recs().json()["air_quality_trend"]["experimental_trend"]["comparison_with_cams"]
    assert cmp["conflicts"] is True and cmp["cams_direction"] == "decreasing" and "CAMS" in cmp["note"]


def test_labels_and_out_of_scope(profiles):
    body = recs().json()
    assert body["eco_risk"]["components"]["aqi"] == 64.0  # European AQI scale, 100 = 100 risk
    assert body["recommendations"]["topic_scores"][0]["score_type"] == "heuristic"
    assert "sezgisel" in body["details"]["score_type"] and "is_simulated" in body["details"]["is_simulated_meaning"]
    assert not {"ndvi", "soil_ph", "soil_moisture_pct"} & set(body["health_checks"])
    assert body["health_checks"]["pm25"]["indicative_only"] is True and "Avrupa AQI" in body["health_checks_note"]
    green = next(t for t in body["recommendations"]["topic_scores"] if t["topic"] == "green_space_adequacy")
    assert "OSM" in green["scoring_basis"] and "düşük" in green["scoring_basis"]
    assert "CityCo AI" in body["meta"]["source"]


def test_chat_answers_buy_question_directly(profiles):
    reply = client().post("/api/assistant/chat", json={
        "latitude": LAT, "longitude": LON, "message": "Bu konumda ev almak mantıklı mı?"}).json()["reply"]
    first = reply.split("\n")[0]
    assert "ev alma" in first and "Avantajlar" in reply and "Dezavantajlar" in reply and "Sınırlamalar" in reply
    assert "AQI 64" in reply and "Kat:" not in reply and "Başka bir planınız" not in reply
