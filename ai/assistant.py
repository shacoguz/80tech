from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from intervention_engine import load_sample_records, optimize_interventions, simulate_what_if
from recommendations import DATA_RULES, MODES, MODE_FOCUS, _location_data, agri_assessment, generate_recommendations

load_dotenv()
logger = logging.getLogger("cityco.ai.assistant")

INTENT_OPTIONS: list[dict[str, str]] = [
    {"id": "new_house", "label": "Yeni ev / konut yapmak"},
    {"id": "retrofit_house", "label": "Var olan evi iyileştirmek"},
    {"id": "garden_landscape", "label": "Bahçe / dış alan bitkilendirmek"},
    {"id": "indoor_balcony", "label": "Ev içi / balkon düzenlemek"},
]


SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "add_500_trees": {"label": "+500 Ağaç Dik", "add_trees": 500, "solar_buildings": 0,
                      "close_street_traffic": False, "run_optimization": False},
    "solar_20_buildings": {"label": "20 Binaya GES Kur", "add_trees": 0, "solar_buildings": 20,
                           "close_street_traffic": False, "run_optimization": False},
    "close_traffic": {"label": "Caddeyi Trafiğe Kapat", "add_trees": 0, "solar_buildings": 0,
                      "close_street_traffic": True, "run_optimization": False},
    "full_combo": {"label": "Tam Ekolojik Dönüşüm Paketi", "add_trees": 500, "solar_buildings": 20,
                   "close_street_traffic": True, "run_optimization": True},
    "optimize_budget": {"label": "Bütçeye Göre Müdahale Önceliği", "add_trees": 0, "solar_buildings": 0,
                        "close_street_traffic": False, "run_optimization": True},
}

# ----------------------------------------------------------------- language & mode detection

_EN_WORDS = {"the", "is", "what", "how", "should", "would", "could", "can", "this", "area", "here", "if", "we",
             "plant", "trees", "air", "quality", "buy", "house", "farm", "city", "and", "you", "my", "it", "there"}
_TR_WORDS = {"ve", "bu", "bir", "mi", "mı", "mu", "mü", "ne", "nasıl", "nasil", "için", "icin", "olur", "burada",
             "ağaç", "agac", "ev", "hava", "yapmak", "var", "yok", "çok", "cok", "değil", "degil", "olursa"}


def detect_language(text: str | None) -> str:
    """'tr' veya 'en' (basit sezgisel; belirsizde Türkçe)."""
    if not text:
        return "tr"
    lower = text.lower()
    if re.search(r"[çğıöşü]", lower):
        return "tr"
    words = re.findall(r"[a-z']+", lower)
    en = sum(w in _EN_WORDS for w in words)
    tr = sum(w in _TR_WORDS for w in words)
    return "en" if en >= 2 and en > tr else "tr"


_MODE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "tarim": ("tarım", "tarim", "tarla", "ekin", "hasat", "sulama", "sera", "bağ ", "meyve", "sebze", "buğday",
              "bugday", "çiftçi", "ciftci", "zirai", "arazi", "farm", "crop", "harvest", "irrigation", "agricultur"),
    "belediye": ("belediye", "mahalle", "kamu", "şehir plan", "sehir plan", "kentsel", "cadde", "sokak", "meydan",
                 "park yap", "bütçe", "butce", "trafiğe kapat", "trafige kapat", "municipal", "city plan",
                 "public", "street", "district"),
    "konut": ("ev ", "evim", "daire", "konut", "kira", "balkon", "oturmak", "taşın", "tasin", "satın al",
              "satin al", "ev al", "apartman", "house", "home", "apartment", "rent", "balcony"),
}


def infer_mode(message: str | None, history: list[dict[str, str]] | None = None) -> str | None:
    """Kullanıcının amacını (konut/tarim/belediye) son mesajdan, yoksa önceki kullanıcı mesajlarından çıkarır."""
    texts = [message or ""] + [t.get("content", "") for t in reversed(history or []) if t.get("role") == "user"]
    for text in texts:
        lower = f" {text.lower()} "
        hits = {mode: sum(k in lower for k in keys) for mode, keys in _MODE_KEYWORDS.items()}
        best = max(hits, key=hits.get)
        if hits[best] > 0 and list(hits.values()).count(hits[best]) == 1:
            return best
    return None


def _language_rule(language: str) -> str:
    return ("Kullanıcı İngilizce yazdı: cevabı İngilizce ver (veri etiketlerini de çevir).\n" if language == "en"
            else "Cevabı Türkçe ver.\n")


# ------------------------------------------------------------------- conversation style
# Selam / hal hatır / teşekkür gibi kısa sohbet mesajları: çevresel analiz üretilmez, senaryo ayrıştırılmaz.
_SMALL_TALK_PATTERNS: dict[str, str] = {
    "thanks": r"te[şs]ekk[üu]r|sa[ğg] ?ol|eyvallah|eline sa[ğg]l|thanks|thank you|\bthx\b",
    "how_are_you": r"nas[ıi]ls[ıi]n|nas[ıi]ls[ıi]n[ıi]z|naber|ne haber|how are you",
    "greeting": r"^(merhaba|merhabalar|selam|selamlar|selamün aleyküm|g[üu]nayd[ıi]n|iyi ak[şs]amlar|iyi g[üu]nler|"
                r"hey|hi|hello|good (morning|evening))\b",
    "bye": r"g[öo]r[üu][şs][üu]r[üu]z|ho[şs][çc]a ?kal|bay bay|bye|g[öo]r[üu][şs]mek [üu]zere",
    "ack": r"^(tamam|tamamd[ıi]r|anlad[ıi]m|peki|ok|okey|s[üu]per|harika|g[üu]zel|anla[şs]t[ıi]k)\W*$",
}
_TOPIC_WORDS = ("hava", "güneş", "gunes", "gölge", "golge", "ağaç", "agac", "rüzgâr", "rüzgar", "ruzgar", "sıcak",
                "sicak", "yağ", "yag", "nem", "analiz", "veri", "aqi", "pm", "risk", "yeşil", "yesil", "bina", "senaryo",
                "?")


def small_talk_kind(message: str | None) -> str | None:
    """'greeting' | 'how_are_you' | 'thanks' | 'bye' | 'ack' ya da None (gerçek bir soru)."""
    text = (message or "").strip().lower()
    if not text or len(re.findall(r"\w+", text)) > 6:
        return None
    for kind in ("thanks", "how_are_you", "greeting", "bye", "ack"):
        if re.search(_SMALL_TALK_PATTERNS[kind], text):
            body = re.sub(_SMALL_TALK_PATTERNS[kind], " ", text)
            if kind != "how_are_you" and any(w in body for w in _TOPIC_WORDS):
                return None  # "merhaba, hava nasıl?" gerçek bir sorudur
            if any(k in f" {body} " for keys in _MODE_KEYWORDS.values() for k in keys):
                return None
            return kind
    return None


_DETAIL_WORDS = ("detaylı", "detayli", "ayrıntılı", "ayrintili", "kapsamlı", "kapsamli", "tam analiz", "rapor",
                 "analiz et", "her şey", "her sey", "tüm veri", "tum veri", "bütün veri", "butun veri",
                 "in detail", "detailed", "full analysis")


