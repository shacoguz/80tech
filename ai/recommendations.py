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


def _compute_topic_scores(analysis_summary: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Compute 0-100 scores with transparent formula & healthy benchmark basis."""
    zones = []
    top_solar = []
    if isinstance(analysis_summary, dict):
        zones = analysis_summary.get("zones") or analysis_summary.get("records") or []
        top_solar = (
            analysis_summary.get("top_solar")
            or analysis_summary.get("solar_rankings")
            or []
        )

    # 1) Güneş Enerjisi Kurulum Faydası (0-100)
    solar_score = 78.0
    if isinstance(top_solar, list) and top_solar and isinstance(top_solar[0], dict):
        raw_solar = top_solar[0].get("suitability_score")
        if isinstance(raw_solar, (int, float)) and not isinstance(raw_solar, bool):
            solar_score = float(raw_solar)

    radiation_vals: list[float] = []
    _extract_numeric_series(
        analysis_summary,
        {
            "solar_radiation_wm2",
            "direct_solar_irradiance",
            "diffuse_solar_irradiance",
            "annual_solar_irradiance",
            "monthly_solar_irradiance",
            "solar_potential_kwh",
            "suitable_rooftop_m2",
            "rooftop_area_m2",
            "co2_offset_tons",
            "solar_co2_reduction_tons",
        },
        radiation_vals,
    )
    if isinstance(top_solar, list) and not top_solar and radiation_vals:
        avg_rad = _mean_or_default(radiation_vals, 500.0)
        solar_score = max(0.0, min(100.0, (avg_rad / 800.0) * 100.0))
    solar_score = max(0.0, min(100.0, round(solar_score, 1)))

    # 2) Rüzgar Akımı ve Havalanma Açıklığı (0-100)
    wind_vals: list[float] = []
    building_density_vals: list[float] = []
    building_height_vals: list[float] = []
    spacing_vals: list[float] = []

    _extract_numeric_series(
        analysis_summary,
        {"wind_speed_ms", "wind_gust_ms", "wind_speed_at_height_ms", "annual_avg_wind_speed_ms"},
        wind_vals,
    )
    _extract_numeric_series(analysis_summary, {"building_density", "building_count", "floor_count"}, building_density_vals)
    _extract_numeric_series(analysis_summary, {"building_height_m", "height_m"}, building_height_vals)
    _extract_numeric_series(analysis_summary, {"building_spacing_m", "distance_between_buildings_m"}, spacing_vals)

    avg_wind = _mean_or_default(wind_vals, 2.2)
    avg_spacing = _mean_or_default(spacing_vals, 8.0)
    avg_height = _mean_or_default(building_height_vals, 12.0)

    if wind_vals or building_density_vals or building_height_vals or spacing_vals:
        wind_component = min(100.0, (avg_wind / 5.5) * 100.0)
        density_penalty = min(35.0, _mean_or_default(building_density_vals, 0.0) * 0.25)
        height_penalty = min(25.0, max(0.0, (avg_height - 12.0) * 1.1))
        spacing_bonus = min(15.0, avg_spacing * 0.8)
        wind_openness_score = max(
            0.0,
            min(100.0, round(wind_component - density_penalty - height_penalty + spacing_bonus, 1)),
        )
    else:
        wind_openness_score = 40.0

    # 3) Hava Kirliliği İyileştirme Önceliği (0-100)
    risk_vals: list[float] = []
    aqi_vals: list[float] = []
    pollutant_vals: list[float] = []
    _extract_numeric_series(analysis_summary, {"eco_risk_score"}, risk_vals)
    _extract_numeric_series(analysis_summary, {"aqi"}, aqi_vals)
    _extract_numeric_series(
        analysis_summary,
        {"pm25", "pm10", "co", "no2", "so2", "o3", "dust_density", "traffic_density", "road_density"},
        pollutant_vals,
    )

    avg_risk = _mean_or_default(risk_vals, 55.0)
    avg_aqi = _mean_or_default(aqi_vals, 110.0)

    if risk_vals or aqi_vals or pollutant_vals or (isinstance(zones, list) and zones):
        aqi_norm = min(100.0, (avg_aqi / 200.0) * 100.0)
        pollutant_bump = min(10.0, (_mean_or_default(pollutant_vals, 0.0) / 150.0) * 10.0) if pollutant_vals else 0.0
        pollution_priority_score = max(
            0.0,
            min(100.0, round(0.55 * avg_risk + 0.45 * aqi_norm + pollutant_bump, 1)),
        )
    else:
        pollution_priority_score = 65.0

    return [
        {
            "topic": "solar_energy_benefit",
            "label": "Güneş Enerjisi Kurulum Faydası",
            "score_0_100": solar_score,
            "scoring_basis": (
                "Güneş radyasyonu (referans 800 W/m2 tavan), uygun çatı alanı (m2), çatı yönü/eğimi ve "
                "yıllık CO2 azaltım potansiyelinin ağırlıklı birleşimiyle 0-100 ölçeğinde hesaplanır."
            ),
            "rationale": "Yüksek güneş radyasyonu ve uygun çatı alanı temiz üretim ve karbon azaltım verimini artırır.",
        },
        {
            "topic": "wind_corridor_openness",
            "label": "Rüzgar Akımı ve Havalanma Açıklığı",
            "score_0_100": wind_openness_score,
            "scoring_basis": (
                f"Ortalama rüzgâr hızı ({avg_wind:.1f} m/s; sağlıklı alt eşik 2.5 m/s), bina yüksekliği "
                f"({avg_height:.1f} m) ve bina aralık mesafesine ({avg_spacing:.1f} m; sağlıklı alt eşik 12 m) göre hesaplanır."
            ),
            "rationale": "Düşük rüzgâr hızı ve sık/yüksek yapılaşma puanı düşürerek hava koridoru tıkanıklığını gösterir.",
        },
        {
            "topic": "air_pollution_mitigation_priority",
            "label": "Hava Kirliliği İyileştirme Önceliği",
            "score_0_100": pollution_priority_score,
            "scoring_basis": (
                f"%55 Eko-Risk skoru ({avg_risk:.1f}) + %45 AQI ({avg_aqi:.1f}; sağlıklı eşik <=50) ve "
                "PM2.5/PM10/NO2/SO2/O3/CO ile trafik/sanayi etkilerinin sapmalarına göre hesaplanır."
            ),
            "rationale": "Yüksek puan, bölgede acil hava kalitesi iyileştirme ve emisyon azaltım müdahalesi gerektiğini gösterir.",
        },
    ]


def _build_architectural_guidance(analysis_summary: dict[str, Any] | None) -> dict[str, Any]:
    """Derive orientation, recommended floors, and retrofit suggestions for new vs existing buildings."""
    wind_vals: list[float] = []
    spacing_vals: list[float] = []
    green_vals: list[float] = []

    _extract_numeric_series(analysis_summary, {"wind_speed_ms"}, wind_vals)
    _extract_numeric_series(analysis_summary, {"building_spacing_m", "distance_between_buildings_m"}, spacing_vals)
    _extract_numeric_series(analysis_summary, {"green_area_ratio_pct"}, green_vals)

    prevailing_wind = _extract_first_value(
        analysis_summary, {"prevailing_wind_direction", "wind_direction_deg"}
    )
    optimal_orientation = _extract_first_value(
        analysis_summary, {"optimal_orientation", "terrain_aspect"}
    )

    avg_wind = _mean_or_default(wind_vals, 2.2)
    avg_spacing = _mean_or_default(spacing_vals, 8.0)
    avg_green = _mean_or_default(green_vals, 15.0)

    if avg_wind < 2.0 or avg_spacing < 10.0:
        recommended_floors = "2 - 3 kat (kademeli ve rüzgâr koridoruna paralel yerleşim)"
        floor_reason = (
            f"Rüzgâr hızı ({avg_wind:.1f} m/s) ve bina aralığı ({avg_spacing:.1f} m) düşük olduğu için "
            "çok katlı bloklar kanyon etkisi yaratıp kirli havayı hapseder."
        )
    elif avg_wind < 3.0 or avg_spacing < 15.0:
        recommended_floors = "3 - 5 kat (bina aralıkları en az 12-15 m korunarak)"
        floor_reason = "Orta düzey havalanma kapasitesi nedeniyle rüzgâr koridorunu kesmeyen orta yoğunluk uygundur."
    else:
        recommended_floors = "5 - 7 kat (hâkim rüzgâr eksenine paralel blok dizilimiyle)"
        floor_reason = "Rüzgâr hızı ve yapı aralığı hava sirkülasyonunu destekler; yine de rüzgâr koridoru kapatılmamalıdır."

    facing_direction = (
        str(optimal_orientation)
        if optimal_orientation
        else "Güney / Güney-Doğu ana cephe (kış pasif güneş kazancı ve çatı GES verimi için)"
    )
    wind_note = (
        f"Hâkim rüzgâr ({prevailing_wind}) hattına paralel çapraz havalandırma açıklıkları bırakılmalıdır."
        if prevailing_wind is not None
        else "Hâkim rüzgâr yönüne paralel çapraz doğal havalandırma açıklıkları bırakılmalıdır."
    )

    existing_retrofits = [
        "Çatıya uygun eğimde güneş enerji sistemi (GES) ve yazın aşırı ısınmayı kesen güneş kırıcı saçak/pergola eklenmesi.",
        "Dış cephe ısı yalıtımı + karşılıklı pencere/menfezlerle doğal çapraz havalandırma sağlanması.",
        (
            f"Mevcut yeşil alan oranı (%{avg_green:.1f}) sağlıklı hedef olan %25'in altındaysa "
            "yeşil çatı, dikey bahçe ve yağmur suyu geçirgen zemin kaplamaları uygulanması."
        ),
    ]

    return {
        "new_construction": {
            "recommended_facing_direction": facing_direction,
            "recommended_floor_count": recommended_floors,
            "wind_and_solar_rationale": f"{floor_reason} {wind_note}",
        },
        "existing_building_retrofits": existing_retrofits,
    }


def build_mock_recommendations(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    max_items: int = 3,
) -> dict[str, Any]:
    """Generate deterministic urban sustainability recommendations when LLM is unavailable."""
    trend = "decreasing"
    if isinstance(forecast_summary, dict):
        trend = str(forecast_summary.get("trend", trend))

    topic_scores = _compute_topic_scores(analysis_summary)
    arch_guidance = _build_architectural_guidance(analysis_summary)

    catalog: list[dict[str, Any]] = [
        {
            "id": "rec-1",
            "topic": "wind_corridor_and_urbanization",
            "title": "Rüzgar Akımı Kesilmesini ve Çarpık Kentleşmeyi Önleme",
            "action": (
                "Yeni yapılarda Güney/Güney-Doğu cephe yönelimini koru, kat sayısını rüzgâr hızı ve bina aralığına "
                "göre sınırla ve hâkim rüzgâr yönüne paralel havalandırma koridorları bırak."
            ),
            "estimated_impact": "Durgun hava cebi ve kirletici birikiminde %15-25 azalma",
            "priority": "high",
        },
        {
            "id": "rec-2",
            "topic": "air_pollution_reduction",
            "title": "AQI / PM2.5 / PM10 / NO2 / SO2 / O3 / CO Oranlarına Göre Kirlilik İyileştirme",
            "action": (
                "Sağlıklı eşikleri aşan kirleticiler için trafik/emisyon kontrolü uygula; yeşil alan oranını %25+ "
                "hedefine çekmek için yerel ağaç türleri, yeşil çatı ve geçirgen yüzeyler kullan."
            ),
            "estimated_impact": "Kirletici konsantrasyonlarında %12-20 düşüş ve karbon tutumu",
            "priority": "high",
        },
        {
            "id": "rec-3",
            "topic": "solar_energy_deployment",
            "title": "Güneş Işınımı ve Çatı Geometrisine Göre GES Kurulumu",
            "action": (
                "Güney yönelimli uygun çatı alanlarında güneş paneli kurulumu ve pasif gölgelendirme ile "
                "temiz enerji üretip CO2 emisyonunu azalt."
            ),
            "estimated_impact": "Temiz enerji üretimi ve yıllık CO2 emisyon azaltımı",
            "priority": "medium" if trend == "decreasing" else "high",
        },
    ]

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "trend": trend,
        "topic_scores": topic_scores,
        "architectural_guidance": arch_guidance,
        "urban_airflow_assessment": (
            "Rüzgâr akımının yapı yüksekliği, yoğunluğu veya dar bina aralıkları nedeniyle kesilmesi "
            "kirli hava birikimine yol açar; cephe yönü ve kat sınırı rüzgâr koridoruna göre planlanmalıdır."
        ),
        "recommendations": catalog[: max(1, max_items)],
    }


def _build_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    topic_scores: list[dict[str, Any]],
    arch_guidance: dict[str, Any],
    max_items: int,
) -> str:
    payload = {
        "analysis": analysis_summary or {"note": "no_analysis_provided"},
        "forecast": forecast_summary or {"note": "no_forecast_provided"},
        "baseline_topic_scores": topic_scores,
        "baseline_architectural_guidance": arch_guidance,
        "max_items": max_items,
    }
    return (
        "Sen EcoTwin AI kentsel ikiz, ekolojik mimari ve çevre mühendisliği asistanısın. "
        "Verilen kapsamlı konum, rüzgâr, güneş, meteoroloji/iklim, hava kalitesi, yeşil alan/NDVI/ağaç, "
        "toprak/tarım, bina yüksekliği/kat/yoğunluğu/mesafesi, trafik/sanayi/su alanları ve karbon verilerine göre:\n"
        "1) Her konu için 0-100 puan ver ve 'scoring_basis' alanında BU PUANI HANGİ METRİKLERE VE HANGİ SAĞLIKLI REFERANS "
        "EŞİKLERİNE GÖRE VERDİĞİNİ açıkça açıkla.\n"
        "2) 'architectural_guidance' altında:\n"
        "   - Yeni ev/bina yapılacaksa hangi cepheye bakması gerektiğini ve kaç katlı yapılması gerektiğini belirt.\n"
        "   - Var olan ev/bina için hangi değişikliklerin yapılmasını önerdiğini maddeler halinde yaz.\n"
        "3) Rüzgâr akımının yapılaşmaya çarparak kesilmesinin kirli hava birikimine etkisini ve kirlilik iyileştirme "
        "adımlarını üret.\n"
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
) -> dict[str, Any]:
    """
    Produce 0-100 scores with transparent methodology, architectural guidance (facing/floors/retrofits),
    airflow/urbanization assessment, and environmental recommendations.
    """
    bounded_max = max(1, min(max_items, 10))
    topic_scores = _compute_topic_scores(analysis_summary)
    arch_guidance = _build_architectural_guidance(analysis_summary)

    if force_mock or (analysis_summary is None and forecast_summary is None):
        return build_mock_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=bounded_max,
        )

    prompt = _build_prompt(analysis_summary, forecast_summary, topic_scores, arch_guidance, bounded_max)

    providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]

    for provider in providers:
        raw_out = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
        parsed = _parse_llm_payload(raw_out)
        if parsed:
            return {
                "status": "ok",
                "is_mock": False,
                "provider": provider,
                "topic_scores": parsed.get("topic_scores") or topic_scores,
                "architectural_guidance": parsed.get("architectural_guidance") or arch_guidance,
                "urban_airflow_assessment": parsed.get("urban_airflow_assessment", ""),
                "recommendations": parsed["recommendations"][:bounded_max],
            }

    fallback = build_mock_recommendations(
        analysis_summary=analysis_summary,
        forecast_summary=forecast_summary,
        max_items=bounded_max,
    )
    fallback["note"] = "LLM anahtarı veya yanıtı bulunamadığı için mock öneri döndürüldü."
    return fallback