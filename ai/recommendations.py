from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _extract_numeric_series(data: Any, target_keys: set[str], out: list[float]) -> None:
    """Recursively collect numeric values matching any target key name."""
    if isinstance(data, dict):
        for k, v in data.items():
            key_norm = str(k).lower().strip()
            if key_norm in target_keys and isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(float(v))
            elif isinstance(v, (dict, list)):
                _extract_numeric_series(v, target_keys, out)
    elif isinstance(data, list):
        for item in data:
            _extract_numeric_series(item, target_keys, out)


def _extract_first_value(data: Any, target_keys: set[str]) -> Any:
    """Recursively find the first non-null value matching any target key."""
    if isinstance(data, dict):
        for k, v in data.items():
            if str(k).lower().strip() in target_keys and v is not None:
                return v
        for v in data.values():
            if isinstance(v, (dict, list)):
                found = _extract_first_value(v, target_keys)
                if found is not None:
                    return found
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                found = _extract_first_value(item, target_keys)
                if found is not None:
                    return found
    return None


def _mean_or_default(values: list[float], default: float) -> float:
    return sum(values) / len(values) if values else default


# Kullanım modları: her mod yalnızca ilgili verileri öne çıkarır (ayrı hesaplama motoru yok).
MODES = ("konut", "tarim", "belediye")
MODE_FOCUS: dict[str, list[str]] = {
    "konut": ["sunlight_and_shade", "air_quality", "humidity_and_wind", "green_space", "urban_density"],
    "tarim": ["solar_energy", "temperature", "precipitation", "humidity", "wind"],
    "belediye": ["urban_density", "green_space", "air_quality", "solar_energy", "building_heights", "shade"],
}
DATA_RULES = [
    "Hava kalitesi CAMS model verisidir (istasyon ölçümü değil).",
    "Bina yükseklikleri kayıtlı, kat sayısından hesaplanmış veya tahmini/varsayımsal olabilir.",
    "Gölgelenme geometrik simülasyondur (düz arazi, ağaç ve gerçek çatı biçimi yok).",
    "Yeşil alan oranı OSM kayıtlarına dayanır (uydu/NDVI değil).",
    "Gelecek tahminleri geçmiş ölçüm değildir.",
    "Eksik veri (null) sıfır değildir ve sağlıklı koşul olarak yorumlanmaz.",
    "Bulutluluğa bağlı güneşlenme süresi ile binalara bağlı geometrik güneş erişimi farklı büyüklüklerdir.",
    "Toprak, NDVI, trafik ve sanayi verisi yoktur; bunlar hakkında yorum yapılmaz.",
]


def _location_data(analysis_summary: dict[str, Any] | None) -> dict[str, Any]:
    """Adaptörün düz kaydı (açık alan adları). Yoksa analizdeki ilk bölge satırı."""
    if not isinstance(analysis_summary, dict):
        return {}
    data = analysis_summary.get("location_data")
    if isinstance(data, dict):
        return data
    zones = analysis_summary.get("zones") or []
    return zones[0] if zones and isinstance(zones[0], dict) else {}


def _num(data: dict[str, Any], key: str) -> float | None:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _clip(value: float) -> float:
    return max(0.0, min(100.0, round(value, 1)))


def _zone(analysis_summary: dict[str, Any] | None) -> dict[str, Any]:
    zones = (analysis_summary or {}).get("zones") or []
    return zones[0] if zones and isinstance(zones[0], dict) else {}