def response_style(message: str | None) -> str:
    """Cevap uzunluğu ipucu: 'detailed' yalnızca kullanıcı açıkça ayrıntı isterse; aksi halde 'normal'."""
    lower = (message or "").lower()
    return "detailed" if any(w in lower for w in _DETAIL_WORDS) else "normal"


# Senaryo ipucu yoksa LLM ile senaryo ayrıştırması yapılmaz (gereksiz Gemini çağrısı olmasın).
_SCENARIO_CUES = re.compile(
    r"senaryo|ne olur|ne değişir|ne degisir|olsa\b|olsayd|olursa|müdahale|mudahale|bütçe|butce|öncelik|oncelik|"
    r"what if|if we|\w+(?:r|ır|ir|ur|ür|ar|er)s(?:a|e)k?\b|\w+s(?:a|e)k\b")
_NOT_CONDITIONAL = {"yüksek", "yuksek", "alçak", "ancak", "sonsuz", "ise", "eğer", "ama", "masa", "kasa", "pasa"}


def _might_be_scenario(message: str) -> bool:
    lower = (message or "").lower()
    plan = _parse_scenario_rule_based(lower)
    if plan.get("is_scenario_or_optimization") or plan.get("needs_count"):
        return True
    for m in _SCENARIO_CUES.finditer(lower):
        if m.group(0) not in _NOT_CONDITIONAL:
            return True
    return False


# ----------------------------------------------------------------------- scenario parsing

_VAR_PATTERNS: dict[str, str] = {
    "pm25": r"pm\s*2[.,]?5", "aqi": r"\baqi\b|hava kalite\w*", "no2": r"\bno2\b|azot dioksit",
    "temperature_c": r"sıcaklık\w*|sicaklik\w*|temperature", "wind_speed_ms": r"rüzgâr\w*|rüzgar\w*|ruzgar\w*|wind",
}


def _parse_variable_changes(lower: str) -> list[dict[str, Any]]:
    """'PM2.5 10 azalırsa', 'AQI %20 düşerse', 'sıcaklık 2 derece artarsa' → değişken değişiklikleri."""
    changes = []
    for var, pat in _VAR_PATTERNS.items():
        m = re.search(rf"(?:{pat})\D{{0,25}}?(%\s*)?(\d+(?:[.,]\d+)?)\s*(%)?[^.\d]{{0,20}}?"
                      rf"(azal|düş|dus|art|yüksel|yuksel|decreas|drop|reduc|increas|ris)", lower)
        if not m:
            continue
        amount = float(m.group(2).replace(",", "."))
        sign = 1 if m.group(4).startswith(("art", "yüksel", "yuksel", "increas", "ris")) else -1
        key = "delta_pct" if (m.group(1) or m.group(3)) else "delta"
        changes.append({"variable": var, key: sign * amount})
    return changes


def _parse_scenario_rule_based(user_message: str) -> dict[str, Any]:
    lower = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", (user_message or "").lower())
    tree = re.search(r"(\d+)\s*(?:tane\s*|adet\s*)?(?:ağaç|agac|fidan|tree)", lower)
    solar = re.search(r"(\d+)\s*(?:tane\s*|adet\s*)?(?:bina\w*|çatı\w*|cati\w*|building\w*)?\s*"
                      r"(?:ges|güneş\s*paneli|gunes\s*paneli|güneş|gunes|panel\w*|solar)", lower)
    green = re.search(r"(?:%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%)\s*(?:yeşil|yesil|green)|"
                      r"(?:yeşil|yesil|green)[^%\d]{0,15}(?:%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%)", lower)
    budget = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:birim|units?)\s*(?:bütçe|butce|budget)|"
                       r"(?:bütçe|butce|budget)\D{0,10}(\d+(?:[.,]\d+)?)", lower)
    verbs = ("ekle", "dik", "kur", "koy", "yap", "olursa", "senaryo", "plant", "add", "install", "what if")
    plan = {
        "add_trees": int(tree.group(1)) if tree else 0,
        "solar_buildings": int(solar.group(1)) if solar else 0,
        "close_street_traffic": any(k in lower for k in ("trafiğe kapat", "trafige kapat", "trafiği kapat",
                                                         "trafigi kapat", "yayalaştır", "yayalastir",
                                                         "close the street", "pedestrian")),
        "green_roof_pct_boost": 0.0,
        "green_area_increase": bool(re.search(r"(?:yeşil|yesil)\s*(?:alan\w*|örtü\w*|ortu\w*)\D{0,25}"
                                              r"(?:artır|artir|art[ae]r|genişlet|genislet|ekle|çoğalt|cogalt)|"
                                              r"green\s*(?:area|space)\w*\D{0,20}(?:increas|expand|add)", lower)),
        "run_optimization": any(k in lower for k in ("öncelik", "oncelik", "optimiz", "bütçe", "butce", "budget",
                                                     "priorit", "hangi müdahale", "hangi mudahale")),
        "budget_units": None,
        "variable_changes": _parse_variable_changes(lower),
        "custom_actions": [],
    }
    if green:
        plan["green_roof_pct_boost"] = float(next(g for g in green.groups() if g).replace(",", "."))
    if budget:
        plan["budget_units"] = float(next(g for g in budget.groups() if g).replace(",", "."))
    if not tree and any(w in lower for w in ("ağaç", "agac", "fidan", "tree")) and any(v in lower for v in verbs):
        plan["needs_count"] = "add_trees"
    if not solar and any(w in lower for w in ("ges", "güneş paneli", "gunes paneli", "solar panel")) \
            and any(v in lower for v in verbs):
        plan["needs_count"] = "solar_buildings"
    plan["is_scenario_or_optimization"] = bool(
        plan["add_trees"] or plan["solar_buildings"] or plan["close_street_traffic"] or plan["green_roof_pct_boost"]
        or plan["green_area_increase"] or plan["run_optimization"] or plan["variable_changes"])
    return plan


