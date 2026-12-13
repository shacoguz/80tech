"""Natural-language scenarios, chart payload and multi-turn chat on real location data (offline fixtures)."""

from __future__ import annotations

import json

import pytest

from services import ai_adapter
from tests.test_ai import client, make_profile, profiles  # noqa: F401 - pytest fixture
from tests.test_buildings import LAT, LON

ai_adapter.load_ai_modules()  # ai/ on sys.path
import assistant  # noqa: E402
import intervention_engine  # noqa: E402


@pytest.fixture(autouse=True)
def no_llm_keys(monkeypatch):
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def no_sample_data(monkeypatch):
    """Any silent fallback to ai/data/sample_data.json fails the test."""
    def forbidden():
        raise AssertionError("sample data must not be used for real locations")
    monkeypatch.setattr(intervention_engine, "load_sample_records", forbidden)
    monkeypatch.setattr(assistant, "load_sample_records", forbidden)


def scenario(**body):
    return client().post("/api/v1/ai/scenario", json={"latitude": LAT, "longitude": LON, **body})


def chat(**body):
    return client().post("/api/assistant/chat", json={"latitude": LAT, "longitude": LON, **body})


def test_trees_scenario_uses_real_data_and_invents_no_air_effect(profiles):
    body = scenario(prompt="Burada 300 ağaç dikilirse ne olur?").json()
    assert body["meta"]["is_simulated"] is True and body["meta"]["is_mock"] is False
    assert body["generation_method"] == "rule_based" and body["scenario_detected"] is True
    sim = body["decision_support"]["what_if"]
    assert sim["before"]["aqi"] == 64.0                                      # real CAMS baseline kept
    assert sim["after"]["aqi"] is None and sim["after"]["eco_risk_score"] is None  # unknown effect, not "0"
    assert sim["effect_status"]["aqi"] == "not_computed" and sim["effect_status"]["eco_risk_score"] == "not_computed"
    tree = next(e for e in sim["effects"] if e["action"] == "add_trees")
    # canopy-based model (Nowak 2013 0.28 kg C/m²/yr, 2 m -> 8 m crown in 20 y, 4 %/yr mortality)
    assert tree["count"] == 300 and tree["first_year_co2_uptake_tons"] == 1.23 and tree["annual_co2_uptake_tons"] == 6.84
    assert tree["planting_area_m2"] == 300 * 49 and tree["air_quality_effect"] is None
    cp = body["chart_payload"]
    results = {k["id"]: k for k in cp["result_cards"]}
    assert {"tree_co2_year1", "tree_co2_mature", "tree_planting_area", "tree_canopy_mature"} <= set(results)
    assert all(r["kind"] == "estimate" and r["sources"] for r in results.values())
    current = {k["id"]: k for k in cp["current_cards"]}
    assert current["aqi"]["value"] == 64.0
    not_computed = {k["id"] for k in cp["not_computed"]}
    assert {"aqi", "pm25", "eco_risk_score"} <= not_computed                 # listed, never plotted as 0
    assert all(c["after"] is not None or c.get("after_range") for c in cp["comparisons"])
    green = next(c for c in cp["comparisons"] if c["id"] == "green_area_ratio_pct")
    assert green["after"] is None and green["after_range"][0] == 2.84    # canopy not added directly to OSM ratio
    assert cp["timeline"]["years"][0] == 1 and len(cp["timeline"]["series"]) == 3
    assert cp["reliability"]["baseline_completeness_pct"] is not None and cp["reliability"]["effect_computability_pct"] < 100
    assert "bar_chart" not in cp                                               # no mixed-unit shared axis
    fc = cp["forecast_comparison"]
    assert fc["baseline"] == [70.0, 71.0] and fc["with_intervention"] is None  # real CAMS forecast only
    hints = cp["twin_visual_hints"]
    assert hints["added_trees"] == 300 and hints["placement"] == "representative" and hints["is_scenario"] is True
    assert "Senaryo, gerçek veri değildir" in body["short_caption"]


