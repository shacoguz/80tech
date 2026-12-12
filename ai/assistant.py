from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv

from intervention_engine import optimize_interventions, simulate_what_if
from recommendations import generate_recommendations

load_dotenv()

INTENT_OPTIONS: list[dict[str, str]] = [
    {"id": "new_house", "label": "Yeni ev / konut yapmak"},
    {"id": "retrofit_house", "label": "Var olan evi iyileştirmek"},
    {"id": "garden_landscape", "label": "Bahçe / dış alan bitkilendirmek"},
    {"id": "indoor_balcony", "label": "Ev içi / balkon düzenlemek"},
]


def _extract_records_from_analysis(analysis_summary: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    if not isinstance(analysis_summary, dict):
        return None
    zones = analysis_summary.get("zones")
    if isinstance(zones, list) and zones and all(isinstance(z, dict) for z in zones):
        return zones
    return None


def _run_decision_support_if_requested(
    user_message: str,
    analysis_summary: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    lower = (user_message or "").lower()
    records = _extract_records_from_analysis(analysis_summary)

    tree_match = re.search(r"(\d+)\s*(?:ağaç|agac)", lower)
    solar_match = re.search(r"(\d+)\s*(?:bina|binaya|çatı|cati).*(?:ges|güneş|gunes|panel)", lower)
    close_traffic = any(
        k in lower
        for k in ("trafiğe kapat", "trafige kapat", "araç trafiği", "arac trafigi", "yayalaştır", "yayalastir")
    )
    wants_opt = any(
        k in lower
        for k in ("hangi mahalleye", "öncelik", "oncelik", "optimiz", "bütçe", "butce", "müdahale", "mudahale")
    )

    add_trees = (
        int(tree_match.group(1))
        if tree_match
        else (500 if ("ağaç" in lower or "agac" in lower) and ("ekle" in lower or "dik" in lower or "senaryo" in lower) else 0)
    )
    solar_buildings = (
        int(solar_match.group(1))
        if solar_match
        else (20 if ("güneş" in lower or "gunes" in lower or "panel" in lower) and ("koy" in lower or "kur" in lower or "senaryo" in lower) else 0)
    )

    result: dict[str, Any] = {}
    if any((add_trees > 0, solar_buildings > 0, close_traffic)):
        result["what_if"] = simulate_what_if(
            records=records,
            zone_index=0,
            add_trees=add_trees,
            solar_buildings=solar_buildings,
            close_street_traffic=close_traffic,
        )
    if wants_opt:
        result["optimization"] = optimize_interventions(records=records, budget_units=100.0)

    return result or None


def _build_initial_analysis_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    recommendations_summary: dict[str, Any] | None,
) -> str:
    compact_analysis: dict[str, Any] = {}
    if isinstance(analysis_summary, dict):
        compact_analysis = {
            "summary": analysis_summary.get("summary"),
            "zones": [
                {
                    "name": z.get("location_name"),
                    "aqi": z.get("aqi"),
                    "pm25": z.get("pm25"),
                    "wind_speed_ms": z.get("wind_speed_ms"),
                    "eco_risk_score": z.get("eco_risk_score"),
                }
                for z in (analysis_summary.get("zones") or [])[:3]
                if isinstance(z, dict)
            ],
        }

    payload = {
        "analysis": compact_analysis,
        "forecast_trend": (forecast_summary or {}).get("trend"),
        "scores": (recommendations_summary or {}).get("topic_scores"),
        "architectural_guidance": (recommendations_summary or {}).get("architectural_guidance"),
    }
    return (
        "Sen EcoTwin AI danışmanısın. ÇOK KISA ve ÖZ yaz (maksimum 150 kelime, uzun açıklama yapma).\n"
        "Şu 3 başlığı tek cümlelik/kısa maddelerle ver:\n"
        "1. **Özet & Puanlar:** Puanları ve temel sebebi 2-3 kısa maddede yaz.\n"
        "2. **Neye Elverişli / Ne Kurulur:** 2 kısa madde yaz.\n"
        "3. **Soru:** En sonda sadece 'Siz ise bu alanda ne yapmayı düşünüyorsunuz?' de.\n"
        f"Veri:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


def _build_chat_prompt(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    decision_support: dict[str, Any] | None = None,
) -> str:
    payload = {
        "analysis": analysis_summary or {},
        "forecast": forecast_summary or {},
        "recommendations": recommendations_summary or {},
        "decision_support": decision_support or {},
        "conversation_history": (history or [])[-8:],
        "latest_user_message": user_message,
    }
    return (
        "Sen EcoTwin AI kentsel ikiz ve ekolojik tasarım danışmanısın. Kısa, net ve doğrudan uygulanabilir cevap ver.\n"
        "KESİN KURALLAR:\n"
        "1. **Veriyi Kullanıcıya Sorma, Kendin Kullan:** Elimizde bu konumun canlı güneş yönü/açısı, güneş radyasyonu, rüzgâr yönü/hızı, hava kalitesi ve toprak verileri ZATEN VAR. Kullanıcıya asla 'güneş ne taraftan geliyor?', 'balkonun ne tarafa bakıyor?', 'çatı tipin ne?', 'kaç m²?' veya 'bütçen ne?' gibi sorular SORMA. Bağlamdaki verilere bakıp güneşin/rüzgârın yönünü kendin söyleyerek doğrudan öneri ver.\n"
        "2. **Simülasyon ve Optimizasyon Verisi Varsa Kullan:** `decision_support` içinde `what_if` veya `optimization` varsa, önce/sonra farklarını (risk, AQI, CO2 kazanımı veya öncelikli bölge/müdahale) net ve kısa şekilde aktar.\n"
        "3. **Ev İçi vs Dış Mekan Bitki Ayrımı:**\n"
        "   - Kullanıcı **ev içinde veya balkonda** bitki/iyileştirme istiyorsa: Ev tipi / saksıya uygun bitkiler öner (ör. hava temizleyici paşa kılıcı, barış çiçeği, kurdele çiçeği; güneş alan balkon için lavanta, biberiye).\n"
        "   - Kullanıcı **dışarıya, bahçeye veya arsaya** ekim/yapı istiyorsa: Dış mekâna uygun ağaç ve bitkiler öner (ör. ıhlamur, akçaağaç, gürgen, lavanta, biberiye, yağmur bahçesi) ve yeni ev yapılacaksa cephe yönü (Güney / Güney-Doğu) ile kat sınırını (2-3 kat) net belirt.\n"
        "4. **Kısa Tut:** Cevabı uzatma, en fazla 4-5 kısa maddeyle bitir. Bütçe, metrekare veya teknik sorgu açma; sadece en sonda tek cümleyle 'Başka bir planınız veya sormak istediğiniz bir şey var mı?' de.\n"
        "Bağlamda olmayan sensör verilerini uydurma; Türkçe yaz.\n"
        f"Sohbet Bağlamı:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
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
                    "content": "Elindeki canlı konum/güneş/rüzgâr/simülasyon verilerine göre doğrudan, kısa ve net öneri veren EcoTwin AI danışmanısın; kullanıcıya m², bütçe veya güneş yönü sormazsın.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
        )
        content = response.choices[0].message.content
        return content.strip() if isinstance(content, str) and content.strip() else None
    except Exception:
        return None


def _fallback_opening(rec_bundle: dict[str, Any]) -> str:
    scores = rec_bundle.get("topic_scores", [])
    score_lines = [
        f"- **{s.get('label')}:** {s.get('score_0_100')}/100 ({s.get('scoring_basis', '')})"
        for s in scores
        if s.get("label")
    ]
    return (
        "Bölge verilerini analiz ettim:\n"
        + "\n".join(score_lines)
        + "\n\n**Bu Alan Neye Elverişli & Neler Kurulabilir?**\n"
        "- Güneş enerjisi (GES) ve güney cepheli düşük katlı (2-3 kat) ekolojik konut\n"
        "- Rüzgâr koridorunu koruyan yeşil alan ve yerel bitkilendirme\n\n"
        "**Siz ise bu alanda ne yapmayı düşünüyorsunuz?**"
    )


def _fallback_chat(
    user_message: str,
    rec_bundle: dict[str, Any],
    decision_support: dict[str, Any] | None = None,
) -> str:
    if isinstance(decision_support, dict):
        lines: list[str] = []
        if isinstance(decision_support.get("what_if"), dict):
            lines.append(f"- **Senaryo Etkisi:** {decision_support['what_if'].get('summary', '')}")
        if isinstance(decision_support.get("optimization"), dict):
            lines.append(f"- **Öncelik & Optimizasyon:** {decision_support['optimization'].get('headline', '')}")
        if lines:
            return (
                "Canlı simülasyon ve optimizasyon sonuçları:\n"
                + "\n".join(lines)
                + "\n\nBaşka bir planınız veya sormak istediğiniz bir şey var mı?"
            )

    lower = user_message.lower()
    arch = rec_bundle.get("architectural_guidance", {}).get("new_construction", {})
    facing = arch.get("recommended_facing_direction", "Güney / Güney-Doğu")
    floors = arch.get("recommended_floor_count", "2 - 3 kat")

    if any(k in lower for k in ("ev içi", "ev ici", "içeri", "iceri", "oda", "salon", "balkon")):
        return (
            "Canlı konum verilerine göre güneş **Güney / Güney-Doğu** hattından güçlü geliyor ve hava kirliliği baskısı yüksek:\n"
            "- **Ev İçi Bitkiler:** Hava kalitesini dengelemek için paşa kılıcı, barış çiçeği ve kurdele çiçeği tercih edebilirsiniz.\n"
            "- **Balkon Bitkileri:** Güneş alan cepheye lavanta ve biberiye ekmenizi öneririm; hem sıcağa dayanıklıdır hem partikül tutar.\n"
            "- **Cephe & Havalandırma:** Güney cephede yazın gölgelik/perde kullanın, karşı cephelerden çapraz havalandırma sağlayın.\n\n"
            "Başka bir planınız veya sormak istediğiniz bir şey var mı?"
        )
    if any(k in lower for k in ("bahçe", "bahce", "dışarı", "disari", "arsa", "ağaç", "agac", "ek")):
        return (
            "Canlı konum ve toprak verilerine göre dış alan önerileri:\n"
            "- **Dış Mekân Ağaç & Bitkiler:** Hâkim rüzgâr yönüne rüzgârı tamamen kesmeyecek aralıklarla ıhlamur, akçaağaç veya gürgen; güneşli alanlara lavanta ve biberiye ekmenizi öneririm.\n"
            "- **Zemin:** Su geçirgen taş yollar ve yağmur bahçesi oluşturun.\n\n"
            "Başka bir planınız veya sormak istediğiniz bir şey var mı?"
        )
    return (
        f"Canlı konum verilerine göre bu alandaki planınız için temel özellikler:\n"
        f"- **Cephe Yönü:** Güneş bu konumda **{facing}** hattından en verimli geliyor; ana cepheyi buraya çevirin.\n"
        f"- **Kat & Yapı:** Hava koridorunu kapatmamak için **{floors}** ve komşu yapılara en az 12 m mesafe bırakın.\n"
        f"- **Bitkilendirme:** Dış bahçeye ıhlamur, akçaağaç ve lavanta; ev içine ise paşa kılıcı ve kurdele çiçeği yerleştirebilirsiniz.\n\n"
        "Başka bir planınız veya sormak istediğiniz bir şey var mı?"
    )


def start_assistant_session(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
) -> dict[str, Any]:
    """
    First turn of the chatbot: summarizes all data, states what the land/area
    is suitable for & what can be built, and asks the user what they plan to do.
    """
    rec_bundle = recommendations_summary
    if not isinstance(rec_bundle, dict) or not rec_bundle.get("recommendations"):
        rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=3,
            force_mock=force_mock,
        )

    if not force_mock:
        prompt = _build_initial_analysis_prompt(analysis_summary, forecast_summary, rec_bundle)
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {
                    "status": "ok",
                    "is_mock": False,
                    "provider": provider,
                    "reply": reply_text,
                    "suggested_intents": INTENT_OPTIONS,
                    "recommendations_summary": rec_bundle,
                }

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "reply": _fallback_opening(rec_bundle),
        "suggested_intents": INTENT_OPTIONS,
        "recommendations_summary": rec_bundle,
    }