def _compute_topic_scores(analysis_summary: dict[str, Any] | None, mode: str = "konut") -> list[dict[str, Any]]:
    """0-100 konu puanları. Girdisi olmayan puan None döner (varsayılan değer kullanılmaz)."""
    d = _location_data(analysis_summary)
    zone = _zone(analysis_summary)
    solar_rank = ((analysis_summary or {}).get("solar_rankings") or [{}])[0] or {}
    scores: dict[str, dict[str, Any]] = {}

    # 1) Güneş enerjisi potansiyeli (uzun dönem yıllık ışınım; panel kurulumu zorunlu değil)
    annual = _num(d, "annual_solar_irradiance")
    scores["solar_energy_benefit"] = {
        "label": "Güneş Enerjisi Potansiyeli",
        "score_0_100": solar_rank.get("suitability_score"),
        "inputs": {"annual_solar_irradiance_kwh_m2": annual},
        "scoring_basis": "PVGIS uzun dönem yıllık yatay ışınım: 1000 kWh/m² = 0, 2000 kWh/m² = 100.",
        "data_kind": "long_term_average",
    }

    # 2) Rüzgâr akımı ve havalanma açıklığı (orijinal formül; eksik girdiler katkı vermez)
    wind = _num(d, "wind_speed_ms")
    density = _num(d, "building_density")
    avg_height = _num(d, "average_building_height_m")
    spacing = _num(d, "building_spacing_m")
    wind_score = None
    if wind is not None:
        wind_component = min(100.0, (wind / 5.5) * 100.0)
        density_penalty = min(35.0, density * 0.25) if density is not None else 0.0
        height_penalty = min(25.0, max(0.0, (avg_height - 12.0) * 1.1)) if avg_height is not None else 0.0
        spacing_bonus = min(15.0, spacing * 0.8) if spacing is not None else 0.0
        wind_score = _clip(wind_component - density_penalty - height_penalty + spacing_bonus)
    scores["wind_corridor_openness"] = {
        "label": "Rüzgâr Akımı ve Havalanma Açıklığı",
        "score_0_100": wind_score,
        "inputs": {"wind_speed_ms": wind, "buildings_per_ha": density, "average_building_height_m": avg_height,
                   "building_spacing_m": spacing},
        "scoring_basis": ("Anlık model rüzgâr hızı (5.5 m/s = 100), bina yoğunluğu (bina/ha × 0.25 ceza) ve ortalama "
                          "bina yüksekliği (12 m üzeri ceza). Bina aralığı verisi yoksa bonus eklenmez."),
        "data_kind": "current_model + osm_buildings (heights partly estimated)",
    }

    # 3) Hava kirliliği iyileştirme önceliği
    risk = zone.get("eco_risk_score")
    aqi = _num(d, "aqi")
    pollution = None
    if risk is not None and aqi is not None:
        pollution = _clip(0.55 * risk + 0.45 * min(100.0, aqi))
    elif aqi is not None:
        pollution = _clip(min(100.0, aqi))
    scores["air_pollution_mitigation_priority"] = {
        "label": "Hava Kirliliği İyileştirme Önceliği",
        "score_0_100": pollution,
        "inputs": {"eco_risk_score": risk, "aqi": aqi},
        "scoring_basis": "%55 EcoRisk + %45 Avrupa AQI (100 = 100). EcoRisk yoksa yalnızca AQI. Kaynak: CAMS model.",
        "data_kind": "current_model",
    }

    # 4) Güneş erişimi (geometrik bina gölgesi simülasyonu)
    access, daylight = _num(d, "sun_access_hours"), _num(d, "sampled_daylight_hours")
    scores["sunlight_access"] = {
        "label": "Binalara Göre Güneş Erişimi",
        "score_0_100": _clip(access / daylight * 100.0) if access is not None and daylight else None,
        "inputs": {"sun_access_hours": access, "sampled_daylight_hours": daylight},
        "scoring_basis": "Gün içinde binalarca engellenmeyen sürenin astronomik gündüze oranı (bulut hariç).",
        "data_kind": "geometric_simulation",
    }

    # 5) Yeşil alan yeterliliği (OSM kayıtlı)
    green = _num(d, "green_area_ratio_pct")
    scores["green_space_adequacy"] = {
        "label": "Kayıtlı Yeşil Alan Yeterliliği",
        "score_0_100": _clip(green / 25.0 * 100.0) if green is not None else None,
        "inputs": {"green_area_ratio_pct": green, "nearest_park_m": _num(d, "nearest_park_m")},
        "scoring_basis": ("OSM kayıtlı yeşil alan oranı; %25 sağlıklı hedef = 100. OSM'de kaydı olmayan yeşil "
                          "alanlar puanı olduğundan düşük gösterebilir."),
        "data_kind": "osm_recorded",
    }

    order = {
        "konut": ["sunlight_access", "air_pollution_mitigation_priority", "wind_corridor_openness",
                  "green_space_adequacy", "solar_energy_benefit"],
        "tarim": ["solar_energy_benefit"],  # rüzgâr: agri_assessment (kentsel yoğunluk kullanılmaz)
        "belediye": ["air_pollution_mitigation_priority", "green_space_adequacy", "solar_energy_benefit",
                     "wind_corridor_openness", "sunlight_access"],
    }[mode if mode in MODES else "konut"]
    out = []
    for topic in order:
        entry = scores[topic]
        if entry["score_0_100"] is None:
            entry["rationale"] = "Gerekli veri yok: puan üretilmedi (eksik veri sağlıklı kabul edilmez)."
        out.append({"topic": topic, "score_type": "heuristic", **entry})
    return out