def test_solar_scenario_uses_pvgis_annual_irradiance(profiles):
    sim = scenario(prompt="10 binaya güneş paneli kurulsa?").json()["decision_support"]["what_if"]
    solar = next(e for e in sim["effects"] if e["action"] == "solar_buildings")
    assert solar["installed_kwp"] == 100.0                                   # 10 kWp per building (assumption)
    assert solar["annual_energy_kwh"] == round(1541.0 * 0.80 * 100)          # PVGIS GHI x PR (IEC 61724)
    assert solar["annual_co2_avoided_tons"] == pytest.approx(123280 * 0.6345 / 1000, abs=0.01)  # ETKB factor
    assert solar["air_quality_effect"] is None


def test_variable_change_matches_simulate_endpoint(profiles):
    body = scenario(prompt="PM2.5 20 azalırsa EcoRisk nasıl değişir?").json()
    sim = body["decision_support"]["what_if"]
    assert sim["before"]["pm25"] == 58.0 and sim["after"]["pm25"] == 38.0
    direct = client().post("/api/simulate", json={"latitude": LAT, "longitude": LON,
                                                  "changes": {"pm25": {"delta": -20}}}).json()
    assert sim["after"]["eco_risk_score"] == direct["simulated"]["eco_risk_score"]
    assert sim["delta"]["eco_risk_score"] < 0


def test_missing_data_is_reported_not_filled(profiles):
    profiles(**{f"{LAT},{LON}": make_profile(env_ok=False, air_ok=False)})
    body = scenario(prompt="Caddeyi trafiğe kapatırsak ve 200 ağaç dikersek?").json()
    sim = body["decision_support"]["what_if"]
    assert sim["before"]["aqi"] is None and sim["after"]["aqi"] is None       # no reference default (60)
    assert sim["before"]["eco_risk_score"] is None
    assert {"aqi", "pm25", "no2", "temperature_c", "wind_speed_ms"} <= set(sim["missing_fields"])
    assert sim["data_completeness_pct"] < 50
    traffic = next(e for e in sim["effects"] if e["action"] == "close_street_traffic")
    assert traffic["air_quality_effect"] is None and traffic["annual_co2_avoided_tons"] is None
    assert body["missing_fields"] == sim["missing_fields"]


def test_scenario_does_not_change_real_data(profiles):
    c = client()
    before = c.get("/api/recommendations", params={"latitude": LAT, "longitude": LON}).json()["ai_input"]
    c.post("/api/v1/ai/scenario", json={"latitude": LAT, "longitude": LON,
                                        "prompt": "PM2.5 30 azalırsa ve %10 yeşil alan eklenirse"})
    after = c.get("/api/recommendations", params={"latitude": LAT, "longitude": LON}).json()["ai_input"]
    assert before == after and after["pm25"] == 58.0 and after["green_area_ratio_pct"] == 2.84


def test_budget_optimisation_on_selected_location(profiles):
    body = scenario(prompt="100 birim bütçeyle hangi müdahale öncelikli?").json()
    opt = body["decision_support"]["optimization"]
    assert opt["status"] == "ok" and len(opt["zone_priorities"]) == 1
    assert opt["zone_priorities"][0]["location_name"] == "Yeşil Mahallesi, Merkez, Karabük"
    traffic = next(c for c in opt["zone_priorities"][0]["candidate_comparison"] if c["id"] == "traffic_calming")
    assert "traffic_density" in traffic["missing_inputs"]
    assert opt["total_cost_units"] <= 100
    assert "Söğütlüçeşme" not in json.dumps(body, ensure_ascii=False)  # no sample-data zone


def test_presets_and_validation(profiles):
    body = scenario(preset="solar_20_buildings").json()
    assert body["decision_support"]["parser"] == "preset"
    assert scenario(prompt="").status_code == 422
    assert scenario(preset="nope").status_code == 422


def test_run_scenario_without_records_never_uses_sample_data():
    out = assistant.run_scenario(prompt="500 ağaç dikilirse", force_mock=True)
    assert out["status"] == "insufficient_data" and out["is_mock"] is False and out["chart_payload"] is None


def test_run_scenario_sample_data_only_in_explicit_test_mode(monkeypatch):
    monkeypatch.setattr(assistant, "load_sample_records",
                        lambda: [{"location_id": "t", "location_name": "Test", "aqi": 50, "pm25": 20}])
    out = assistant.run_scenario(prompt="500 ağaç dikilirse", force_mock=True, use_sample_data=True)
    assert out["is_mock"] is True and out["chart_payload"] is not None


