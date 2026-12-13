from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv

from intervention_engine import build_jury_brief, optimize_interventions, simulate_what_if
from recommendations import generate_recommendations

load_dotenv()

INTENT_OPTIONS: list[dict[str, str]] = [
    {"id": "new_house", "label": "Yeni ev / konut yapmak"},
    {"id": "retrofit_house", "label": "Var olan evi iyileştirmek"},
    {"id": "garden_landscape", "label": "Bahçe / dış alan bitkilendirmek"},
    {"id": "indoor_balcony", "label": "Ev içi / balkon düzenlemek"},
]

SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "add_500_trees": {
        "label": "+500 Ağaç Dik",
        "add_trees": 500,
        "solar_buildings": 0,
        "close_street_traffic": False,
        "run_optimization": False,
    },
    "solar_20_buildings": {
        "label": "20 Binaya GES Kur",
        "add_trees": 0,
        "solar_buildings": 20,
        "close_street_traffic": False,
        "run_optimization": False,
    },
    "close_traffic": {
        "label": "Caddeyi Trafiğe Kapat",
        "add_trees": 0,
        "solar_buildings": 0,
        "close_street_traffic": True,
        "run_optimization": False,
    },
    "full_combo": {
        "label": "Tam Ekolojik Dönüşüm Paketi",
        "add_trees": 500,
        "solar_buildings": 20,
        "close_street_traffic": True,
        "run_optimization": True,
    },
    "optimize_budget": {
        "label": "Bütçeyle En Kritik Mahalleyi Optimize Et",
        "add_trees": 0,
        "solar_buildings": 0,
        "close_street_traffic": False,
        "run_optimization": True,
    },
}