def _level(value: float | None, rules: list[tuple[Any, str]]) -> str | None:
    if value is None:
        return None
    for condition, label in rules:
        if condition(value):
            return label
    return rules[-1][1]


def agri_assessment(analysis_summary: dict[str, Any] | None) -> dict[str, Any]:
    """Tarım modu: don, yağış, nem, rüzgâr, güneş. Toprak/bitki türü olmadan ürün uygunluğu veya
    sulama miktarı hesaplanmaz; yalnızca nitel düzeyler verilir."""
    d = _location_data(analysis_summary)
    temp, tmin = _num(d, "temperature_c"), _num(d, "temperature_min_forecast_c")
    rain7, rain_today = _num(d, "precipitation_forecast_7d_mm"), _num(d, "precipitation_today_forecast_mm")
    hum, wind = _num(d, "humidity_pct"), _num(d, "wind_speed_ms")
    gust, wind_max = _num(d, "wind_gust_max_forecast_ms"), _num(d, "wind_speed_max_forecast_ms")
    annual, daily, sunshine = (_num(d, "annual_solar_irradiance"), _num(d, "daily_ghi_kwh_m2"),
                               _num(d, "sunshine_duration_hours"))
    frost_basis = tmin if tmin is not None else temp
    return {
        "frost_risk": {
            "level": _level(frost_basis, [(lambda v: v <= 0, "high"), (lambda v: v <= 3, "medium"),
                                          (lambda v: True, "low")]),
            "values": {"temperature_c_now": temp, "temperature_min_forecast_c": tmin},
            "basis": "7 günlük tahmindeki en düşük sıcaklık: ≤0 °C yüksek, ≤3 °C orta (zemin donu olası).",
            "data_kind": "forecast + current model",
        },
        "precipitation": {
            "level": _level(rain7, [(lambda v: v < 5, "dry"), (lambda v: v <= 50, "moderate"),
                                    (lambda v: True, "wet")]),
            "values": {"precipitation_forecast_7d_mm": rain7, "precipitation_today_forecast_mm": rain_today},
            "basis": "7 günlük toplam yağış tahmini: <5 mm kuru, 5-50 mm orta, >50 mm yağışlı. Sulama miktarı "
                     "bitki ve toprak bilgisi olmadan hesaplanmaz.",
            "data_kind": "forecast",
        },
        "humidity": {
            "level": _level(hum, [(lambda v: v >= 85, "high"), (lambda v: v <= 30, "low"),
                                  (lambda v: True, "normal")]),
            "values": {"humidity_pct": hum, "temperature_c": temp},
            "basis": "Anlık bağıl nem: ≥85 % yüksek (ılık havada mantar hastalığı riski), ≤30 % düşük (buharlaşma).",
            "data_kind": "current model",
        },
        "wind": {
            "level": _level(max(v for v in (wind, gust) if v is not None) if (wind, gust) != (None, None) else None,
                            [(lambda v: v >= 15, "strong"), (lambda v: v >= 8, "moderate"),
                             (lambda v: True, "calm")]),
            "values": {"wind_speed_ms_now": wind, "wind_speed_max_forecast_ms": wind_max,
                       "wind_gust_max_forecast_ms": gust},
            "basis": "Anlık rüzgâr ve 7 günlük en yüksek hamle: ≥15 m/s kuvvetli, ≥8 m/s orta. Bina yoğunluğu kullanılmaz.",
            "data_kind": "current model + forecast",
        },
        "solar_energy": {
            "level": _level(annual, [(lambda v: v >= 1600, "high"), (lambda v: v >= 1300, "medium"),
                                     (lambda v: True, "low")]),
            "values": {"annual_solar_irradiance_kwh_m2": annual, "daily_ghi_kwh_m2_today": daily,
                       "sunshine_duration_hours_today": sunshine},
            "basis": "PVGIS uzun dönem yıllık yatay ışınım: ≥1600 yüksek, ≥1300 orta. Günlük değerler model tahminidir.",
            "data_kind": "long-term average + model",
        },
        "not_assessed": ["toprak", "NDVI", "ürün uygunluğu", "sulama miktarı"],
    }