def _extract_scenario_with_llm(user_message: str, history: list[dict[str, str]] | None = None) -> dict[str, Any] | None:
    """LLM ile doğal dildeki senaryoyu yapılandırılmış parametrelere çevirir (etki sayısı ÜRETMEZ)."""
    if not user_message.strip() or not llm_available():
        return None
    prompt = (
        "Sen CityCo AI senaryo ayrıştırıcısısın. Kullanıcının (Türkçe veya İngilizce) mesajını analiz et ve SADECE "
        "geçerli bir JSON objesi döndür (markdown veya açıklama yazma).\n"
        "JSON şeması:\n"
        '{"is_scenario_or_optimization": false, "add_trees": 0, "solar_buildings": 0, '
        '"close_street_traffic": false, "green_roof_pct_boost": 0.0, "green_area_increase": false, '
        '"run_optimization": false, '
        '"budget_units": null, "variable_changes": [{"variable": "pm25|aqi|no2|temperature_c|wind_speed_ms", '
        '"delta": null, "delta_pct": null, "value": null}], "custom_actions": [{"label": "kısa eylem adı"}]}\n'
        "Kurallar:\n"
        "- Sayıları yalnızca kullanıcının mesajından al; kullanıcı sayı vermediyse 0/null bırak, sayı uydurma.\n"
        "- custom_actions için yalnızca etiket yaz; etki (AQI/PM2.5/CO2) tahmini YAZMA.\n"
        "- green_roof_pct_boost: kullanıcı yeşil alan için yüzde puanı verdiyse o sayı; yeşil alanın artırılmasını "
        "sayı vermeden istiyorsa green_area_increase: true ve green_roof_pct_boost: 0.\n"
        "- variable_changes yalnızca kullanıcı bir değişkenin değişmesini varsayıyorsa (ör. 'PM2.5 10 azalırsa').\n"
        "- Bütçe veya öncelik soruluyorsa run_optimization: true.\n"
        "- Mesaj genel soru/sohbetse is_scenario_or_optimization: false.\n"
        f"Önceki mesajlar: {json.dumps((history or [])[-4:], ensure_ascii=False)}\n"
        f"Kullanıcı mesajı: {user_message}"
    )
    raw = _call_gemini(prompt) or _call_openai(prompt)
    if not raw:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("LLM senaryo ayrıştırması geçerli JSON döndürmedi; kural tabanlı ayrıştırma kullanılıyor.")
        return None
    return parsed if isinstance(parsed, dict) else None


def _clean_llm_plan(plan: dict[str, Any]) -> dict[str, Any]:
    def as_int(v: Any) -> int:
        try:
            return max(0, int(float(v or 0)))
        except (TypeError, ValueError):
            return 0

    def as_float(v: Any) -> float | None:
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    changes = []
    for ch in plan.get("variable_changes") or []:
        if isinstance(ch, dict) and ch.get("variable") in _VAR_PATTERNS:
            item = {"variable": ch["variable"]}
            for key in ("delta", "delta_pct", "value"):
                if as_float(ch.get(key)) is not None:
                    item[key] = as_float(ch.get(key))
                    break
            if len(item) == 2:
                changes.append(item)
    return {
        "is_scenario_or_optimization": bool(plan.get("is_scenario_or_optimization")),
        "add_trees": as_int(plan.get("add_trees")),
        "solar_buildings": as_int(plan.get("solar_buildings")),
        "close_street_traffic": bool(plan.get("close_street_traffic")),
        "green_roof_pct_boost": max(0.0, as_float(plan.get("green_roof_pct_boost")) or 0.0),
        "green_area_increase": bool(plan.get("green_area_increase")),
        "run_optimization": bool(plan.get("run_optimization")),
        "budget_units": as_float(plan.get("budget_units")),
        "variable_changes": changes,
        "custom_actions": [{"label": str(a["label"])[:80]} for a in plan.get("custom_actions") or []
                           if isinstance(a, dict) and a.get("label")],
    }