def test_chat_general_question_has_no_chart_and_scenario_question_has_chart(profiles):
    general = chat(message="Bu bölgede yaşamak mantıklı mı?").json()
    assert general["chart_payload"] is None and general["decision_support"] is None
    scen = chat(message="Peki 500 ağaç dikersek ne değişir?",
                history=[{"role": "user", "content": "Bu bölgede yaşamak mantıklı mı?"},
                         {"role": "assistant", "content": general["reply"]}]).json()
    assert scen["chart_payload"] is not None and scen["context_used"]["history_turns"] == 2
    assert scen["meta"]["is_simulated"] is True and general["meta"]["is_simulated"] is False


def test_mode_inferred_from_conversation(profiles):
    first = chat(message="Tarlama bu yıl ne ekmeliyim?").json()
    assert first["mode"] == "tarim" and first["mode_source"] == "inferred"
    follow = chat(message="Peki sulama ne zaman?", history=[{"role": "user", "content": "Tarlama ne ekmeliyim?"}]).json()
    assert follow["mode"] == "tarim"
    explicit = chat(message="Tarlama ne ekmeliyim?", mode="belediye").json()
    assert explicit["mode"] == "belediye" and explicit["mode_source"] == "request"
    assert chat(message="Merhaba").json()["mode_source"] == "default"


def test_language_detection_and_honest_rule_based_note(profiles):
    body = chat(message="Is the air quality here good enough to live?").json()
    assert body["language"] == "en" and "LLM API key" in body["reply"]
    assert chat(message="Hava kalitesi nasıl?").json()["language"] == "tr"


def test_rule_based_does_not_repeat_previous_answer(profiles):
    first = chat(message="Bu bölge nasıl?").json()["reply"]
    second = chat(message="Bu bölge nasıl?", history=[{"role": "user", "content": "Bu bölge nasıl?"},
                                                     {"role": "assistant", "content": first}]).json()["reply"]
    assert second != first
    repeated = [l for l in second.splitlines() if l.startswith("- ") and l in first.splitlines()]
    assert not repeated