def _extract_records_from_analysis(analysis_summary: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    if not isinstance(analysis_summary, dict):
        return None
    zones = analysis_summary.get("zones")
    if isinstance(zones, list) and zones and all(isinstance(z, dict) for z in zones):
        return zones
    return None


def _detect_target_zone_name(user_message: str, records: list[dict[str, Any]] | None) -> str | None:
    if not user_message or not records:
        return None
    lower_msg = user_message.lower()
    for rec in records:
        loc_name = str(rec.get("location_name") or "").strip()
        if not loc_name:
            continue
        first_token = loc_name.split()[0].lower()
        if loc_name.lower() in lower_msg or (len(first_token) >= 4 and first_token in lower_msg):
            return loc_name
    return None


def _extract_scenario_with_llm(
    user_message: str,
    zone_names: list[str],
) -> dict[str, Any] | None:
    """
    Use Gemini/OpenAI to parse ANY natural-language user scenario into structured
    simulation parameters + custom ecological actions (no hardcoded phrases).
    """
    if not user_message.strip():
        return None

    extraction_prompt = (
        "Sen EcoTwin AI senaryo ayrıştırıcısısın. Kullanıcının Türkçe senaryo cümlesini analiz et ve "
        "SADECE geçerli bir JSON objesi döndür (markdown veya açıklama yazma).\n"
        f"Mevcut bölgeler: {json.dumps(zone_names, ensure_ascii=False)}\n"
        "JSON şeması:\n"
        "{\n"
        '  "is_scenario_or_optimization": true,\n'
        '  "target_zone_name": "eşleşen bölge adı veya null",\n'
        '  "add_trees": 0,\n'
        '  "solar_buildings": 0,\n'
        '  "close_street_traffic": false,\n'
        '  "green_roof_pct_boost": 0.0,\n'
        '  "run_optimization": false,\n'
        '  "custom_actions": [\n'
        '    {"label": "kısa eylem adı", "aqi_drop": 8.0, "pm25_drop": 4.0, "no2_drop": 3.0, "co2_tons": 20.0}\n'
        "  ]\n"
        "}\n"
        "Kurallar:\n"
        "- Ağaç, GES/güneş paneli, trafik kapatma ve yeşil çatı dışındaki ekolojik fikirleri "
        "(ör. fabrika baca filtresi, elektrikli otobüs, bisiklet yolu, yağmur bahçesi, rüzgâr koridoru) "
        "`custom_actions` dizisine gerçekçi ve ölçülü etkilerle ekle.\n"
        "- Kullanıcı bütçe/öncelik/hangi mahalle soruyorsa `run_optimization: true` yap.\n"
        "- Mesaj sadece genel soru/sohbet ise `is_scenario_or_optimization: false` döndür.\n"
        f"Kullanıcı mesajı: {user_message}"
    )

    raw_reply = _call_gemini(extraction_prompt) or _call_openai(extraction_prompt)
    if not raw_reply:
        return None

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_reply.strip())
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _run_decision_support_if_requested(
    user_message: str,
    analysis_summary: dict[str, Any] | None = None,
    records: list[dict[str, Any]] | None = None,
    preset: str | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
    force_mock: bool = False,
) -> dict[str, Any] | None:
    active_records = records if (isinstance(records, list) and records) else _extract_records_from_analysis(analysis_summary)
    raw_lower = (user_message or "").lower()
    # "1.500" veya "1,500" gibi binlik ayraçlı sayıları tek sayıya çevir
    lower = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", raw_lower)

    add_trees = 0
    solar_buildings = 0
    close_traffic = False
    green_boost = 0.0
    wants_opt = False
    custom_actions: list[dict[str, Any]] = []

    if preset and preset in SCENARIO_PRESETS:
        cfg = SCENARIO_PRESETS[preset]
        add_trees = int(cfg["add_trees"])
        solar_buildings = int(cfg["solar_buildings"])
        close_traffic = bool(cfg["close_street_traffic"])
        wants_opt = bool(cfg["run_optimization"])
    else:
        zone_names = [str(r.get("location_name")) for r in (active_records or []) if r.get("location_name")]
        llm_plan = _extract_scenario_with_llm(user_message, zone_names) if not force_mock else None

        if isinstance(llm_plan, dict) and llm_plan.get("is_scenario_or_optimization"):
            add_trees = int(float(llm_plan.get("add_trees") or 0))
            solar_buildings = int(float(llm_plan.get("solar_buildings") or 0))
            close_traffic = bool(llm_plan.get("close_street_traffic"))
            green_boost = float(llm_plan.get("green_roof_pct_boost") or 0.0)
            wants_opt = bool(llm_plan.get("run_optimization"))
            raw_custom = llm_plan.get("custom_actions")
            if isinstance(raw_custom, list):
                custom_actions = [a for a in raw_custom if isinstance(a, dict)]
            if not target_zone_name and llm_plan.get("target_zone_name"):
                target_zone_name = str(llm_plan["target_zone_name"])
        else:
            tree_match = re.search(r"(\d+)\s*(?:tane\s*)?(?:ağaç|agac|fidan)", lower)
            solar_match = re.search(
                r"(\d+)\s*(?:tane\s*)?(?:bina\w*|çatı\w*|cati\w*)?\s*(?:ges|güneş\s*paneli|gunes\s*paneli|güneş|gunes|panel\w*)",
                lower,
            )
            green_match = re.search(
                r"(?:%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%)\s*(?:yeşil|yesil)|(?:yeşil|yesil)[^%\d]{0,15}(?:%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%)",
                lower,
            )
            close_traffic = any(
                k in lower
                for k in (
                    "trafiğe kapat",
                    "trafige kapat",
                    "trafiği kapat",
                    "trafigi kapat",
                    "trafiği azalt",
                    "trafigi azalt",
                    "araç trafiği",
                    "arac trafigi",
                    "yayalaştır",
                    "yayalastir",
                )
            )
            wants_opt = any(
                k in lower
                for k in ("hangi mahalleye", "öncelik", "oncelik", "optimiz", "bütçe", "butce", "müdahale", "mudahale")
            )
            add_trees = (
                int(tree_match.group(1))
                if tree_match
                else (
                    500
                    if any(w in lower for w in ("ağaç", "agac", "fidan"))
                    and any(v in lower for v in ("ekle", "dik", "senaryo"))
                    else 0
                )
            )
            solar_buildings = (
                int(solar_match.group(1))
                if solar_match
                else (
                    20
                    if any(w in lower for w in ("ges", "güneş", "gunes", "panel"))
                    and any(v in lower for v in ("koy", "kur", "ekle", "senaryo"))
                    else 0
                )
            )
            if green_match:
                raw_pct = next((g for g in green_match.groups() if g is not None), "0")
                green_boost = float(raw_pct.replace(",", "."))

    resolved_zone_name = target_zone_name or _detect_target_zone_name(user_message, active_records)

    result: dict[str, Any] = {}
    has_what_if = any((add_trees > 0, solar_buildings > 0, close_traffic, green_boost > 0, bool(custom_actions)))

    if has_what_if or wants_opt:
        sim = simulate_what_if(
            records=active_records,
            add_trees=add_trees if has_what_if else 500,
            solar_buildings=solar_buildings,
            close_street_traffic=close_traffic,
            green_roof_pct_boost=green_boost,
            custom_actions=custom_actions,
            target_zone_id=target_zone_id,
            target_zone_name=resolved_zone_name,
            prioritize_highest_risk=True,
        )
        result["what_if"] = sim
        result["chart_payload"] = sim.get("chart_payload")
        result["missing_fields"] = sim.get("missing_fields", [])
        result["data_completeness_pct"] = sim.get("data_completeness_pct", 100.0)

    if wants_opt:
        result["optimization"] = optimize_interventions(records=active_records, budget_units=budget_units)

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
        "Sen EcoTwin AI danışmanısın. ÇOK KISA ve ÖZ yaz (maksimum 120 kelime, uzun açıklama yapma).\n"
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
        "conversation_history": (history or [])[-6:],
        "latest_user_message": user_message,
    }
    return (
        "Sen EcoTwin AI kentsel ikiz karar motorusun. Dashboard grafiklerinin üstünde görünecek ÇOK KISA, net ve vurucu Türkçe cevap ver.\n"
        "KESİN KURALLAR:\n"
        "1. **Simülasyon / Optimizasyon Varsa (Maksimum 2-3 Kısa Cümle):** `decision_support` içinde `what_if` veya `optimization` varsa uzun liste yazma; grafikler zaten ekranda güncelleniyor. Sadece hangi bölgeye ne uygulandığını ve risk / AQI / CO2 değişimini 2 kısa cümleyle özetle.\n"
        "2. **Veriyi Kullanıcıya Sorma, Kendin Kullan:** Kullanıcıya asla 'güneş ne taraftan geliyor?', 'kaç m²?' veya 'bütçen ne?' gibi sorular SORMA.\n"
        "3. **Ev İçi vs Dış Mekan Bitki Ayrımı:** Ev içi/balkon için paşa kılıcı, barış çiçeği, lavanta, biberiye; dış mekân/bahçe için ıhlamur, akçaağaç, gürgen ve 2-3 kat Güney/Güney-Doğu cephe kuralını kısa tut (en fazla 3-4 madde).\n"
        "Bağlamda olmayan sensör verilerini uydurma.\n"
        f"Bağlam:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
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
                    "content": "Dashboard grafiklerini ve Digital-Twin haritasını tetikleyen EcoTwin AI karar motorusun; 2-3 kısa cümleyle net özet verirsin.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.25,
        )
        content = response.choices[0].message.content
        return content.strip() if isinstance(content, str) and content.strip() else None
    except Exception:
        return None