def _records_for(analysis_summary: dict[str, Any] | None,
                 records: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Gerçek konum kaydı: önce açıkça verilen records, sonra adaptörün location_data'sı. Örnek veri YOK."""
    if isinstance(records, list) and any(isinstance(r, dict) for r in records):
        return [r for r in records if isinstance(r, dict)]
    data = (analysis_summary or {}).get("location_data") if isinstance(analysis_summary, dict) else None
    return [data] if isinstance(data, dict) and data else None


def run_decision_support(
    user_message: str,
    analysis_summary: dict[str, Any] | None = None,
    records: list[dict[str, Any]] | None = None,
    preset: str | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
    force_mock: bool = False,
    history: list[dict[str, str]] | None = None,
    cams_forecast: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Mesaj bir senaryo/optimizasyon istiyorsa gerçek konum kaydı üzerinde hesaplar; değilse None."""
    if preset and preset in SCENARIO_PRESETS:
        cfg = SCENARIO_PRESETS[preset]
        plan = {"is_scenario_or_optimization": True, "add_trees": cfg["add_trees"],
                "solar_buildings": cfg["solar_buildings"], "close_street_traffic": cfg["close_street_traffic"],
                "green_roof_pct_boost": 0.0, "green_area_increase": False,
                "run_optimization": cfg["run_optimization"], "budget_units": None,
                "variable_changes": [], "custom_actions": []}
        parser = "preset"
    else:
        llm_plan = (None if force_mock or not _might_be_scenario(user_message)
                    else _extract_scenario_with_llm(user_message, history))
        plan = _clean_llm_plan(llm_plan) if isinstance(llm_plan, dict) else _parse_scenario_rule_based(user_message)
        parser = "llm" if isinstance(llm_plan, dict) else "rule_based"
    if not plan.get("is_scenario_or_optimization") and not plan.get("needs_count"):
        return None

    active = _records_for(analysis_summary, records)
    budget = plan.get("budget_units") or budget_units
    result: dict[str, Any] = {"parser": parser, "parsed_plan": {k: v for k, v in plan.items() if k != "needs_count"}}
    if plan.get("needs_count"):
        result["clarification_needed"] = (
            "Kaç ağaç dikileceğini belirtin (ör. '300 ağaç dikilirse')." if plan["needs_count"] == "add_trees"
            else "Kaç binaya GES kurulacağını belirtin (ör. '10 binaya güneş paneli').")
    has_what_if = any((plan["add_trees"], plan["solar_buildings"], plan["close_street_traffic"],
                       plan["green_roof_pct_boost"], plan.get("green_area_increase"), plan["custom_actions"],
                       plan["variable_changes"]))
    if has_what_if:
        sim = simulate_what_if(
            records=active, add_trees=plan["add_trees"], solar_buildings=plan["solar_buildings"],
            close_street_traffic=plan["close_street_traffic"], green_roof_pct_boost=plan["green_roof_pct_boost"],
            custom_actions=plan["custom_actions"], target_zone_id=target_zone_id, target_zone_name=target_zone_name,
            variable_changes=plan["variable_changes"], cams_forecast=cams_forecast,
            green_area_increase=bool(plan.get("green_area_increase")))
        result.update(what_if=sim, chart_payload=sim.get("chart_payload"), missing_fields=sim.get("missing_fields"),
                      data_completeness_pct=sim.get("data_completeness_pct"))
    if plan["run_optimization"]:
        opt = optimize_interventions(records=active, budget_units=budget)
        result["optimization"] = opt
        if not has_what_if:
            report = (opt.get("missing_fields_report") or [{}])[0]
            result.update(missing_fields=report.get("missing_fields"),
                          data_completeness_pct=report.get("data_completeness_pct"))
    if active is None:
        result["status"] = "insufficient_data"
    return result


def _decision_support_text(ds: dict[str, Any] | None, language: str = "tr") -> str | None:
    if not isinstance(ds, dict):
        return None
    parts = []
    if ds.get("clarification_needed"):
        parts.append(ds["clarification_needed"])
    if isinstance(ds.get("what_if"), dict):
        parts.append(ds["what_if"].get("summary", ""))
    if isinstance(ds.get("optimization"), dict):
        parts.append(ds["optimization"].get("headline", ""))
    if ds.get("missing_fields"):
        parts.append("Eksik veri: " + ", ".join(ds["missing_fields"]) + ".")
    text = " ".join(p for p in parts if p)
    if text and language == "en":
        text = "(Scenario details are in Turkish.) " + text
    return text or None


def _fmt_num(v: Any) -> str:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "veri yok"
    if abs(v) >= 1000:
        return f"{v:,.0f}".replace(",", ".")
    text = f"{v:.2f}".rstrip("0").rstrip(".") if abs(v) < 10 else f"{v:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _scenario_report(ds: dict[str, Any] | None) -> dict[str, Any] | None:
    sim = (ds or {}).get("what_if") if isinstance(ds, dict) else None
    return sim.get("report") if isinstance(sim, dict) and isinstance(sim.get("report"), dict) else None


def _scenario_report_text(report: dict[str, Any], language: str = "tr") -> str:
    """Kural tabanlı, yapılandırılmış senaryo açıklaması (tüm sayılar motordan)."""
    cur = [c for c in report.get("current_state", []) if c.get("value") is not None]
    lines = ["**Mevcut durum**"]
    lines += [f"- {c['label']}: {_fmt_num(c['value'])} {c['unit']} ({c['source']})".replace(" ()", "")
              for c in cur[:5]] or ["- Mevcut durum verisi alınamadı."]
    lines += ["", "**Önerilen müdahale**", "- " + (", ".join(report.get("applied_actions") or []) or "değişiklik yok")]
    if report.get("computed") or any(c.get("after") is not None for c in report.get("comparisons", [])):
        lines += ["", "**Hesaplanan etkiler (tahmin)**"]
        lines += [f"- {c['label']}: {c['value_text']}" for c in report.get("computed", [])]
        for c in report.get("comparisons", []):
            if c.get("after") is not None:
                pct = f" (%{_fmt_num(c['delta_pct'])})" if c.get("delta_pct") is not None else ""
                lines.append(f"- {c['label']}: {_fmt_num(c['before'])} → {_fmt_num(c['after'])} {c['unit']}{pct}")
            elif c.get("note"):
                lines.append(f"- {c['label']}: {c['note']}")
    qual = report.get("qualitative") or {}
    if qual:
        lines += ["", "**Kısa ve uzun vadede**"]
        lines += [f"- Kısa vade: {q['short']}" for q in qual.values()][:2]
        lines += [f"- Uzun vade: {q['long']}" for q in qual.values()][:2]
    nc = report.get("not_computed") or []
    if nc:
        lines += ["", "**Sayısal etkisi hesaplanamayanlar**",
                  "- " + ", ".join(c["label"] for c in nc) + ": doğrulanmış bir etki modeli olmadığı için sayı "
                  "verilmedi; bu, sıfır etki anlamına gelmez."]
    rel = report.get("reliability") or {}
    lines += ["", "**Varsayımlar ve veri güvenilirliği**"]
    lines += [f"- {a}" for a in report.get("assumptions", [])]
    lines.append(f"- Mevcut durum verisinin tamlığı %{_fmt_num(rel.get('baseline_completeness_pct'))}; senaryo "
                 f"etkilerinin hesaplanabilirliği %{_fmt_num(rel.get('effect_computability_pct'))}.")
    lines += [f"- {n}" for n in report.get("notes", [])]
    if report.get("recommendations"):
        lines += ["", "**Öneriler**"] + [f"- {r}" for r in report["recommendations"]]
    lines += ["", "_Bu bir simülasyondur; gerçek veriler değiştirilmedi._"]
    text = "\n".join(lines)
    return ("(Scenario details are in Turkish.)\n\n" + text) if language == "en" else text


def _build_scenario_prompt(user_message: str, report: dict[str, Any], history: list[dict[str, str]] | None,
                           location_name: str | None, language: str = "tr") -> str:
    payload = {"location": location_name, "scenario_report": report, "conversation_history": (history or [])[-4:],
               "latest_user_message": user_message}
    return (
        "Sen CityCo AI'sın: kentsel müdahale senaryolarını açıklayan bir çevre danışmanı. Aşağıdaki "
        "`scenario_report`, CityCo hesaplama motorunun gerçek konum verisiyle ürettiği sonuçtur. Görevin bu sonucu "
        "kullanıcıya anlaşılır biçimde yorumlamak.\n"
        "SAYI KURALLARI (çok önemli):\n"
        "- Yalnızca `scenario_report` içindeki sayıları kullan; yeni sayı, yüzde, oran veya toplam HESAPLAMA ve "
        "UYDURMA. Farklı tür CO2 değerlerini (ağaç karbon tutumu ile GES'in önlediği şebeke emisyonu) toplama.\n"
        "- `not_computed` içindeki parametreler için sayı verme; nedenini kısaca söyle ve 'sıfır etki anlamına "
        "gelmez' de. Nitel etkileri yalnızca `qualitative` alanına dayanarak anlat.\n"
        "- Ağaç CO2 değerlerini 'ek karbon tutumu tahmini' olarak adlandır; 'net emisyon azaltımı' deme.\n"
        "- Hava kalitesi (CAMS) ve hava durumu (Open-Meteo) değerleri MODEL verisidir: 'ölçüldü/ölçülmüştür' deme, "
        "'model değeri' veya 'görünüyor' de. Giriş cümlesi yazma; doğrudan **Mevcut durum** ile başla.\n"
        "BİÇİM (Markdown, toplam ~170-280 kelime, her bölüm 1-3 kısa madde):\n"
        "**Mevcut durum** · **Önerilen müdahale** · **Hesaplanan etkiler (tahmin)** · **Kısa ve uzun vadede** · "
        "**Sayısal etkisi hesaplanamayanlar** · **Varsayımlar ve veri güvenilirliği** (mevcut veri tamlığı ile "
        "etki hesaplanabilirliğini ayrı belirt) · **Öneriler** (`recommendations` temelinde 2-3 uygulanabilir madde).\n"
        "Grafikler ekranda ayrıca gösterilir; tüm sayıları tekrar sıralama, en önemli 3-5 sonucu yaz. Bunun bir "
        "simülasyon olduğunu bir kez belirt. HTML yazma. Kullanıcıya 'siz' diye hitap et.\n"
        + _language_rule(language) +
        f"Veri:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


_NUM_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d+)?)(?![\w])")


def _allowed_numbers(obj: Any, out: set[float] | None = None) -> set[float]:
    out = set() if out is None else out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, dict):
        for v in obj.values():
            _allowed_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _allowed_numbers(v, out)
    elif isinstance(obj, str):
        for m in _NUM_RE.finditer(obj):
            out.add(_parse_tr_number(m.group(1)))
    return out


def _parse_tr_number(text: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
        return float(text.replace(".", ""))
    return float(text.replace(",", "."))


def _rounding_tolerance(text: str, value: float) -> float:
    """Yazılan sayının hassasiyetine göre yuvarlama payı: '6,8' → ±0,05; '82' → ±0,5; '6.700' → ±50."""
    if re.fullmatch(r"\d+[.,]\d+", text) and not re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
        return 0.5 * 10 ** -len(re.split(r"[.,]", text)[1]) + 1e-9
    digits = str(int(value))
    zeros = len(digits) - len(digits.rstrip("0")) if value >= 100 else 0
    return 0.5 * 10 ** zeros + 1e-9


def ungrounded_numbers(reply: str, report: dict[str, Any]) -> list[str]:
    """LLM cevabında motor raporunda karşılığı olmayan sayıları bulur (yuvarlama toleranslı)."""
    allowed = _allowed_numbers(report)
    allowed |= {a / 1000.0 for a in allowed} | {a * 1000.0 for a in allowed}  # kWh<->MWh, m²<->bin m²
    bad = []
    for m in _NUM_RE.finditer(reply or ""):
        value = _parse_tr_number(m.group(1))
        if value <= 31 and float(value).is_integer():
            continue  # yıl sayısı, madde numarası, '3 yıl' gibi küçük tam sayılar
        if not any(abs(value - a) <= _rounding_tolerance(m.group(1), value) for a in allowed):
            bad.append(m.group(1))
    return bad


def _rules_text(mode: str) -> str:
    return (f"Kullanım modu: {mode} (odak: {', '.join(MODE_FOCUS.get(mode, []))}).\n"
            "VERİ KURALLARI:\n- " + "\n- ".join(DATA_RULES) + "\n")


def _build_initial_analysis_prompt(
    analysis_summary: dict[str, Any] | None,
    forecast_summary: dict[str, Any] | None,
    recommendations_summary: dict[str, Any] | None,
    mode: str = "konut",
    language: str = "tr",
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
        "Uzun paragraflar yazma, bağlamda olmayan sayıları uydurma.\n"
        + _language_rule(language) +
        f"Veriler:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


def _build_chat_prompt(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    mode: str = "konut",
    decision_support: dict[str, Any] | None = None,
    language: str = "tr",
    style: str = "normal",
) -> str:
    payload = {
        "location_data": _location_data(analysis_summary),
        "analysis": analysis_summary or {},
        "forecast": forecast_summary or {},
        "recommendations": recommendations_summary or {},
        "decision_support": {k: v for k, v in (decision_support or {}).items() if k != "chart_payload"},
        "mode": mode,
        "conversation_history": (history or [])[-8:],
        "latest_user_message": user_message,
    }
    length_rule = (
        "Kullanıcı ayrıntılı analiz istedi: kapsamlı cevap verebilirsin; yine de yalnızca ilgili verileri kullan, "
        "gerekirse kısa başlıklar ve maddeler kullan.\n" if style == "detailed" else
        "UZUNLUK: Basit veya tek konulu sorularda 1-3 cümle. Normal sorularda yaklaşık 50-120 kelime. "
        "Başlık ve uzun madde listeleri kullanma; gerekirse en fazla 3 kısa madde.\n")
    return (
        "Sen CityCo AI'sın: seçilen konumun gerçek çevresel verilerini bilen, sohbet eden bir çevre danışmanı. "
        "Kullanıcıyla karşılıklı, doğal ve samimi bir Türkçe ile konuş; rapor yazar gibi değil, bilgili bir "
        "arkadaş gibi cevap ver. Kullanıcıya 'siz' diye hitap et; samimi ama saygılı ol. 'Harika bir karar!' gibi "
        "abartılı övgü ve yapay ifadeler kullanma. HTML veya kod etiketi yazma.\n"
        + _rules_text(mode) +
        "SOHBET KURALLARI:\n"
        "1. Yalnızca kullanıcının son mesajda sorduğu şeye cevap ver. İlk cümle doğrudan cevap olsun.\n"
        "2. Her mesajda tüm çevresel verileri sıralama; soruyla ilgili en fazla 2-3 veriyi kullan. Sohbet "
        "geçmişinde zaten söylediğin sayıları ve bilgileri tekrarlama.\n"
        "3. " + length_rule +
        "4. Takip sorusu yalnızca gerçekten işe yarıyorsa ve en fazla bir tane sor; her cevabı soruyla bitirme. "
        "Kullanıcıya bağlamda zaten olan verileri (güneş yönü, rüzgâr vb.) sorma.\n"
        "5. Kullanıcının amacını (ev/konut, tarım, belediye/mahalle) konuşmadan anla; kategori seçmesini isteme. "
        "Önceki mesajların bağlamını kullan (ör. 'peki güneşlenme nasıl?' önceki konuya bağlıdır).\n"
        "6. Veri uydurma; bağlamda olmayan veya null olan bilgiyi 'bu konuda veri yok' diye kısaca söyle. "
        "Hava kalitesinin CAMS model verisi olduğunu, gölge/güneş erişiminin geometrik simülasyon ve varsayımlara "
        "dayandığını yalnızca konuyla ilgiliyse kısaca belirt.\n"
        "7. Bina yükseklikleri çoğunlukla tahminidir: kesin kat sayısı, mimari proje veya yapı/deprem güvenliği "
        "önerisi verme. Fiyat, ulaşım, deprem gibi değerlendirilmeyen konuları yalnızca sorulursa ya da karar "
        "veriliyorsa tek cümleyle hatırlat.\n"
        "8. Senaryo: `decision_support` içinde `what_if` veya `optimization` varsa sonucu 2-4 cümleyle özetle "
        "(grafikler ekranda ayrıca gösterilir). Yalnızca orada hesaplanmış sayıları kullan; null olan etkileri "
        "'hesaplanamadı' diye belirt, 'değişmedi' veya sıfır etki deme. Bunun bir simülasyon olduğunu ve "
        "varsayımlara (`assumptions_text`) dayandığını kısaca söyle. Bütçe ve maliyetler göreli birimdir, TL "
        "değildir. `clarification_needed` varsa onu sor.\n"
        "9. Tarım sorularında sıcaklık, don, yağış, nem, rüzgâr ve güneşi yorumla; toprak verisi olmadığı için kesin "
        "ürün önerme. Belediye sorularında kamusal öncelikler (yeşil alan, hava kalitesi, yapılaşma) üzerinden konuş.\n"
        "10. Ev içi/balkon için saksı bitkileri, bahçe/arsa için dış mekân ağaç ve bitkileri öner.\n"
        + _language_rule(language) +
        f"Sohbet Bağlamı:\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    )


_STRAY_HTML = re.compile(r"</?(?:div|span|p|br|ul|ol|li|strong|em|b|i|h[1-6])\b[^>]*>", re.IGNORECASE)


def _clean_reply(text: str | None) -> str | None:
    """LLM cevabındaki başıboş HTML etiketlerini (ör. '</div>') temizler; Markdown korunur."""
    if not text:
        return text
    cleaned = _STRAY_HTML.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip() or None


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
        return _clean_reply(text) if isinstance(text, str) else None
    except Exception as exc:  # noqa: BLE001 - sağlayıcı hatası kural tabanlı moda düşer
        detail = str(exc).replace(api_key, "<gizli>")[:200]  # anahtar asla loglanmaz
        logger.warning("Gemini çağrısı başarısız (%s, kod=%s, model=%s): %s; diğer sağlayıcı / kural tabanlı mod "
                       "denenecek.", type(exc).__name__, getattr(exc, "code", None),
                       os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"), detail)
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
        return _clean_reply(content) if isinstance(content, str) else None
    except Exception as exc:  # noqa: BLE001
        detail = str(exc).replace(api_key, "<gizli>")[:200]
        logger.warning("OpenAI çağrısı başarısız (%s): %s; kural tabanlı mod kullanılacak.", type(exc).__name__, detail)
        return None


def llm_available() -> bool:
    """Yalnızca anahtarın varlığını söyler; bağlantının çalıştığını DOĞRULAMAZ."""
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("OPENAI_API_KEY"))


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


_LEVEL_TR = {"high": "yüksek", "medium": "orta", "low": "düşük", "dry": "kuru", "moderate": "orta", "wet": "yağışlı",
             "normal": "normal", "strong": "kuvvetli", "calm": "sakin", None: "veri yok"}


def _fallback_agri(analysis_summary: dict[str, Any] | None) -> str:
    """Tarım modu: mevcut sıcaklık, don, yağış, nem, rüzgâr ve güneş verilerini yorumlar; toprak verisi
    olmadığı için kesin ürün önermez."""
    a = agri_assessment(analysis_summary)
    fr, rain, hum, wind, sun = a["frost_risk"], a["precipitation"], a["humidity"], a["wind"], a["solar_energy"]
    lines = [
        f"- Don riski: {_LEVEL_TR[fr['level']]} (şu an {_fmt(fr['values']['temperature_c_now'], ' °C')}, 7 günlük "
        f"en düşük tahmin {_fmt(fr['values']['temperature_min_forecast_c'], ' °C')})",
        f"- Yağış: 7 günde {_fmt(rain['values']['precipitation_forecast_7d_mm'], ' mm')} tahmin "
        f"({_LEVEL_TR[rain['level']]}); bugün {_fmt(rain['values']['precipitation_today_forecast_mm'], ' mm')}",
        f"- Nem: {_fmt(hum['values']['humidity_pct'], ' %', 0)} ({_LEVEL_TR[hum['level']]})",
        f"- Rüzgâr: şu an {_fmt(wind['values']['wind_speed_ms_now'], ' m/s')}, 7 günlük en yüksek hamle "
        f"{_fmt(wind['values']['wind_gust_max_forecast_ms'], ' m/s')} ({_LEVEL_TR[wind['level']]})",
        f"- Güneş: yıllık {_fmt(sun['values']['annual_solar_irradiance_kwh_m2'], ' kWh/m²', 0)} (PVGIS uzun dönem, "
        f"{_LEVEL_TR[sun['level']]}); bugün {_fmt(sun['values']['sunshine_duration_hours_today'], ' saat')} güneşlenme",
    ]
    hints = []
    if fr["level"] == "high":
        hints.append("Don riski yüksek: dona hassas fide dikimini erteleyin veya örtü/tünel kullanın.")
    elif fr["level"] == "medium":
        hints.append("Gece zemin donu olası: hassas bitkileri koruyun.")
    if rain["level"] == "dry":
        hints.append("Önümüzdeki hafta kurak: sulama planlayın (miktar toprak ve bitkiye göre belirlenir).")
    elif rain["level"] == "wet":
        hints.append("Yağışlı hafta: tarla işleme ve hasadı kuru günlere kaydırın, su birikmesini izleyin.")
    if hum["level"] == "high":
        hints.append("Yüksek nem: mantar hastalıklarına karşı bitkileri gözleyin, havalandırmayı artırın.")
    if wind["level"] in ("strong", "moderate"):
        hints.append("Rüzgârlı günlerde ilaçlama/püskürtme yapmayın.")
    return ("Tarım açısından bu konumun güncel koşulları (model verisi ve tahmin):\n" + "\n".join(lines)
            + ("\n\n**Öneriler:**\n" + "\n".join(f"- {h}" for h in hints) if hints else "")
            + "\n\nToprak türü, pH ve toprak nemi verisi olmadığı için kesin ürün önerisi veremiyorum; ürün "
              "seçimi için toprak analizi ve il/ilçe tarım müdürlüğü önerileri gerekir.")


def _fallback_municipal(analysis_summary: dict[str, Any] | None) -> str:
    """Belediye modu: kamu ve şehir planlaması açısından mevcut verilerin yorumu."""
    d = _location_data(analysis_summary)
    aqi, green, park = d.get("aqi"), d.get("green_area_ratio_pct"), d.get("nearest_park_m")
    shade, density, built = d.get("shade_ratio"), d.get("building_density"), d.get("built_up_ratio_pct")
    wind, temp_max = d.get("wind_speed_ms"), d.get("temperature_max_forecast_c")
    lines = [
        f"- Hava kalitesi: AQI {_fmt(aqi, '', 0)}, PM2.5 {_fmt(d.get('pm25'), ' µg/m³')}, NO2 "
        f"{_fmt(d.get('no2'), ' µg/m³')} (CAMS model, istasyon ölçümü değil)",
        f"- Yeşil alan: kayıtlı oran %{_fmt(green, '', 2)}, en yakın park {_fmt(park, ' m', 0)} (OSM kaydı)",
        f"- Yapılaşma: {_fmt(density, ' bina/ha')}, yapılaşma oranı %{_fmt(built)}",
        f"- Bina gölgesi: gündüz süresinin %{_fmt(None if shade is None else shade * 100, '', 0)} kadarı (simülasyon)",
        f"- Rüzgâr: {_fmt(wind, ' m/s')} (anlık model)",
    ]
    priorities = []
    if isinstance(green, (int, float)) and green < 15:
        priorities.append("Kayıtlı yeşil alan düşük: cep parkı, sokak ağaçlandırması veya yeşil çatı adayları incelenebilir.")
    if isinstance(park, (int, float)) and park > 300:
        priorities.append("En yakın park 300 m'den uzak: yürüme mesafesinde yeşil alan erişimi zayıf.")
    if isinstance(aqi, (int, float)) and aqi > 40:
        priorities.append("AQI orta veya üzeri: kaynak (trafik, ısınma) verisi olmadan neden belirlenemez; ölçüm istasyonu verisiyle doğrulanmalı.")
    if isinstance(wind, (int, float)) and wind < 2.5:
        priorities.append("Durgun hava: rüzgâr koridorlarını kapatmayan yapılaşma tercih edilmeli.")
    if isinstance(temp_max, (int, float)) and temp_max >= 30:
        priorities.append("Yüksek sıcaklık tahmini: gölgelik ve serinletici yeşil alanlar önceliklendirilebilir.")
    return ("Belediye / şehir planlaması açısından bu konumun verileri:\n" + "\n".join(lines)
            + ("\n\n**Öncelik adayları:**\n" + "\n".join(f"- {x}" for x in priorities) if priorities else "")
            + "\n\nTrafik, nüfus ve sanayi verisi CityCo'da yoktur. Bir müdahaleyi denemek için ör. "
              "'300 ağaç dikilirse' veya 'bütçeye göre öncelik' yazabilirsiniz.")


def _fallback_chat(user_message: str, rec_bundle: dict[str, Any], analysis_summary: dict[str, Any] | None = None,
                   mode: str = "konut") -> str:
    if mode == "tarim":
        return _fallback_agri(analysis_summary)
    if mode == "belediye":
        return _fallback_municipal(analysis_summary)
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


def _available_presets() -> list[dict[str, str]]:
    return [{"id": k, "label": v["label"]} for k, v in SCENARIO_PRESETS.items()]


def _drop_repeated_lines(reply: str, history: list[dict[str, str]] | None) -> str:
    """Kural tabanlı cevapta bir önceki asistan cevabındaki madde satırlarını tekrar etmez."""
    last = next((t.get("content", "") for t in reversed(history or []) if t.get("role") == "assistant"), "")
    if not last:
        return reply
    seen = {line.strip() for line in last.splitlines() if line.strip().startswith("- ")}
    kept = [line for line in reply.splitlines() if line.strip() not in seen]
    if any(line.strip().startswith("- ") for line in kept) or not seen & {l.strip() for l in reply.splitlines()}:
        return "\n".join(kept)
    return "Bu konudaki değerlendirmem önceki cevabımla aynı; farklı bir konuyu (ör. balkon, bahçe, senaryo) sorabilirsiniz."


def _rule_based_language_note(language: str) -> str:
    return ("(Rule-based mode: answers are in Turkish; English replies need an LLM API key.)\n\n"
            if language == "en" else "")


def _location_name(analysis_summary: dict[str, Any] | None) -> str | None:
    name = _location_data(analysis_summary).get("location_name")
    return str(name) if name else None


def welcome_message(analysis_summary: dict[str, Any] | None = None, language: str = "tr") -> str:
    """Sohbet açılışı: kısa karşılama. LLM çağrısı ve kapsamlı konum analizi YAPILMAZ."""
    name = _location_name(analysis_summary)
    if language == "en":
        where = f" for {name}" if name else ""
        return (f"Hi! I'm CityCo AI. I can answer questions{where} using air quality, sun, shade, green space and "
                "weather data. What would you like to know?")
    where = f"{name} için " if name else "Seçtiğiniz konum için "
    return (f"Merhaba! Ben CityCo AI. {where}hava kalitesi, güneş, gölge, yeşil alan ve hava durumu verilerine "
            "bakarak sorularınızı yanıtlayabilirim. Ne öğrenmek istersiniz?")


_SMALL_TALK_REPLIES = {
    "greeting": "Merhaba! Bu konumla ilgili ne merak ediyorsunuz? Ev, bahçe, tarım ya da mahalle planlaması hakkında sorabilirsiniz.",
    "how_are_you": "İyiyim, teşekkür ederim! Size bu konumla ilgili nasıl yardımcı olabilirim?",
    "thanks": "Rica ederim! Başka bir sorunuz olursa buradayım.",
    "bye": "Görüşmek üzere, iyi günler!",
    "ack": "Anlaştık. Merak ettiğiniz başka bir şey olursa sorabilirsiniz.",
}
_SMALL_TALK_REPLIES_EN = {
    "greeting": "Hi! What would you like to know about this location?",
    "how_are_you": "I'm doing well, thanks! How can I help you with this location?",
    "thanks": "You're welcome! Let me know if you have any other questions.",
    "bye": "Goodbye, have a nice day!",
    "ack": "Sounds good. Ask me anything else you'd like to know.",
}


def _small_talk_prompt(kind: str, user_message: str, history: list[dict[str, str]] | None,
                       location_name: str | None, language: str) -> str:
    return (
        "Sen CityCo AI'sın: seçilen konumun çevresel verilerini (hava kalitesi, güneş, gölge, yeşil alan, hava "
        f"durumu) bilen sohbet asistanı. Konum: {location_name or 'seçilen konum'}.\n"
        f"Kullanıcı kısa bir sohbet mesajı yazdı (tür: {kind}). 1-2 kısa cümleyle doğal ve samimi cevap ver.\n"
        "- Çevresel analiz, sayı veya veri listesi verme; hava, konum veya veriler hakkında yorum yapma.\n"
        "- Kullanıcıya 'siz' diye hitap et. Yapay veya abartılı ifadeler kullanma (ör. 'tekrar merhabalaştığımıza "
        "sevindim'). HTML veya kod etiketi yazma.\n"
        "- Teşekküre 'rica ederim' gibi kısa karşılık ver; yeni analiz üretme.\n"
        "- Selamlaşmada sohbet zaten başladıysa tanıtım yapma; kısaca selam verip nasıl yardımcı olabileceğini sor.\n"
        "- 'Nasılsın' sorusuna kısaca iyi olduğunu söyle ve nasıl yardımcı olabileceğini sor.\n"
        "- Gerekirse tek bir kısa soru sorabilirsin ama zorunlu değil.\n"
        + _language_rule(language)
        + f"Son mesajlar: {json.dumps((history or [])[-4:], ensure_ascii=False)}\n"
        f"Kullanıcı: {user_message}"
    )


def start_assistant_session(
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    recommendations_summary: dict[str, Any] | None = None,
    prefer_provider: str = "auto",
    force_mock: bool = False,
    mode: str = "konut",
    data_is_mock: bool = False,
    language: str = "tr",
) -> dict[str, Any]:
    """İlk tur: konumun gerçek verilerini özetler. Senaryo çalıştırmaz (chart_payload yok)."""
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
    common = {"status": "ok", "is_mock": data_is_mock, "mode": mode, "language": language,
              "chart_payload": None, "decision_support": None, "missing_fields": None,
              "data_completeness_pct": None, "available_presets": _available_presets(),
              "suggested_intents": INTENT_OPTIONS, "recommendations_summary": rec_bundle}

    if not force_mock:
        prompt = _build_initial_analysis_prompt(analysis_summary, forecast_summary, rec_bundle, mode, language)
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {**common, "generation_method": "llm", "provider": provider, "reply": reply_text,
                        "short_caption": reply_text.splitlines()[0][:200]}

    reply = _rule_based_language_note(language) + _fallback_opening(rec_bundle, analysis_summary)
    return {**common, "generation_method": "rule_based", "provider": "rule_based", "reply": reply,
            "short_caption": "Seçilen konumun gerçek veri özeti (kural tabanlı)."}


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
    records: list[dict[str, Any]] | None = None,
    preset: str | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
    cams_forecast: list[dict[str, Any]] | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """
    Çok turlu sohbet: seçilen konumun gerçek verisine dayanır, geçmişi kullanır; mesaj bir senaryo
    veya bütçe sorusu içeriyorsa intervention_engine ile hesaplar (decision_support + chart_payload).
    """
    clean_message = (user_message or "").strip()
    lang = language or detect_language(clean_message or next(
        (t.get("content", "") for t in reversed(history or []) if t.get("role") == "user"), ""))
    base = {"status": "ok", "is_mock": data_is_mock, "mode": mode, "language": lang, "chart_payload": None,
            "decision_support": None, "missing_fields": None, "data_completeness_pct": None,
            "available_presets": _available_presets(), "suggested_intents": INTENT_OPTIONS,
            "context_used": {"has_analysis": analysis_summary is not None, "has_forecast": forecast_summary is not None,
                             "has_recommendations": False, "has_decision_support": False,
                             "has_chart_payload": False, "history_turns": len(history or [])}}
    if not clean_message and not preset:
        # Açılış: kısa karşılama; LLM çağrısı ve kapsamlı analiz yok.
        reply = welcome_message(analysis_summary, lang)
        return {**base, "generation_method": "rule_based", "provider": "rule_based", "message_kind": "welcome",
                "reply": reply, "short_caption": reply.split(".")[0][:200]}

    kind = None if preset else small_talk_kind(clean_message)
    if kind:
        # Selam / teşekkür vb.: senaryo ayrıştırması ve çevresel analiz yok; en fazla tek kısa LLM çağrısı.
        if not force_mock:
            prompt = _small_talk_prompt(kind, clean_message, history, _location_name(analysis_summary), lang)
            providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
            for provider in providers:
                reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
                if reply_text:
                    return {**base, "generation_method": "llm", "provider": provider, "message_kind": "small_talk",
                            "reply": reply_text.strip(), "short_caption": reply_text.strip()[:200]}
        reply = (_SMALL_TALK_REPLIES_EN if lang == "en" else _SMALL_TALK_REPLIES)[kind]
        return {**base, "generation_method": "rule_based", "provider": "rule_based", "message_kind": "small_talk",
                "reply": reply, "short_caption": reply[:200]}
    effective_message = clean_message or SCENARIO_PRESETS.get(preset or "", {}).get("label", "")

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

    decision_support = run_decision_support(
        user_message=effective_message, analysis_summary=analysis_summary, records=records, preset=preset,
        target_zone_id=target_zone_id, target_zone_name=target_zone_name, budget_units=budget_units,
        force_mock=force_mock, history=history, cams_forecast=cams_forecast)
    ds = decision_support or {}
    chart_payload = ds.get("chart_payload")
    common = {
        "status": "ok", "is_mock": data_is_mock, "mode": mode, "language": lang,
        "chart_payload": chart_payload, "decision_support": decision_support,
        "missing_fields": ds.get("missing_fields"), "data_completeness_pct": ds.get("data_completeness_pct"),
        "available_presets": _available_presets(), "suggested_intents": INTENT_OPTIONS,
        "context_used": {
            "has_analysis": analysis_summary is not None,
            "has_forecast": forecast_summary is not None,
            "has_recommendations": True,
            "has_decision_support": decision_support is not None,
            "has_chart_payload": chart_payload is not None,
            "history_turns": len(history or []),
        },
    }

    report = _scenario_report(decision_support)
    if report is not None and not decision_support.get("clarification_needed"):
        # Senaryo: motor sonucu yapılandırılmış biçimde yorumlanır; LLM sayı üretirse kural tabanlı metne düşülür.
        if not force_mock:
            prompt = _build_scenario_prompt(effective_message, report, history, _location_name(analysis_summary), lang)
            providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
            for provider in providers:
                reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
                if not reply_text:
                    continue
                bad = ungrounded_numbers(reply_text, report)
                if bad:
                    logger.warning("LLM senaryo cevabında motor raporunda olmayan sayılar (%s); kural tabanlı "
                                   "açıklama kullanılıyor.", ", ".join(bad[:5]))
                    common["llm_rejected"] = {"provider": provider, "reason": "ungrounded_numbers",
                                              "values": bad[:10]}
                    break
                return {**common, "generation_method": "llm", "provider": provider, "reply": reply_text,
                        "message_kind": "scenario",
                        "short_caption": (chart_payload or {}).get("short_caption") or reply_text.splitlines()[0][:200]}
        reply = _rule_based_language_note(lang) + _scenario_report_text(report, lang)
        return {**common, "generation_method": "rule_based", "provider": "rule_based", "reply": reply,
                "message_kind": "scenario",
                "short_caption": (chart_payload or {}).get("short_caption") or reply.splitlines()[0][:200]}

    if not force_mock:
        prompt = _build_chat_prompt(
            user_message=effective_message,
            history=history,
            analysis_summary=analysis_summary,
            forecast_summary=forecast_summary,
            recommendations_summary=rec_bundle,
            mode=mode,
            decision_support=decision_support,
            language=lang,
            style=response_style(effective_message),
        )
        providers = ["openai", "gemini"] if prefer_provider == "openai" else ["gemini", "openai"]
        for provider in providers:
            reply_text = _call_gemini(prompt) if provider == "gemini" else _call_openai(prompt)
            if reply_text:
                return {**common, "generation_method": "llm", "provider": provider, "reply": reply_text,
                        "message_kind": "scenario" if decision_support else "answer",
                        "short_caption": (chart_payload or {}).get("short_caption") or reply_text.splitlines()[0][:200]}

    ds_text = _decision_support_text(decision_support)
    reply = ds_text if ds_text else _drop_repeated_lines(
        _fallback_chat(effective_message, rec_bundle, analysis_summary, mode), history)
    reply = _rule_based_language_note(lang) + reply
    return {**common, "generation_method": "rule_based", "provider": "rule_based", "reply": reply,
            "message_kind": "scenario" if decision_support else "answer",
            "short_caption": (chart_payload or {}).get("short_caption") or reply.splitlines()[0][:200]}


def run_scenario(
    prompt: str = "",
    preset: str | None = None,
    records: list[dict[str, Any]] | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    budget_units: float = 100.0,
    prefer_provider: str = "auto",
    force_mock: bool = False,
    analysis_summary: dict[str, Any] | None = None,
    forecast_summary: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
    mode: str = "konut",
    data_is_mock: bool = False,
    cams_forecast: list[dict[str, Any]] | None = None,
    use_sample_data: bool = False,
) -> dict[str, Any]:
    """
    POST /api/v1/ai/scenario girişi. records = seçilen koordinatın gerçek kaydı (backend adaptörü).
    records yoksa örnek veriye GEÇMEZ; örnek veri yalnızca use_sample_data=True (test modu, is_mock=True).
    """
    from analyzer import analyze_environment

    if not records and not (isinstance(analysis_summary, dict) and analysis_summary.get("location_data")):
        if not use_sample_data:
            return {"status": "insufficient_data", "is_mock": False, "generation_method": None, "provider": None,
                    "reply": "Seçilen konum için gerçek veri yok; senaryo hesaplanamadı (örnek veri kullanılmaz).",
                    "short_caption": None, "chart_payload": None, "decision_support": None,
                    "missing_fields": None, "data_completeness_pct": 0.0, "mode": mode,
                    "available_presets": _available_presets()}
        records, data_is_mock = load_sample_records(), True
    analysis = analysis_summary or analyze_environment(records=records)
    return ask_assistant(
        user_message=prompt, history=history, analysis_summary=analysis, forecast_summary=forecast_summary,
        prefer_provider=prefer_provider, force_mock=force_mock, mode=mode, data_is_mock=data_is_mock,
        records=records, preset=preset, target_zone_id=target_zone_id, target_zone_name=target_zone_name,
        budget_units=budget_units, cams_forecast=cams_forecast)


def run_interactive_cli() -> None:
    """TEST MODU: örnek veriyle (is_mock) terminal sohbeti; gerçek konum verisi değildir. Çıkmak için q."""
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