def _build_architectural_guidance(analysis_summary: dict[str, Any] | None, mode: str = "konut") -> dict[str, Any] | None:
    """Yeni yapı yönü/kat ve mevcut yapı iyileştirmeleri. Tarım modunda üretilmez."""
    if mode == "tarim":
        return None
    d = _location_data(analysis_summary)
    wind = _num(d, "wind_speed_ms")
    density = _num(d, "building_density")
    green = _num(d, "green_area_ratio_pct")
    lat = _num(d, "latitude")

    if wind is None:
        recommended_floors = None
        floor_reason = "Rüzgâr verisi yok: kat önerisi üretilmedi."
    elif wind < 2.0 or (density is not None and density >= 3.0):
        recommended_floors = "2 - 3 kat (kademeli, rüzgâr koridoruna paralel yerleşim)"
        floor_reason = f"Rüzgâr hızı ({wind:.1f} m/s) düşük veya yapılaşma yoğun; yüksek bloklar kirli havayı hapsedebilir."
    elif wind < 3.0:
        recommended_floors = "3 - 5 kat (bina aralıkları korunarak)"
        floor_reason = f"Orta düzey havalanma ({wind:.1f} m/s): rüzgâr koridorunu kesmeyen orta yoğunluk uygundur."
    else:
        recommended_floors = "5 - 7 kat (hâkim rüzgâr eksenine paralel dizilim)"
        floor_reason = f"Rüzgâr hızı ({wind:.1f} m/s) havalanmayı destekler; koridor yine de kapatılmamalıdır."
    note = " Rüzgâr değeri anlık model verisidir; hâkim rüzgâr için uzun dönem veri yoktur."

    facing = None
    if lat is not None:
        facing = ("Güney / Güney-Doğu ana cephe (kuzey yarımkürede kış güneş kazancı için)" if lat >= 0
                  else "Kuzey / Kuzey-Doğu ana cephe (güney yarımküre)")
    retrofits = ["Güney cepheye yazın gölge sağlayan saçak/pergola, kışın güneşi engellemeyecek biçimde.",
                 "Dış cephe ısı yalıtımı ve karşılıklı pencerelerle doğal çapraz havalandırma."]
    if green is not None and green < 25.0:
        retrofits.append(f"Kayıtlı yeşil alan oranı %{green:.2f} (hedef %25): yeşil çatı, dikey bahçe, geçirgen zemin.")
    return {
        "new_construction": {
            "recommended_facing_direction": facing,
            "recommended_floor_count": recommended_floors,
            "wind_and_solar_rationale": floor_reason + note,
            "disclaimer": "Ön değerlendirmedir; mühendislik, zemin etüdü veya imar kararı değildir.",
        },
        "existing_building_retrofits": retrofits,
    }


def _rule(rid: str, topic: str, title: str, action: str, priority: str, based_on: dict[str, Any],
          impact: str = "Nitel etki; sayısal etki doğrulanmış bir modelle hesaplanmadı.") -> dict[str, Any]:
    return {"id": rid, "topic": topic, "title": title, "action": action, "estimated_impact": impact,
            "priority": priority, "based_on": based_on}


