from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

from recommendations import generate_recommendations

load_dotenv()


def build_mock_assistant_reply(
    user_message: str,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a deterministic mock assistant response when LLM keys or inputs are unavailable."""
    clean_msg = (user_message or "").strip()
    trend = "decreasing"
    if isinstance(forecast_summary, dict):
        trend = str(forecast_summary.get("trend", trend))

    recs: list[dict[str, Any]] = []
    if isinstance(recommendations_summary, dict) and isinstance(
        recommendations_summary.get("recommendations"), list
    ):
        recs = recommendations_summary["recommendations"]
    else:
        mock_rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=2,
            force_mock=True,
        )
        recs = mock_rec_bundle.get("recommendations", [])

    top_titles = [str(item.get("title", "")).strip() for item in recs if item.get("title")]
    rec_text = ", ".join(top_titles[:2]) if top_titles else "yük kaydırma ve eşik izleme"

    reply = (
        f"[Mock Asistan] '{clean_msg}' sorusu için mevcut eğilim '{trend}' görünüyor. "
        f"Öne çıkan aksiyonlar: {rec_text}."
    )

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "reply": reply,
        "context_used": {
            "has_analysis": analysis_summary is not None,
            "has_forecast": forecast_summary is not None,
            "has_recommendations": len(recs) > 0,
        },
    }


def _build_assistant_prompt(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
) -> str:
    context_payload = {
        "analysis": analysis_summary or {"note": "mock_analysis_placeholder"},
        "forecast": forecast_summary or {"note": "mock_forecast_placeholder"},
        "recommendations": recommendations_summary or {"note": "mock_recommendations_placeholder"},
        "history": (history or [])[-6:],
        "user_message": user_message,
    }
    return (
        "Sen EcoTwin AI asistanısın. Verilen analiz, tahmin ve öneri bağlamına dayanarak "
        "kısa, net, Türkçe ve uygulanabilir yanıt ver. Bağlamda olmayan sayıları uydurma.\n"
        f"Bağlam ve Soru:\n{json.dumps(context_payload, ensure_ascii=False, default=str)}"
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
        text = getattr(response, "text", None)
        return text.strip() if isinstance(text, str) and text.strip() else None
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
                {
                    "role": "system",
                    "content": "Kısa, net, Türkçe ve veriye dayalı yanıt veren bir AI asistanısın.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
        )
        content = response.choices[0].message.content
        return content.strip() if isinstance(content, str) and content.strip() else None
    except Exception:
        return None


def ask_assistant(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
) -> dict[str, Any]:
    """
    Answer a user prompt grounded in module outputs and optional chat history.
    Falls back cleanly to mock mode when `force_mock=True` or no API key/response is available.
    """
    if not isinstance(user_message, str) or not user_message.strip():
        raise ValueError("user_message cannot be empty.")

    clean_message = user_message.strip()
    has_any_context = any(
        item is not None
        for item in (analysis_summary, forecast_summary, recommendations_summary)
    )

    if force_mock or not has_any_context:
        return build_mock_assistant_reply(
            user_message=clean_message,
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=recommendations_summary,
        )

    prompt = _build_assistant_prompt(
        user_message=clean_message,
        history=history,
        analysis_summary=analysis_summary,
        forecast_summary=forecast_summary,
        recommendations_summary=recommendations_summary,
    )

    if prefer_provider == "openai":
        providers = ["openai", "gemini"]
    else:
        providers = ["gemini", "openai"]

    for provider in providers:
        reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
        if reply_text:
            return {
                "status": "ok",
                "is_mock": False,
                "provider": provider,
                "reply": reply_text,
                "context_used": {
                    "has_analysis": analysis_summary is not None,
                    "has_forecast": forecast_summary is not None,
                    "has_recommendations": recommendations_summary is not None,
                },
            }

    fallback = build_mock_assistant_reply(
        user_message=clean_message,
        analysis_summary=analysis_summary,
        forecast_summary=forecast_summary,
        recommendations_summary=recommendations_summary,
    )
    fallback["note"] = "LLM anahtarı veya yanıtı bulunamadığı için mock asistan yanıtı döndürüldü."
    return fallback


if __name__ == "__main__":
    result = ask_assistant(
        user_message=" Önümüzdeki 5 gün için en kritik adım ne olmalı?",
        force_mock=True,
    )
    print("Mock assistant status:", result["status"], "| is_mock:", result["is_mock"])
    print("Reply:", result["reply"])