def ask_assistant(
    user_message: str = "",
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
) -> dict[str, Any]:
    """
    Concise multi-turn interactive chatbot turn grounded directly in live sensor/location data
    and optional what-if/optimization engine outputs.
    """
    clean_message = (user_message or "").strip()
    if not clean_message:
        return start_assistant_session(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=recommendations_summary,
            prefer_provider=prefer_provider,
            force_mock=force_mock,
        )

    rec_bundle = recommendations_summary
    if not isinstance(rec_bundle, dict) or not rec_bundle.get("recommendations"):
        rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=3,
            force_mock=force_mock,
        )

    decision_support = _run_decision_support_if_requested(
        user_message=clean_message,
        analysis_summary=analysis_summary,
    )

    if not force_mock:
        prompt = _build_chat_prompt(
            user_message=clean_message,
            history=history,
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=rec_bundle,
            decision_support=decision_support,
        )
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {
                    "status": "ok",
                    "is_mock": False,
                    "provider": provider,
                    "reply": reply_text,
                    "suggested_intents": INTENT_OPTIONS,
                    "decision_support": decision_support,
                    "context_used": {
                        "has_analysis": analysis_summary is not None,
                        "has_forecast": forecast_summary is not None,
                        "has_recommendations": True,
                        "has_decision_support": decision_support is not None,
                        "history_turns": len(history or []),
                    },
                }

    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "reply": _fallback_chat(clean_message, rec_bundle, decision_support=decision_support),
        "suggested_intents": INTENT_OPTIONS,
        "decision_support": decision_support,
        "context_used": {
            "has_analysis": analysis_summary is not None,
            "has_forecast": forecast_summary is not None,
            "has_recommendations": True,
            "has_decision_support": decision_support is not None,
            "history_turns": len(history or []),
        },
    }