def _rule_based_recommendations(analysis_summary: dict[str, Any] | None, forecast_summary: dict[str, Any] | None,
                                mode: str) -> list[dict[str, Any]]:
    """Gerçek değerlere bağlı koşullu öneriler. Değer yoksa ilgili öneri üretilmez."""
    d = _location_data(analysis_summary)
    zone = _zone(analysis_summary)
    recs: list[dict[str, Any]] = []
    aqi, pm25, pm10 = _num(d, "aqi"), _num(d, "pm25"), _num(d, "pm10")
    wind, hum, temp = _num(d, "wind_speed_ms"), _num(d, "humidity_pct"), _num(d, "temperature_c")
    green, park = _num(d, "green_area_ratio_pct"), _num(d, "nearest_park_m")
    shade_ratio, annual = _num(d, "shade_ratio"), _num(d, "annual_solar_irradiance")
    built, density = _num(d, "built_up_ratio_pct"), _num(d, "building_density")

    if mode in ("konut", "belediye") and (aqi is not None or pm25 is not None):
        if (aqi or 0) > 40 or (pm25 or 0) > 15:  # Avrupa AQI: >40 orta ve üzeri
            prio = "high" if (aqi or 0) > 60 or (pm25 or 0) > 25 else "medium"
            action = ("Kirliliğin yüksek olduğu saatlerde (CAMS saatlik serisine bakın) havalandırmayı kısın, "
                      "iç mekânda HEPA filtre kullanın." if mode == "konut" else
                      "Isınma kaynaklı emisyon denetimi, temiz yakıt dönüşümü ve kirletici sıcak noktası izleme planı.")
            recs.append(_rule("rec-air", "air_quality", "Hava kalitesi sağlıklı eşiklerin üzerinde", action, prio,
                              {"aqi": aqi, "pm25_ugm3": pm25, "pm10_ugm3": pm10, "source": "CAMS model"}))
    if mode in ("konut", "tarim") and wind is not None:
        if mode == "konut" and wind < 2.5:
            recs.append(_rule("rec-wind", "humidity_and_wind", "Durgun hava: doğal havalandırmayı planlayın",
                              "Karşılıklı açıklıklarla çapraz havalandırma; nem birikimine karşı banyo/mutfak egzozu.",
                              "medium", {"wind_speed_ms": wind, "humidity_pct": hum}))
        gust = _num(d, "wind_gust_max_forecast_ms")
        if mode == "tarim" and ((gust is not None and gust >= 15) or wind >= 8):
            recs.append(_rule("rec-windbreak", "wind", "Kuvvetli rüzgâr tahmini: rüzgâr kıran ve sabitleme",
                              "Örtü, sera ve fide alanlarını sabitleyin; kalıcı rüzgâr kıran çit planlayın.",
                              "medium", {"wind_speed_ms": wind, "wind_gust_max_forecast_ms": gust,
                                         "data_kind": "current model + forecast"}))
    if mode == "konut" and hum is not None and hum >= 80:
        recs.append(_rule("rec-humidity", "humidity_and_wind", "Yüksek nem",
                          "Yoğuşma ve küf riskine karşı düzenli havalandırma ve ısı köprüsü yalıtımı.", "low",
                          {"humidity_pct": hum}))
    if mode == "tarim":
        tmin = _num(d, "temperature_min_forecast_c")
        if tmin is not None and tmin <= 0:
            recs.append(_rule("rec-frost", "temperature", "Don tahmini",
                              "Hassas bitkiler için örtü/sulama ile don koruması; ekim zamanlamasını erteleyin.",
                              "high", {"temperature_min_forecast_c": tmin, "data_kind": "forecast"}))
        rain = _num(d, "precipitation_forecast_7d_mm")
        if rain is not None:
            if rain < 5:
                recs.append(_rule("rec-irrigation", "precipitation", "Önümüzdeki 7 günde az yağış tahmini",
                                  "Sulama planlayın; buharlaşmayı azaltmak için sabah/akşam sulama.", "medium",
                                  {"precipitation_forecast_7d_mm": rain, "data_kind": "forecast"}))
            elif rain > 50:
                recs.append(_rule("rec-drainage", "precipitation", "Yüksek yağış tahmini",
                                  "Drenaj kanallarını kontrol edin; tarla işlerini yağış dışı günlere kaydırın.",
                                  "medium", {"precipitation_forecast_7d_mm": rain, "data_kind": "forecast"}))
        if hum is not None and temp is not None and hum >= 85 and temp >= 10:
            recs.append(_rule("rec-fungal", "humidity", "Nemli ve ılık koşullar",
                              "Mantar hastalıklarına karşı bitki aralığını ve havalanmayı artırın; izleme yapın.",
                              "low", {"humidity_pct": hum, "temperature_c": temp}))
    if mode in ("tarim", "belediye", "konut") and annual is not None:
        recs.append(_rule("rec-solar", "solar_energy", f"Yıllık güneş ışınımı {annual:.0f} kWh/m²",
                          {"konut": "Pasif güneş kazancı (güney cephe), güneşli su ısıtıcısı; isteğe bağlı çatı GES.",
                           "tarim": "Güneş ışınımı ürün planlaması ve güneş enerjili sulama pompası için kullanılabilir.",
                           "belediye": "Kamu binası çatılarında GES fizibilitesi; güneş erişimi yüksek alanlara öncelik."}[mode],
                          "medium" if annual >= 1400 else "low",
                          {"annual_solar_irradiance_kwh_m2": annual, "data_kind": "long_term_average (PVGIS)"}))
    if mode in ("konut", "belediye") and shade_ratio is not None:
        if shade_ratio >= 0.5:
            recs.append(_rule("rec-shade", "sunlight_and_shade", "Bina gölgesi gün ışığının çoğunu kesiyor",
                              "Açık renkli yüzeyler, ışık rafları; bitki seçiminde gölgeye dayanıklı türler.",
                              "medium", {"shade_ratio": shade_ratio, "data_kind": "geometric_simulation"}))
    if mode in ("konut", "belediye") and green is not None and green < 25.0:
        recs.append(_rule("rec-green", "green_space", f"Kayıtlı yeşil alan oranı %{green:.2f} (hedef %25)",
                          "Cep parkları, sokak ağaçlandırması, yeşil çatı ve geçirgen yüzeyler." if mode == "belediye"
                          else "Bahçe/balkon bitkilendirmesi; en yakın kayıtlı park "
                               + (f"{park:.0f} m." if park is not None else "yarıçap içinde yok."),
                          "high" if green < 10 else "medium",
                          {"green_area_ratio_pct": green, "nearest_park_m": park, "data_kind": "osm_recorded"}))
    if mode == "belediye" and built is not None:
        recs.append(_rule("rec-density", "urban_density", "Yapılaşma ve havalanma koridorları",
                          "Yoğun bölgelerde yeni yapılarda kat ve aralık sınırları; rüzgâr koridorlarını koruyun.",
                          "medium" if (density or 0) >= 3 else "low",
                          {"built_up_ratio_pct": built, "buildings_per_ha": density,
                           "average_building_height_m": _num(d, "average_building_height_m"),
                           "height_note": "yüksekliklerin çoğu tahmini olabilir"}))
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order[r["priority"]])
    if zone.get("eco_risk_score") is None:
        for r in recs:
            r.setdefault("note", "EcoRisk puanı yetersiz veri nedeniyle hesaplanamadı.")
    return recs


