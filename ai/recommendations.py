from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _compute_topic_scores(analysis_summary: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Compute 0-100 scores for solar benefit, wind airflow openness, and pollution mitigation."""
    zones = []
    top_solar = []
    if isinstance(analysis_summary, dict):
        zones = analysis_summary.get("zones") or analysis_summary.get("records") or []
        top_solar = analysis_summary.get("top_solar") or analysis_summary.get("solar_rankings") or []

    # 1) Solar energy benefit score (0-100)
    solar_score = 78.0
    if isinstance(top_solar, list) and top_solar and isinstance(top_solar[0], dict):
        raw_solar = top_solar[0].get("suitability_score", solar_score)
        if raw_solar is not None:
            solar_score = float(raw_solar)
    solar_score = max(0.0, min(100.0, round(solar_score, 1)))

    # 2) Wind corridor / ventilation openness (0-100) & Pollution priority (0-100)
    if isinstance(zones, list) and zones and isinstance(zones[0], dict):
        winds = [float(z["wind_speed_ms"]) for z in zones if z.get("wind_speed_ms") is not None]
        risks = [float(z["eco_risk_score"]) for z in zones if z.get("eco_risk_score") is not None]
        aqis = [float(z["aqi"]) for z in zones if z.get("aqi") is not None]

        avg_wind = sum(winds) / len(winds) if winds else 2.2
        avg_risk = sum(risks) / len(risks) if risks else 55.0
        avg_aqi = sum(aqis) / len(aqis) if aqis else 110.0

        # Higher score = better airflow/openness; lower score = wind blocked / stagnant air risk
        wind_openness_score = max(0.0, min(100.0, round((avg_wind / 5.5) * 100.0, 1)))
        pollution_priority_score = max(
            0.0, min(100.0, round(0.6 * avg_risk + 0.4 * min(100.0, (avg_aqi / 200.0) * 100.0), 1))
        )
    else:
        wind_openness_score = 40.0
        pollution_priority_score = 65.0

    return [
        {
            "topic": "solar_energy_benefit",
            "label": "Güneş Enerjisi Kurulum Faydası",
            "score_0_100": solar_score,
            "rationale": "Uygun çatı alanı, ışınım değeri ve yıllık CO2 azaltım potansiyeline göre 0-100 puan.",
        },
        {
            "topic": "wind_corridor_openness",
            "label": "Rüzgar Akımı ve Havalanma Açıklığı",
            "score_0_100": wind_openness_score,
            "rationale": "Rüzgar hızı ve yapılaşma geçirgenliği; düşük skor rüzgarın kesilip hava birikimine işaret eder.",
        },
        {
            "topic": "air_pollution_mitigation_priority",
            "label": "Hava Kirliliği İyileştirme Önceliği",
            "score_0_100": pollution_priority_score,
            "rationale": "AQI, PM2.5, NO2 ve eko-risk seviyesine göre müdahale aciliyeti (0-100).",
        },
    ]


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

    catalog: list[dict[str, Any]] = [
        {
            "id": "rec-1",
            "topic": "wind_corridor_and_urbanization",
            "title": "Rüzgar Akımı Kesilmesini ve Çarpık Kentleşmeyi Önleme",
            "action": (
                "Rüzgar hızının düşük kaldığı ve yoğun/çarpık yapılaşmanın hava akımını kestiği bölgelerde "
                "hakim rüzgar yönünü tıkayan yüksek ve bitişik bloklaşmayı sınırla; bina kademelendirmesi ve açık havalanma koridorları oluştur."
            ),
            "estimated_impact": "Durgun hava cebi ve kirletici birikiminde %15-25 azalma",
            "priority": "high",
        },
        {
            "id": "rec-2",
            "topic": "air_pollution_reduction",
            "title": "AQI / PM2.5 / NO2 Oranlarına Göre Kirlilik İyileştirme",
            "action": (
                "Yüksek kirlilik ve risk skoru görülen bölgelerde ağır/eski emisyonlu araç trafiğini sınırla, "
                "sanayi ve kavşak noktalarında filtreleme ile yoğun yapraklı tampon yeşil kuşaklar kur."
            ),
            "estimated_impact": "PM2.5 ve NO2 piklerinde %12-20 düşüş",
            "priority": "high",
        },
        {
            "id": "rec-3",
            "topic": "solar_energy_deployment",
            "title": "Güneş Enerjisi Uygunluk Skoruna Göre GES Kurulumu",
            "action": (
                "Güneş enerjisi uygunluk puanı yüksek geniş çatı ve tesis alanlarında güneş enerjisi kurulumunu "
                "önceliklendirerek şebeke yükünü ve karbon emisyonunu azalt."
            ),
            "estimated_impact": "Yüksek CO2 azaltımı ve temiz enerji üretimi",
            "priority": "medium" if trend == "decreasing" else "high",
        },
    ]

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "trend": trend,
        "topic_scores": topic_scores,
        "urban_airflow_assessment": (
            "Rüzgar hızı düşükken yoğun yapılaşmaya çarpan hava akımı yavaşlar ve kirleticiler "
            "bölgede birikebilir; çarpık kentleşme yerine rüzgar koridorları ve dengeli yapı yoğunluğu gerekir."
        ),
        "recommendations": catalog[: max(1, max_items)],
    }


def _build_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    topic_scores: list[dict[str, Any]],
    max_items: int,
) -> str:
    payload = {
        "analysis": analysis_summary or {"note": "no_analysis_provided"},
        "forecast": forecast_summary or {"note": "no_forecast_provided"},
        "baseline_topic_scores": topic_scores,
        "max_items": max_items,
    }
    return (
        "Sen EcoTwin AI çevre ve kentsel planlama asistanısın. Verilen analiz ve tahmin verilerine göre:\n"
        "1) Her konu için 0-100 arası puan ve kısa açıklama ver: güneş enerjisi kurulum faydası, "
        "rüzgar akımı/havalanma açıklığı ve hava kirliliği iyileştirme önceliği.\n"
        "2) Rüzgarın hızı/akışının yapılaşmaya çarparak kesilmesinin nasıl kirli hava birikimine yol açtığını "
        "ve çarpık kentleşmenin nasıl önleneceğini açıkla.\n"
        "3) Hava kirliliği oranlarına (AQI, PM2.5, NO2, risk skoru) göre somut iyileştirme önerileri üret.\n"
        "Sadece aşağıdaki şemaya uyan geçerli bir JSON döndür:\n"
        '{"topic_scores": [{"topic": "...", "label": "...", "score_0_100": 0, "rationale": "..."}], '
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
    Produce 0-100 topic scores, airflow/urbanization assessment, and pollution/solar recommendations.
    Falls back cleanly to mock recommendations if `force_mock=True` or no API key/response is available.
    """
    bounded_max = max(1, min(max_items, 10))
    topic_scores = _compute_topic_scores(analysis_summary)

    if force_mock or (analysis_summary is None and forecast_summary is None):
        return build_mock_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=bounded_max,
        )

    prompt = _build_prompt(analysis_summary, forecast_summary, topic_scores, bounded_max)

    providers: list[str]
    if prefer_provider == "gemini":
        providers = ["gemini", "openai"]
    elif prefer_provider == "openai":
        providers = ["openai", "gemini"]
    else:
        providers = ["gemini", "openai"]

    for provider in providers:
        raw_out = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
        parsed = _parse_llm_payload(raw_out)
        if parsed:
            return {
                "status": "ok",
                "is_mock": False,
                "provider": provider,
                "topic_scores": parsed.get("topic_scores") or topic_scores,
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


if __name__ == "__main__":
    sample = generate_recommendations(force_mock=True, max_items=3)
    print("Mock recommendations status:", sample["status"], "| is_mock:", sample["is_mock"])
    print("Topic scores:", sample["topic_scores"])
    for item in sample["recommendations"]:
        print(item)