def run_interactive_cli() -> None:
    """Terminal üzerinden canlı kısa sohbet testi (çıkmak için 'q' yazın)."""
    from analyzer import analyze_environment
    from predictor import predict_series

    analysis = analyze_environment()
    forecast = predict_series(horizon_days=5)
    recs = generate_recommendations(analysis_summary=analysis, forecast_summary=forecast, force_mock=False)

    history: list[dict[str, str]] = []
    first = start_assistant_session(
        analysis_summary=analysis,
        forecast_summary=forecast,
        recommendations_summary=recs,
        force_mock=False,
    )
    print(f"\n[EcoTwin AI - {first['provider']}]:\n{first['reply']}\n")
    history.append({"role": "assistant", "content": first["reply"]})

    while True:
        user_in = input("Sen (çıkmak için q): ").strip()
        if not user_in or user_in.lower() in {"q", "quit", "exit"}:
            print("Sohbet sonlandırıldı.")
            break
        history.append({"role": "user", "content": user_in})
        resp = ask_assistant(
            user_message=user_in,
            history=history,
            analysis_summary=analysis,
            forecast_summary=forecast,
            recommendations_summary=recs,
            force_mock=False,
        )
        print(f"\n[EcoTwin AI - {resp['provider']}]:\n{resp['reply']}\n")
        history.append({"role": "assistant", "content": resp["reply"]})


if __name__ == "__main__":
    run_interactive_cli()