def build_mock_recommendations(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    max_items: int = 3,
    mode: str = "konut",
    data_is_mock: bool = False,
) -> dict[str, Any]:
    """Kural tabanlı öneriler (LLM yokken). Adı uyumluluk için korunmuştur; veriler gerçektir."""
    trend = forecast_summary.get("trend") if isinstance(forecast_summary, dict) else None
    recs = _rule_based_recommendations(analysis_summary, forecast_summary, mode)
    return {
        "status": "ok" if _location_data(analysis_summary) else "insufficient_data",
        "mode": mode,
        "generation_method": "rule_based",
        "provider": "rule_based",
        "is_mock": data_is_mock,
        "trend": trend,
        "topic_scores": _compute_topic_scores(analysis_summary, mode),
        "agri_assessment": agri_assessment(analysis_summary) if mode == "tarim" else None,
        "architectural_guidance": _build_architectural_guidance(analysis_summary, mode),
        "urban_airflow_assessment": (
            "Rüzgâr akımının yapı yüksekliği, yoğunluğu veya dar bina aralıkları nedeniyle kesilmesi kirli hava "
            "birikimine yol açabilir. Bu değerlendirme anlık model rüzgârına ve OSM bina verisine dayanır."
        ) if mode != "tarim" else None,
        "recommendations": recs[: max(1, max_items)],
        "data_notes": DATA_RULES,
    }