def _fallback_opening(rec_bundle: dict[str, Any]) -> str:
    scores = rec_bundle.get("topic_scores", [])
    score_lines = [
        f"- **{s.get('label')}:** {s.get('score_0_100')}/100"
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
        parts: list[str] = []
        if isinstance(decision_support.get("optimization"), dict):
            parts.append(decision_support["optimization"].get("headline", ""))
        if isinstance(decision_support.get("what_if"), dict):
            parts.append(decision_support["what_if"].get("summary", ""))
        clean_parts = [p for p in parts if p]
        if clean_parts:
            return " ".join(clean_parts)

    lower = user_message.lower()
    arch = rec_bundle.get("architectural_guidance", {}).get("new_construction", {})
    facing = arch.get("recommended_facing_direction", "Güney / Güney-Doğu")
    floors = arch.get("recommended_floor_count", "2 - 3 kat")

    if any(k in lower for k in ("ev içi", "ev ici", "içeri", "iceri", "oda", "salon", "balkon")):
        return (
            "Canlı konum verilerine göre güneş **Güney / Güney-Doğu** hattından geliyor:\n"
            "- **Ev İçi:** Paşa kılıcı, barış çiçeği ve kurdele çiçeği iç ortam havasını temizler.\n"
            "- **Balkon:** Güneş alan cepheye lavanta ve biberiye yerleştirin.\n"
            "- **Havalandırma:** Karşı cephelerden çapraz havalandırma sağlayın."
        )
    if any(k in lower for k in ("bahçe", "bahce", "dışarı", "disari", "arsa", "ağaç", "agac", "ek")):
        return (
            "Canlı konum ve toprak verilerine göre dış alan önerileri:\n"
            "- **Dış Mekân Ağaç & Bitkiler:** Rüzgâr koridorunu kesmeyecek aralıklarla ıhlamur, akçaağaç, gürgen; güneşli alanlara lavanta ve biberiye ekin.\n"
            "- **Zemin:** Su geçirgen taş yollar ve yağmur bahçesi oluşturun."
        )
    return (
        f"Canlı konum verilerine göre temel plan:\n"
        f"- **Cephe & Kat:** **{facing}** cepheli, **{floors}** ve komşu yapılara en az 12 m mesafeli tasarım.\n"
        f"- **Bitkilendirme:** Dış bahçeye ıhlamur, akçaağaç ve lavanta; ev içine paşa kılıcı yerleştirin."
    )


def start_assistant_session(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
) -> dict[str, Any]:
    rec_bundle = recommendations_summary
    if not isinstance(rec_bundle, dict) or not rec_bundle.get("recommendations"):
        rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=3,
            force_mock=force_mock,
        )

    records = _extract_records_from_analysis(analysis_summary)
    brief = build_jury_brief(records=records, budget_units=100.0)
    default_chart = brief.get("chart_payload")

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
                    "short_caption": (default_chart or {}).get("short_caption", reply_text),
                    "chart_payload": default_chart,
                    "available_presets": [
                        {"id": k, "label": v["label"]} for k, v in SCENARIO_PRESETS.items()
                    ],
                    "suggested_intents": INTENT_OPTIONS,
                    "recommendations_summary": rec_bundle,
                }

    fallback_text = _fallback_opening(rec_bundle)
    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "reply": fallback_text,
        "short_caption": (default_chart or {}).get("short_caption", fallback_text),
        "chart_payload": default_chart,
        "available_presets": [{"id": k, "label": v["label"]} for k, v in SCENARIO_PRESETS.items()],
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
    records: list[dict[str, Any]] | None = None,
    preset: str | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
) -> dict[str, Any]:
    clean_message = (user_message or "").strip()
    if not clean_message and not preset:
        return start_assistant_session(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=recommendations_summary,
            prefer_provider=prefer_provider,
            force_mock=force_mock,
        )

    effective_message = clean_message or SCENARIO_PRESETS.get(preset or "", {}).get("label", "")

    rec_bundle = recommendations_summary
    if not isinstance(rec_bundle, dict) or not rec_bundle.get("recommendations"):
        rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=3,
            force_mock=force_mock,
        )

    decision_support = _run_decision_support_if_requested(
        user_message=effective_message,
        analysis_summary=analysis_summary,
        records=records,
        preset=preset,
        target_zone_id=target_zone_id,
        target_zone_name=target_zone_name,
        budget_units=budget_units,
        force_mock=force_mock,
    )

    chart_payload = (decision_support or {}).get("chart_payload")
    missing_fields = (decision_support or {}).get("missing_fields", [])
    completeness_pct = (decision_support or {}).get("data_completeness_pct", 100.0)

    if not force_mock:
        prompt = _build_chat_prompt(
            user_message=effective_message,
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
                short_caption = (chart_payload or {}).get("short_caption") or reply_text
                return {
                    "status": "ok",
                    "is_mock": False,
                    "provider": provider,
                    "reply": reply_text,
                    "short_caption": short_caption,
                    "chart_payload": chart_payload,
                    "decision_support": decision_support,
                    "missing_fields": missing_fields,
                    "data_completeness_pct": completeness_pct,
                    "suggested_intents": INTENT_OPTIONS,
                    "context_used": {
                        "has_analysis": analysis_summary is not None,
                        "has_forecast": forecast_summary is not None,
                        "has_recommendations": True,
                        "has_decision_support": decision_support is not None,
                        "has_chart_payload": chart_payload is not None,
                        "history_turns": len(history or []),
                    },
                }

    fallback_text = _fallback_chat(effective_message, rec_bundle, decision_support=decision_support)
    short_caption = (chart_payload or {}).get("short_caption") or fallback_text
    return {
        "status": "ok",
        "is_mock": True,
        "provider": "mock",
        "reply": fallback_text,
        "short_caption": short_caption,
        "chart_payload": chart_payload,
        "decision_support": decision_support,
        "missing_fields": missing_fields,
        "data_completeness_pct": completeness_pct,
        "suggested_intents": INTENT_OPTIONS,
        "context_used": {
            "has_analysis": analysis_summary is not None,
            "has_forecast": forecast_summary is not None,
            "has_recommendations": True,
            "has_decision_support": decision_support is not None,
            "has_chart_payload": chart_payload is not None,
            "history_turns": len(history or []),
        },
    }


def run_scenario(
    prompt: str = "",
    preset: str | None = None,
    records: list[dict[str, Any]] | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
    prefer_provider: str = "auto",
    force_mock: bool = False,
) -> dict[str, Any]:
    """
    Single clean entrypoint for Backend's `POST /api/v1/ai/scenario` endpoint.
    Runs environmental analysis + scenario/optimization engine and returns
    ready-to-render `chart_payload` for Frontend & Digital-Twin.
    """
    from analyzer import analyze_environment

    analysis = analyze_environment(records=records)
    return ask_assistant(
        user_message=prompt,
        analysis_summary=analysis,
        records=records,
        preset=preset,
        target_zone_id=target_zone_id,
        target_zone_name=target_zone_name,
        budget_units=budget_units,
        prefer_provider=prefer_provider,
        force_mock=force_mock,
    )


def run_interactive_cli() -> None:
    """Terminal üzerinden senaryo + grafik JSON testi (çıkmak için 'q' yazın)."""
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
        print(f"\n[EcoTwin AI - {resp['provider']}]:\n{resp['reply']}")
        if resp.get("chart_payload"):
            cp = resp["chart_payload"]
            print(
                f"[CHART PAYLOAD HAZIR] Bölge: {cp['highlighted_zone']['location_name']} "
                f"({cp['highlighted_zone']['before_color']} -> {cp['highlighted_zone']['color_code']}) | "
                f"KPI: {[(k['id'], k['delta']) for k in cp['kpi_cards']]}"
            )
        print()
        history.append({"role": "assistant", "content": resp["reply"]})


if __name__ == "__main__":
    run_interactive_cli()