from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

from recommendations import DATA_RULES, MODES, MODE_FOCUS, _location_data, generate_recommendations

load_dotenv()

INTENT_OPTIONS: list[dict[str, str]] = [
    {"id": "new_house", "label": "Yeni ev / konut yapmak"},
    {"id": "retrofit_house", "label": "Var olan evi iyileştirmek"},
    {"id": "garden_landscape", "label": "Bahçe / dış alan bitkilendirmek"},
    {"id": "indoor_balcony", "label": "Ev içi / balkon düzenlemek"},
]


def _rules_text(mode: str) -> str:
    return (f"Kullanım modu: {mode} (odak: {', '.join(MODE_FOCUS.get(mode, []))}).\n"
            "VERİ KURALLARI:\n- " + "\n- ".join(DATA_RULES) + "\n")


def _build_initial_analysis_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    recommendations_summary: dict[str, Any] | None,
    mode: str = "konut",
) -> str:
    payload = {
        "location_data": _location_data(analysis_summary),
        "analysis": analysis_summary or {},
        "forecast": forecast_summary or {},
        "recommendations": recommendations_summary or {},
    }
    return (
        "Sen CityCo AI kentsel ikiz ve ekolojik tasarım danışmanısın.\n"
        + _rules_text(mode) +
        "Görevin kısa, net ve gereksiz detaylara boğmadan kullanıcıya şu 3 şeyi sunmaktır:\n"
        "1. **Bölge Özeti & Skor Gerekçesi:** Hava kalitesi, rüzgâr, güneş ve 0-100 puanların hangi verilere/eşiklere göre çıktığını 3-4 kısa maddede özetle.\n"
        "2. **Bu Alan Neye Elverişli & Neler Kurulabilir?:** Elimizdeki verilere göre bu konumda nelerin kurulabileceğini kısa maddelerle söyle.\n"
        "3. **Tek Soru:** En sonda sadece **'Siz ise bu alanda ne yapmayı düşünüyorsunuz?'** diye sor (ör. yeni ev yapmak, var olan evi iyileştirmek, bahçeye bitki/ağaç ekmek, ev içi/balkon düzenlemek).\n"
        "Uzun paragraflar yazma, bağlamda olmayan sayıları uydurma, Türkçe yaz.\n"
        f"Veriler:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


def _build_chat_prompt(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    mode: str = "konut",
) -> str:
    payload = {
        "location_data": _location_data(analysis_summary),
        "analysis": analysis_summary or {},
        "forecast": forecast_summary or {},
        "recommendations": recommendations_summary or {},
        "mode": mode,
        "conversation_history": (history or [])[-8:],
        "latest_user_message": user_message,
    }
    return (
        "Sen CityCo AI kentsel ikiz ve ekolojik tasarım danışmanısın. Kısa, net ve doğrudan uygulanabilir cevap ver.\n"
        "KESİN KURALLAR:\n"
        + _rules_text(mode) +
        "1. **Veriyi Kullanıcıya Sorma, Kendin Kullan:** Bağlamda bu konumun güneş konumu, güneş ışınımı, rüzgâr, nem, hava kalitesi (CAMS model), bina, gölge (simülasyon) ve yeşil alan (OSM) verileri var; toprak verisi YOK. Kullanıcıya asla 'güneş ne taraftan geliyor?', 'balkonun ne tarafa bakıyor?', 'çatı tipin ne?', 'kaç m²?' veya 'bütçen ne?' gibi sorular SORMA. Bağlamdaki verilere bakıp güneşin/rüzgârın yönünü kendin söyleyerek doğrudan öneri ver.\n"
        "2. **Önce Soruyu Cevapla:** İlk 1-2 cümlede kullanıcının sorusuna doğrudan cevap ver (ör. 'ev almak mantıklı mı?' "
        "sorusuna çevresel veriler açısından net bir değerlendirme). Sonra konum verilerinden avantajlar, dezavantajlar "
        "ve sınırlamalar (fiyat, ulaşım, deprem/yapı güvenliği gibi değerlendirilmeyen konular dahil) yaz. Yalnızca "
        "kullanıcı yapı/inşaat sorarsa cephe ve kat önerisi ver; bunlar ön değerlendirmedir, mühendislik veya imar "
        "kararı değildir.\n"
        "3. **Ev İçi vs Dış Mekan Bitki Ayrımı:**\n"
        "   - Kullanıcı **ev içinde veya balkonda** bitki/iyileştirme istiyorsa: Ev tipi / saksıya uygun bitkiler öner (ör. hava temizleyici paşa kılıcı, barış çiçeği, kurdele çiçeği; güneş alan balkon için lavanta, biberiye).\n"
        "   - Kullanıcı **dışarıya, bahçeye veya arsaya** ekim/yapı istiyorsa: Dış mekâna uygun ağaç ve bitkiler öner (ör. ıhlamur, akçaağaç, gürgen, lavanta, biberiye, yağmur bahçesi) yeni ev yapılacaksa cephe/kat önerisini yalnızca ön değerlendirme olarak belirt.\n"
        "4. **Kısa Tut:** En fazla 5-6 kısa madde. Kullanıcının amacını her mesajda tekrar sorma; sohbet geçmişini kullan.\n"
        "Bağlamda olmayan verileri uydurma; null değerleri 'veri yok' olarak söyle; Türkçe yaz.\n"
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
                    "content": "Elindeki canlı konum/güneş/rüzgâr verilerine göre doğrudan, kısa ve net öneri veren CityCo AI danışmanısın; kullanıcıya m², bütçe veya güneş yönü sormazsın.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
        )
        content = response.choices[0].message.content
        return content.strip() if isinstance(content, str) and content.strip() else None
    except Exception:
        return None


def _fmt(value: Any, unit: str = "", digits: int = 1) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "veri yok"
    return f"{value:.{digits}f}{unit}"


def _fallback_opening(rec_bundle: dict[str, Any], analysis_summary: dict[str, Any] | None = None) -> str:
    d = _location_data(analysis_summary)
    score_lines = [
        f"- **{s.get('label')}:** " + (f"{s.get('score_0_100')}/100" if s.get("score_0_100") is not None
                                       else "veri yok") + f" ({s.get('scoring_basis', '')})"
        for s in rec_bundle.get("topic_scores", []) if s.get("label")
    ]
    rec_lines = [f"- {r.get('title')}" for r in rec_bundle.get("recommendations", [])]
    return (
        "Seçilen konumun verileri (kural tabanlı özet):\n"
        f"- Sıcaklık {_fmt(d.get('temperature_c'), ' °C')}, nem {_fmt(d.get('humidity_pct'), ' %', 0)}, "
        f"rüzgâr {_fmt(d.get('wind_speed_ms'), ' m/s')} (anlık model)\n"
        f"- AQI {_fmt(d.get('aqi'), '', 0)}, PM2.5 {_fmt(d.get('pm25'), ' µg/m³')} (CAMS model)\n"
        + "\n".join(score_lines)
        + ("\n\n**Öne çıkan öneriler:**\n" + "\n".join(rec_lines) if rec_lines else "")
        + "\n\n**Siz ise bu alanda ne yapmayı düşünüyorsunuz?**"
    )


def _pros_cons(d: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Konum verisinden avantaj/dezavantaj (yalnızca mevcut değerlerle)."""
    pros, cons = [], []
    aqi, pm25 = d.get("aqi"), d.get("pm25")
    if isinstance(aqi, (int, float)):
        (pros if aqi <= 40 else cons).append(
            f"Hava kalitesi: Avrupa AQI {aqi:.0f}" + (f", PM2.5 {pm25:.1f} µg/m³" if isinstance(pm25, (int, float)) else "")
            + " (CAMS model, anlık)")
    green, park = d.get("green_area_ratio_pct"), d.get("nearest_park_m")
    if isinstance(green, (int, float)):
        txt = f"Kayıtlı yeşil alan %{green:.2f}" + (f", en yakın park {park:.0f} m" if isinstance(park, (int, float)) else "")
        (pros if green >= 15 else cons).append(txt + " (OSM kaydı; eksik olabilir)")
    shade = d.get("shade_ratio")
    if isinstance(shade, (int, float)):
        (pros if shade < 0.3 else cons).append(
            f"Binalar gündüz süresinin yaklaşık %{shade * 100:.0f} kadarında gölge yapıyor (simülasyon)")
    annual = d.get("annual_solar_irradiance")
    if isinstance(annual, (int, float)):
        (pros if annual >= 1400 else cons).append(f"Yıllık güneş ışınımı {annual:.0f} kWh/m² (PVGIS uzun dönem)")
    wind, hum = d.get("wind_speed_ms"), d.get("humidity_pct")
    if isinstance(wind, (int, float)) and wind < 2.5:
        cons.append(f"Anlık rüzgâr {wind:.1f} m/s: durgun havada kirlilik birikebilir")
    if isinstance(hum, (int, float)) and hum >= 85:
        cons.append(f"Nem %{hum:.0f}: yoğuşma/küf riskine karşı havalandırma önemli")
    density = d.get("building_density")
    if isinstance(density, (int, float)):
        (cons if density >= 3 else pros).append(f"Yapılaşma: {density:.1f} bina/ha")
    return pros, cons


LIMITS = ("Fiyat, ulaşım, okul/hizmetlere erişim, deprem ve yapı güvenliği, gürültü ve hukuki durum "
          "CityCo AI tarafından değerlendirilmez.")


def _fallback_chat(user_message: str, rec_bundle: dict[str, Any], analysis_summary: dict[str, Any] | None = None) -> str:
    lower = user_message.lower()
    d = _location_data(analysis_summary)
    pros, cons = _pros_cons(d)
    shade = d.get("shade_ratio")
    shade_txt = (f"binalar gündüz süresinin yaklaşık %{shade * 100:.0f} kadarında gölge yapıyor (simülasyon)"
                 if isinstance(shade, (int, float)) else "gölge verisi yok")
    air = f"AQI {_fmt(d.get('aqi'), '', 0)}, PM2.5 {_fmt(d.get('pm25'), ' µg/m³')} (CAMS model)"

    def summary() -> str:
        return ("**Avantajlar:**\n" + ("\n".join(f"- {x}" for x in pros) or "- Veriye dayalı belirgin avantaj yok")
                + "\n**Dezavantajlar:**\n" + ("\n".join(f"- {x}" for x in cons) or "- Veriye dayalı belirgin dezavantaj yok")
                + f"\n**Sınırlamalar:** {LIMITS}")

    if any(k in lower for k in ("almak", "satın", "satin", "alınır", "alinir", "yaşa", "yasa", "taşın", "tasin",
                                "kira", "oturmak", "mantıklı", "mantikli")):
        verdict = ("Çevresel veriler açısından bu konum genel olarak olumlu görünüyor"
                   if len(pros) > len(cons) else
                   "Çevresel veriler açısından bu konumda dikkat edilmesi gereken noktalar ağır basıyor"
                   if cons else "Çevresel veriler kesin bir değerlendirme için yetersiz")
        return (f"{verdict}; ancak ev alma kararı yalnızca çevresel verilere dayanmamalı.\n\n" + summary())
    if any(k in lower for k in ("ev içi", "ev ici", "içeri", "iceri", "oda", "salon", "balkon")):
        return (
            f"Balkon/ev içi için: güneş alan yüzeyde lavanta ve biberiye, gölgede eğrelti; iç mekânda paşa kılıcı ve "
            f"barış çiçeği uygundur (bitkiler hava filtresinin yerini tutmaz).\n"
            f"- Konum verisi: {air}; {shade_txt}.\n"
            "- Kirliliğin yüksek olduğu saatlerde pencereleri kısa süre açın."
        )
    if any(k in lower for k in ("bahçe", "bahce", "dışarı", "disari", "arsa", "ağaç", "agac", "ek")):
        return (
            "Dış alan için: rüzgârı tamamen kesmeyecek aralıklarla ıhlamur, akçaağaç veya gürgen; güneşli alana lavanta; "
            "su geçirgen yollar ve yağmur bahçesi.\n"
            f"- Konum verisi: sıcaklık {_fmt(d.get('temperature_c'), ' °C')}, nem {_fmt(d.get('humidity_pct'), ' %', 0)}, "
            f"rüzgâr {_fmt(d.get('wind_speed_ms'), ' m/s')}; {shade_txt}. Toprak verisi yoktur."
        )
    if any(k in lower for k in ("inşa", "insa", "yapmak", "bina yap", "kat", "cephe", "yeni ev")):
        arch = (rec_bundle.get("architectural_guidance") or {}).get("new_construction", {})
        return (
            f"Ön değerlendirme (mühendislik veya imar kararı değildir):\n"
            f"- Cephe: {arch.get('recommended_facing_direction') or 'veri yok'}\n"
            f"- Kat: {arch.get('recommended_floor_count') or 'veri yok (rüzgâr verisi eksik)'}\n"
            f"- Konum verisi: {air}; {shade_txt}."
        )
    return "Bu konumun çevresel verilerine göre kısa değerlendirme:\n\n" + summary()


def start_assistant_session(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
    mode: str = "konut",
    data_is_mock: bool = False,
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
            mode=mode,
            data_is_mock=data_is_mock,
        )

    if not force_mock:
        prompt = _build_initial_analysis_prompt(analysis_summary, forecast_summary, rec_bundle, mode)
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {
                    "status": "ok",
                    "is_mock": data_is_mock,
                    "generation_method": "llm",
                    "mode": mode,
                    "provider": provider,
                    "reply": reply_text,
                    "suggested_intents": INTENT_OPTIONS,
                    "recommendations_summary": rec_bundle,
                }

    return {
        "status": "ok",
        "is_mock": data_is_mock,
        "generation_method": "rule_based",
        "mode": mode,
        "provider": "rule_based",
        "reply": _fallback_opening(rec_bundle, analysis_summary),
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
    mode: str = "konut",
    data_is_mock: bool = False,
) -> dict[str, Any]:
    """
    Concise multi-turn interactive chatbot turn grounded directly in live sensor/location data.
    """
    clean_message = (user_message or "").strip()
    if not clean_message:
        return start_assistant_session(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=recommendations_summary,
            prefer_provider=prefer_provider,
            force_mock=force_mock,
            mode=mode,
            data_is_mock=data_is_mock,
        )

    rec_bundle = recommendations_summary
    if not isinstance(rec_bundle, dict) or not rec_bundle.get("recommendations"):
        rec_bundle = generate_recommendations(
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            max_items=3,
            force_mock=force_mock,
            mode=mode,
            data_is_mock=data_is_mock,
        )

    if not force_mock:
        prompt = _build_chat_prompt(
            user_message=clean_message,
            history=history,
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=rec_bundle,
            mode=mode,
        )
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {
                    "status": "ok",
                    "is_mock": data_is_mock,
                    "generation_method": "llm",
                    "mode": mode,
                    "provider": provider,
                    "reply": reply_text,
                    "suggested_intents": INTENT_OPTIONS,
                    "context_used": {
                        "has_analysis": analysis_summary is not None,
                        "has_forecast": forecast_summary is not None,
                        "has_recommendations": True,
                        "history_turns": len(history or []),
                    },
                }

    return {
        "status": "ok",
        "is_mock": data_is_mock,
        "generation_method": "rule_based",
        "mode": mode,
        "provider": "rule_based",
        "reply": _fallback_chat(clean_message, rec_bundle, analysis_summary),
        "suggested_intents": INTENT_OPTIONS,
        "context_used": {
            "has_analysis": analysis_summary is not None,
            "has_forecast": forecast_summary is not None,
            "has_recommendations": True,
            "history_turns": len(history or []),
        },
    }


def run_interactive_cli() -> None:
    """Terminal üzerinden canlı kısa sohbet testi (çıkmak için 'q' yazın)."""
    from analyzer import analyze_environment
    from predictor import predict_series

    analysis = analyze_environment(use_mock=True)
    forecast = predict_series(horizon_days=5, use_mock=True)
    recs = generate_recommendations(analysis_summary=analysis, forecast_summary=forecast, force_mock=False)

    history: list[dict[str, str]] = []
    first = start_assistant_session(
        analysis_summary=analysis,
        forecast_summary=forecast,
        recommendations_summary=recs,
        force_mock=False,
    )
    print(f"\n[CityCo AI - {first['provider']}]:\n{first['reply']}\n")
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
        print(f"\n[CityCo AI - {resp['provider']}]:\n{resp['reply']}\n")
        history.append({"role": "assistant", "content": resp["reply"]})


if __name__ == "__main__":
    run_interactive_cli()