def _build_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    topic_scores: list[dict[str, Any]],
    arch_guidance: dict[str, Any] | None,
    max_items: int,
    mode: str = "konut",
) -> str:
    payload = {
        "mode": mode,
        "mode_focus": MODE_FOCUS.get(mode, []),
        "location_data": _location_data(analysis_summary),
        "eco_risk": {k: _zone(analysis_summary).get(k) for k in (
            "eco_risk_score", "risk_level", "eco_risk_data_coverage", "eco_risk_missing_components")},
        "forecast": forecast_summary or {"note": "no_forecast_provided"},
        "baseline_topic_scores": topic_scores,
        "baseline_architectural_guidance": arch_guidance,
        "max_items": max_items,
    }
    return (
        "Sen CityCo AI çevresel karar destek asistanısın. Kullanım modu: "
        f"{mode} (konut / tarim / belediye). Yalnızca bu modun odak konularına göre öneri üret.\n"
        "VERİ KURALLARI:\n- " + "\n- ".join(DATA_RULES) + "\n"
        "Verilmeyen sayıları uydurma; null değerleri 'veri yok' olarak belirt. Güneş paneli kurulumu zorunlu değildir.\n"
        "Sadece aşağıdaki şemaya uyan geçerli bir JSON döndür:\n"
        '{"topic_scores": [{"topic": "...", "label": "...", "score_0_100": 0, "scoring_basis": "...", "rationale": "..."}], '
        '"architectural_guidance": {"new_construction": {"recommended_facing_direction": "...", "recommended_floor_count": "...", "wind_and_solar_rationale": "..."}, "existing_building_retrofits": ["..."]}, '
        '"urban_airflow_assessment": "...", '
        '"recommendations": [{"id": "rec-1", "topic": "...", "title": "...", "action": "...", "estimated_impact": "...", "priority": "high|medium|low"}]}\n'
        f"Veri:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


def _call_gemini(prompt: str) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        response = client.models.generate_content(model=model_name, contents=prompt)
        return getattr(response, "text", None)
    except Exception:
        return None


def _call_openai(prompt: str) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=api_key)
        model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "Sadece geçerli JSON döndür."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        return response.choices[0].message.content
    except Exception:
        return None


def _parse_llm_payload(raw_text: str | None) -> dict[str, Any] | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = [line for line in cleaned.splitlines() if not line.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and isinstance(parsed.get("recommendations"), list) and parsed["recommendations"]:
            return parsed
    except Exception:
        return None
    return None


def generate_recommendations(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    max_items: int = 3,
    prefer_provider: str = "auto",
    force_mock: bool = False,
    mode: str = "konut",
    data_is_mock: bool = False,
) -> dict[str, Any]:
    """
    0-100 konu puanları, mimari öneriler ve çevresel öneriler üretir.

    force_mock=True: LLM çağrılmaz, gerçek veriye dayalı kural tabanlı sonuç döner (ad uyumluluk için korunur).
    generation_method (llm | rule_based) ile is_mock (örnek veri kullanımı) ayrı alanlardır.
    """
    mode = mode if mode in MODES else "konut"
    bounded_max = max(1, min(max_items, 10))
    rule_based = build_mock_recommendations(analysis_summary, forecast_summary, bounded_max, mode, data_is_mock)

    if force_mock or (analysis_summary is None and forecast_summary is None):
        return rule_based

    prompt = _build_prompt(analysis_summary, forecast_summary, rule_based["topic_scores"],
                           rule_based["architectural_guidance"], bounded_max, mode)
    providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
    for provider in providers:
        raw_out = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
        parsed = _parse_llm_payload(raw_out)
        if parsed:
            return {
                **rule_based,
                "generation_method": "llm",
                "provider": provider,
                "topic_scores": parsed.get("topic_scores") or rule_based["topic_scores"],
                "architectural_guidance": parsed.get("architectural_guidance") or rule_based["architectural_guidance"],
                "urban_airflow_assessment": parsed.get("urban_airflow_assessment", ""),
                "recommendations": parsed["recommendations"][:bounded_max],
                "rule_based_recommendations": rule_based["recommendations"],
            }

    rule_based["note"] = "LLM anahtarı veya yanıtı yok: gerçek veriye dayalı kural tabanlı öneriler döndürüldü."
    return rule_based
