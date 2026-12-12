from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def build_mock_recommendations(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    max_items: int = 3,
) -> dict[str, Any]:
    """Generate deterministic mock recommendations when LLM keys or upstream inputs are absent."""
    trend = "decreasing"
    if isinstance(forecast_summary, dict):
        trend = str(forecast_summary.get("trend", trend))

    domain_hint = ""
    if isinstance(analysis_summary, dict):
        domain_hint = str(analysis_summary.get("metric_name") or analysis_summary.get("domain") or "").strip()

    prefix = f"[{domain_hint}] " if domain_hint else ""

    catalog: list[dict[str, Any]] = [
        {
            "id": "rec-1",
            "title": f"{prefix}Tepe tüketim saatlerinde yük kaydırma",
            "action": "Yoğun saatlerdeki gereksiz yükleri veya işlemleri düşük yoğunluklu zaman dilimine kaydır.",
            "estimated_impact": "10-18% azalma",
            "priority": "high",
        },
        {
            "id": "rec-2",
            "title": f"{prefix}Anomali ve sapma eşik uyarısı tanımla",
            "action": "Tahmin bandının (upper_bound) üzerine çıkan günlük değerler için otomatik kontrol eşiği belirle.",
            "estimated_impact": "Erken müdahale",
            "priority": "medium",
        },
        {
            "id": "rec-3",
            "title": f"{prefix}Düşük verimli adımları sadeleştir",
            "action": "Eğilim 'increasing' ise en yüksek katkı veren kaynak kalemini öncelikli iyileştirme listesine al.",
            "estimated_impact": "8-15% verimlilik",
            "priority": "high" if trend == "increasing" else "medium",
        },
    ]

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "trend": trend,
        "recommendations": catalog[: max(1, max_items)],
    }


def _build_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    max_items: int,
) -> str:
    payload = {
        "analysis": analysis_summary or {"note": "mock_analysis_placeholder"},
        "forecast": forecast_summary or {"note": "mock_forecast_placeholder"},
        "max_items": max_items,
    }
    return (
        "Aşağıdaki analiz ve tahmin verisine göre kısa, uygulanabilir ve ölçülebilir öneriler üret. "
        "Yalnızca şu JSON şemasına uyan geçerli bir JSON döndür:\n"
        '{"recommendations": [{"id": "rec-1", "title": "...", "action": "...", "estimated_impact": "...", "priority": "high|medium|low"}]}\n'
        f"Veri:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


def _call_gemini(prompt: str) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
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


def _parse_llm_json(raw_text: str | None) -> list[dict[str, Any]] | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = [line for line in cleaned.splitlines() if not line.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
        items = parsed.get("recommendations") if isinstance(parsed, dict) else None
        if isinstance(items, list) and len(items) > 0:
            return items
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
    Produce actionable recommendations from analysis and forecast outputs.
    Falls back to mock recommendations cleanly if `force_mock=True` or no API key/response is available.
    """
    bounded_max = max(1, min(max_items, 10))
    if force_mock or (analysis_summary is None and forecast_summary is None):
        return build_mock_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=bounded_max,
        )

    prompt = _build_prompt(analysis_summary, forecast_summary, bounded_max)

    providers: list[str]
    if prefer_provider == "gemini":
        providers = ["gemini", "openai"]
    elif prefer_provider == "openai":
        providers = ["openai", "gemini"]
    else:
        providers = ["gemini", "openai"]

    for provider in providers:
        raw_out = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
        parsed_items = _parse_llm_json(raw_out)
        if parsed_items:
            return {
                "status": "ok",
                "is_mock": False,
                "provider": provider,
                "recommendations": parsed_items[:bounded_max],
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
    for item in sample["recommendations"]:
        print(item)