def test_llm_scenario_parsing_cannot_inject_effect_numbers(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")

    def fake_gemini(prompt):
        if "senaryo ayrıştırıcısı" in prompt:
            return json.dumps({"is_scenario_or_optimization": True, "add_trees": 0,
                               "custom_actions": [{"label": "Elektrikli otobüs", "aqi_drop": 30, "co2_tons": 99}]})
        return "LLM cevabı"

    monkeypatch.setattr(assistant, "_call_gemini", fake_gemini)
    body = scenario(prompt="Hatta elektrikli otobüs olsa ne olur?").json()
    assert body["generation_method"] == "llm" and body["provider"] == "gemini"
    sim = body["decision_support"]["what_if"]
    assert body["decision_support"]["parser"] == "llm"
    custom = next(e for e in sim["effects"] if e["action"] == "custom")
    assert custom["label"] == "Elektrikli otobüs" and custom["air_quality_effect"] is None
    assert sim["before"]["aqi"] == 64.0 and sim["after"]["aqi"] is None
    assert not any(c["id"].startswith("custom") for c in sim["report"]["computed"])
    assert "99" not in json.dumps(sim["report"]["computed"])


def test_variable_change_alone_is_computed_not_unknown(profiles):
    sim = scenario(prompt="PM2.5 20 azalırsa").json()["decision_support"]["what_if"]
    assert sim["effect_status"]["pm25"] == "computed" and sim["effect_status"]["aqi"] == "held_constant"
    report = sim["report"]
    assert any(c["id"] == "aqi" for c in report["not_computed"])              # held constant, said so
    assert any(c["id"] == "pm25_who_ratio" for c in report["computed"])
    assert sim["effect_status"]["eco_risk_score"] == "computed" and sim["after"]["eco_risk_score"] is not None


def test_assumptions_stated_to_user_and_budget_not_money(profiles):
    body = scenario(prompt="300 ağaç dikilir ve 10 binaya güneş paneli kurulursa?").json()
    sim = body["decision_support"]["what_if"]
    text = " ".join(sim["assumptions_text"])
    assert "0.28 kg C" in text and "10 kWp" in text and "ek karbon tutumu" in text
    assert "**Varsayımlar ve veri güvenilirliği**" in body["reply"] and "10 kWp" in body["reply"]
    assert "**Öneriler**" in body["reply"] and "sıfır etki anlamına gelmez" in body["reply"]
    opt = scenario(prompt="100 birim bütçeyle hangi müdahale öncelikli?").json()
    o = opt["decision_support"]["optimization"]
    assert o["budget_unit_label"].startswith("göreli birim") and "TL veya gerçek fiyat değildir" in opt["reply"]
    assert "₺" not in opt["reply"] and " TL " not in opt["reply"].replace("TL veya", "")


def test_agriculture_mode_interprets_weather_without_crop_claims(profiles):
    body = chat(message="Tarlama ne ekmeliyim?").json()
    reply = body["reply"]
    assert body["mode"] == "tarim"
    for expected in ("Don riski", "Yağış: 7 günde 12.4 mm", "Nem: 90 %", "Rüzgâr", "1541 kWh/m²"):
        assert expected in reply
    assert "kesin ürün önerisi veremiyorum" in reply
    assert "ıhlamur" not in reply and "lavanta" not in reply     # no generic garden advice


def test_municipal_mode_answer(profiles):
    reply = chat(message="Bu mahalle için ne yapılmalı?", mode="belediye").json()["reply"]
    assert "Belediye / şehir planlaması" in reply and "%2.84" in reply and "422 m" in reply
    assert "Trafik, nüfus ve sanayi verisi CityCo'da yoktur" in reply


def test_housing_mode_keeps_previous_behaviour(profiles):
    reply = chat(message="Balkona ne ekleyebilirim?", mode="konut").json()["reply"]
    assert "lavanta" in reply and "PM2.5 58.0" in reply


def test_backend_env_llm_key_wins_over_stale_shell_variable(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=from-dotenv\nGEMINI_MODEL=m-dotenv\nOTHER_SETTING=dotenv\n", encoding="utf-8")
    monkeypatch.setattr(ai_adapter, "BACKEND_ENV", env)
    monkeypatch.setenv("GEMINI_API_KEY", "stale-shell-value")
    monkeypatch.setenv("OTHER_SETTING", "shell")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    ai_adapter._load_env_file()
    import os
    assert os.environ["GEMINI_API_KEY"] == "from-dotenv" and os.environ["GEMINI_MODEL"] == "m-dotenv"
    assert os.environ["OTHER_SETTING"] == "shell"   # non-LLM variables: real environment still wins
    monkeypatch.delenv("OTHER_SETTING")


# ------------------------------------------------------------------ doğal sohbet davranışı


def test_small_talk_gets_short_reply_without_analysis_or_scenario(profiles):
    for msg, kind in (("Merhaba", "greeting"), ("Nasılsın?", "how_are_you"), ("Teşekkür ederim.", "thanks")):
        body = chat(message=msg).json()
        assert body["message_kind"] == "small_talk" and body["decision_support"] is None
        assert body["chart_payload"] is None and "AQI" not in body["reply"] and len(body["reply"].split()) < 30
    assert assistant.small_talk_kind("Merhaba, hava nasıl?") is None
    assert assistant.small_talk_kind("selam, ev almak istiyorum") is None


def test_small_talk_and_plain_questions_make_no_scenario_llm_call(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")
    prompts = []
    monkeypatch.setattr(assistant, "_call_gemini", lambda prompt: prompts.append(prompt) or "Kısa cevap.")
    for msg in ("Merhaba", "Teşekkürler", "Burada ev almayı düşünüyorum.", "Peki güneşlenme nasıl?"):
        assert chat(message=msg).json()["generation_method"] == "llm"
    assert len(prompts) == 4 and not any("senaryo ayrıştırıcısı" in p for p in prompts)
    prompts.clear()
    body = chat(message="300 ağaç dikersek ne olur?").json()
    assert any("senaryo ayrıştırıcısı" in p for p in prompts) and body["message_kind"] == "scenario"


def test_chat_prompt_asks_for_natural_length_and_detail_only_on_request(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")
    prompts = []
    monkeypatch.setattr(assistant, "_call_gemini", lambda prompt: prompts.append(prompt) or "Cevap.")
    chat(message="Güneşlenme nasıl?")
    assert "1-3 cümle" in prompts[-1] and "50-120 kelime" in prompts[-1]
    chat(message="Bu konumun detaylı analizini yapar mısın?")
    assert "ayrıntılı analiz istedi" in prompts[-1]
    assert "kesin kat sayısı" in prompts[-1]


def test_welcome_does_not_call_llm(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(assistant, "_call_gemini", lambda prompt: (_ for _ in ()).throw(AssertionError("LLM çağrıldı")))
    body = chat(message="").json()
    assert body["message_kind"] == "welcome" and body["reply"].startswith("Merhaba")


def test_recommendations_llm_false_makes_no_llm_call(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")
    import recommendations
    called = []
    monkeypatch.setattr(recommendations, "_call_gemini", lambda prompt: called.append(prompt) or None)
    body = client().get("/api/recommendations", params={"latitude": LAT, "longitude": LON, "llm": "false"}).json()
    assert not called and body["generation_method"] == "rule_based"
    assert body["eco_risk"]["eco_risk_score"] is not None


def test_llm_reply_stray_html_tags_are_removed():
    assert assistant._clean_reply("Hava temiz görünüyor.</div>") == "Hava temiz görünüyor."
    assert assistant._clean_reply("**Kalın** metin\n- madde") == "**Kalın** metin\n- madde"


def test_green_area_increase_without_number_uses_stated_assumption(profiles):
    body = scenario(prompt="Yeşil alanı artırırsak bölge nasıl etkilenir?").json()
    sim = body["decision_support"]["what_if"]
    green = next(e for e in sim["effects"] if e["action"] == "green_area_boost")
    assert green["green_area_ratio_pct_before"] == 2.84 and green["green_area_ratio_pct_after"] == 7.84
    assert any("+5 yüzde puanı" in a for a in sim["assumptions_text"])
    assert sim["after"]["aqi"] is None and sim["effect_status"]["temperature_c"] == "not_computed"


def test_llm_scenario_reply_with_invented_numbers_is_rejected(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")

    def fake_gemini(prompt):
        if "senaryo ayrıştırıcısı" in prompt:
            return None                                    # rule-based parsing
        return "300 ağaç dikilirse AQI 64'ten 51'e düşer ve sıcaklık 1,7 °C azalır."

    monkeypatch.setattr(assistant, "_call_gemini", fake_gemini)
    body = scenario(prompt="300 ağaç dikersek ne olur?").json()
    assert body["generation_method"] == "rule_based" and body["llm_rejected"]["reason"] == "ungrounded_numbers"
    assert "51" in body["llm_rejected"]["values"] and "51" not in body["reply"]
    assert "**Hesaplanan etkiler (tahmin)**" in body["reply"]


def test_llm_scenario_reply_with_engine_numbers_is_kept(profiles, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key")

    def fake_gemini(prompt):
        if "senaryo ayrıştırıcısı" in prompt:
            return None
        return "**Hesaplanan etkiler (tahmin)**\n- 1. yılda ~1,2 t, 20. yılda ~6,8 t CO2/yıl ek karbon tutumu; ~14.700 m² dikim alanı."

    monkeypatch.setattr(assistant, "_call_gemini", fake_gemini)
    body = scenario(prompt="300 ağaç dikersek ne olur?").json()
    assert body["generation_method"] == "llm" and "llm_rejected" not in body


def test_grid_factor_not_applied_outside_turkey():
    rec = {"location_id": "35.68,139.76", "location_name": "Tokyo", "latitude": 35.68, "longitude": 139.76,
           "aqi": 30.0, "pm25": 10.0, "no2": 20.0, "temperature_c": 15.0, "wind_speed_ms": 3.0,
           "annual_solar_irradiance": 1400.0, "building_count": 300}
    sim = intervention_engine.simulate_what_if([rec], solar_buildings=5)
    ids = {c["id"] for c in sim["report"]["computed"]}
    assert "solar_energy" in ids and "solar_co2_avoided" not in ids
    assert any("Türkiye dışında" in n for n in sim["notes"])
