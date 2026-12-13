"""CityCo müdahale senaryoları, bütçe önceliklendirmesi ve grafik verisi (chart_payload).

Gerçek veri ilkeleri (CityCo entegrasyonu):
- Girdi, seçilen koordinatın gerçek backend kaydıdır (services/ai_adapter.to_ai_record). Kayıt yoksa
  örnek veriye geçilmez: status = "insufficient_data".
- Eksik alanlar referans/varsayılan değerlerle DOLDURULMAZ; missing_fields içinde açıkça raporlanır.
- Ağaç, GES, trafik ve yeşil alan müdahalelerinin yerel AQI/PM2.5/NO2/sıcaklık etkisi için doğrulanmış katsayı
  yoktur; bu etkiler hesaplanmaz (null + nitel açıklama). Kaynaklı modellerle hesaplanabilen büyüklükler
  (ağaç ek karbon tutumu, taç ve dikim alanı, PVGIS ışınımıyla GES üretimi, önlenen şebeke emisyonu) ayrı
  "tahmin" kartları olarak verilir (bkz. scenario_models.py).
- Kullanıcının açıkça verdiği değişken değişiklikleri (ör. "PM2.5 10 azalırsa") EcoRisk formülüyle
  yeniden hesaplanır; bu bir "ya olursa" senaryosudur, müdahale sonucu tahmini değildir.
- Gerçek kayıtlar hiçbir zaman değiştirilmez (kopya üzerinde çalışılır).
"""

from __future__ import annotations

import copy
import json
from typing import Any

import scenario_models as sm
from analyzer import analyze_environment, compute_eco_risk

# Senaryo motorunun kullandığı ve CityCo backend'inin sağlayabildiği alanlar.
SCENARIO_FIELDS: tuple[str, ...] = (
    "aqi", "pm25", "no2", "temperature_c", "wind_speed_ms",
    "green_area_ratio_pct", "annual_solar_irradiance", "building_count",
)
# Örnek veri şemasında bulunan ama CityCo'nun gerçek veri kaynaklarında olmayan alanlar (asla varsayılmaz).
NOT_AVAILABLE_FIELDS: tuple[str, ...] = ("traffic_density", "tree_count", "suitable_rooftop_m2", "building_spacing_m")

# Geriye dönük uyumluluk için ad korunur; artık eksik değer doldurmak için KULLANILMAZ.
DEFAULT_REFERENCE_VALUES: dict[str, float] = {}

SIMULATION_ASSUMPTIONS: dict[str, Any] = {
    "trees": sm.TREE_ASSUMPTIONS,
    "solar": sm.SOLAR_ASSUMPTIONS,
    "green_area_default_boost_pct_points": sm.GREEN_DEFAULT_BOOST_PCT_POINTS,
    "models": "Hesap modelleri ve kaynakları: ai/scenario_models.py (Nowak 2013, Roman & Scatena 2011, "
              "McPherson 2016, IEC 61724 + PVGIS, ETKB 2024, WHO 2021).",
    "air_quality_effects": "Ağaçlandırma, GES, trafik kapatma ve yeşil alanın yerel AQI/PM2.5/NO2/sıcaklık etkisi "
                           "doğrulanmış bir model olmadan hesaplanamaz; bu nedenle null bırakılır ve nitel açıklanır.",
    "cost_units": "Göreli maliyet birimi (varsayım; TL veya gerçek fiyat değildir).",
}

INTERVENTION_COST_UNITS = {"tree_planting": 25.0, "green_roof": 30.0, "solar_rooftop": 35.0, "traffic_calming": 40.0}
VARIABLE_UNITS = {"aqi": "Avrupa AQI", "pm25": "µg/m³", "no2": "µg/m³", "temperature_c": "°C", "wind_speed_ms": "m/s"}
VARIABLE_RANGES = {"aqi": (0, 500), "pm25": (0, 1000), "no2": (0, 1000), "temperature_c": (-50, 60),
                   "wind_speed_ms": (0, 60)}


def _num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _risk_to_color(risk_score: float | None) -> str | None:
    if risk_score is None:
        return None
    if risk_score >= 65.0:
        return "red"
    if risk_score >= 45.0:
        return "orange"
    return "green"


def _flat(record: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}

    def walk(data: Any) -> None:
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, dict):
                    walk(v)
                else:
                    out.setdefault(str(k).strip().lower(), v)

    walk(record)
    return out


def _metrics(raw: dict[str, Any], zone: dict[str, Any]) -> dict[str, Any]:
    """Ham kayıt + analiz bölgesi alanları; eksik olan None kalır (asla varsayılan değer yok)."""
    flat = _flat(raw) if isinstance(raw, dict) else {}
    keys = set(SCENARIO_FIELDS) | set(NOT_AVAILABLE_FIELDS) | {"eco_risk_score", "location_id", "location_name"}
    out: dict[str, Any] = {}
    for key in keys:
        val = zone.get(key) if zone.get(key) is not None else flat.get(key)
        out[key] = val if key in ("location_id", "location_name") else _num(val)
    if out.get("annual_solar_irradiance") is None:
        out["annual_solar_irradiance"] = _num(flat.get("annual_ghi_kwh_m2"))
    return out


def inspect_missing_fields(metrics: dict[str, Any]) -> dict[str, Any]:
    missing = [f for f in SCENARIO_FIELDS if metrics.get(f) is None]
    present = len(SCENARIO_FIELDS) - len(missing)
    return {
        "missing_fields": missing,
        "not_available_in_cityco": list(NOT_AVAILABLE_FIELDS),
        "data_completeness_pct": round(present / len(SCENARIO_FIELDS) * 100.0, 1),
        "is_degraded": bool(missing),
        "imputed_defaults": {},
    }


def _prepare(records: list[dict[str, Any]] | None) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(ham kayıt, analiz bölgesi) çiftleri. Kayıt yoksa boş liste: örnek veriye geçilmez."""
    raw_list = [r for r in (records or []) if isinstance(r, dict)]
    if not raw_list:
        return []
    zones = analyze_environment(records=raw_list).get("zones") or []
    return list(zip(raw_list, zones))


# --------------------------------------------------------------------------- optimization


def _candidates(m: dict[str, Any]) -> list[dict[str, Any]]:
    """Sezgisel öncelik puanları: yalnızca mevcut verilerle; eksik girdiler raporlanır."""

    def build(cid: str, title: str, terms: list[tuple[str, float | None]], rationale: str,
              extra_missing: list[str] | None = None) -> dict[str, Any]:
        used = [(name, val) for name, val in terms if val is not None]
        missing = sorted({name for name, val in terms if val is None} | set(extra_missing or []))
        benefit = round(sum(val for _, val in used), 2) if used else None
        cost = INTERVENTION_COST_UNITS[cid]
        return {
            "id": cid, "title": title, "computable": benefit is not None,
            "estimated_benefit": benefit, "cost_units": cost,
            "efficiency_ratio": round(benefit / cost, 3) if benefit is not None else None,
            "missing_inputs": missing, "rationale": rationale,
        }

    green, pm25, no2 = m.get("green_area_ratio_pct"), m.get("pm25"), m.get("no2")
    wind, annual, bcount, aqi = m.get("wind_speed_ms"), m.get("annual_solar_irradiance"), m.get("building_count"), m.get("aqi")

    def fmt(v: float | None, unit: str = "", d: int = 1) -> str:
        return "veri yok" if v is None else f"{v:.{d}f}{unit}"

    items = [
        build("tree_planting", "Rüzgâr Uyumlu Ağaçlandırma",
              [("green_area_ratio_pct", None if green is None else max(0.0, 30.0 - green) * 1.1),
               ("pm25", None if pm25 is None else max(0.0, pm25 - 15.0) * 0.45)],
              f"Kayıtlı yeşil alan %{fmt(green)}, PM2.5 {fmt(pm25, ' µg/m³')} (CAMS model)."),
        build("green_roof", "Yaygın Yeşil Çatı Uygulaması",
              [("green_area_ratio_pct", None if green is None else max(0.0, 25.0 - green) * 0.95),
               ("aqi", None if aqi is None else max(0.0, aqi - 50.0) * 0.15),
               ("building_count", None if bcount is None else min(30.0, bcount) * 0.2)],
              f"Yeşil alan %{fmt(green)}, AQI {fmt(aqi, '', 0)}, analiz alanında {fmt(bcount, '', 0)} bina (OSM)."),
        build("solar_rooftop", "Çatı Tipi Fotovoltaik (GES) Kurulumu",
              [("annual_solar_irradiance", None if annual is None else max(0.0, annual - 1100.0) * 0.05),
               ("building_count", None if bcount is None else min(30.0, bcount) * 0.3)],
              f"PVGIS yıllık ışınım {fmt(annual, ' kWh/m²', 0)}, {fmt(bcount, '', 0)} bina; uygun çatı alanı bilinmiyor.",
              extra_missing=["suitable_rooftop_m2"]),
        build("traffic_calming", "Trafik Sakinleştirme / Düşük Emisyon Koridoru",
              [("no2", None if no2 is None else max(0.0, no2 - 25.0) * 0.35),
               ("wind_speed_ms", None if wind is None else (8.0 if wind < 2.5 else 2.0))],
              f"NO2 {fmt(no2, ' µg/m³')} (CAMS model), rüzgâr {fmt(wind, ' m/s')}; trafik yoğunluğu verisi yok.",
              extra_missing=["traffic_density"]),
    ]
    items.sort(key=lambda x: (x["efficiency_ratio"] is None, -(x["efficiency_ratio"] or 0), -(x["estimated_benefit"] or 0)))
    return items


def optimize_interventions(
    records: list[dict[str, Any]] | None = None,
    budget_units: float = 100.0,
    max_interventions_per_zone: int = 2,
) -> dict[str, Any]:
    pairs = _prepare(records)
    base = {"budget_units": budget_units, "budget_unit_label": "göreli birim (para birimi değildir)",
            "assumptions": SIMULATION_ASSUMPTIONS,
            "score_type": "Sezgisel öncelik puanı (fiziksel etki veya doğrulanmış model değildir)."}
    if not pairs:
        return {**base, "status": "insufficient_data", "headline": "Konum verisi olmadan öncelik planı oluşturulamaz.",
                "zone_priorities": [], "selected_plan": [], "total_cost_units": 0.0,
                "total_estimated_benefit": None, "missing_fields_report": []}

    ranked = sorted(pairs, key=lambda p: (_num(p[1].get("eco_risk_score")) is None,
                                           -(_num(p[1].get("eco_risk_score")) or 0)))
    remaining, total_cost, total_benefit = max(0.0, float(budget_units)), 0.0, 0.0
    priorities, plan, missing_report = [], [], []
    for idx, (raw, zone) in enumerate(ranked, start=1):
        m = _metrics(raw, zone)
        name = m.get("location_name") or f"Konum-{idx}"
        risk = m.get("eco_risk_score")
        cands = _candidates(m)
        missing_report.append({"location_name": name, **inspect_missing_fields(m)})
        priorities.append({"priority_rank": idx, "location_id": m.get("location_id"), "location_name": name,
                           "eco_risk_score": risk, "color_code": _risk_to_color(risk),
                           "top_intervention": next((c["title"] for c in cands if c["computable"]), None),
                           "candidate_comparison": cands})
        picked = []
        for item in cands:
            if len(picked) >= max(1, int(max_interventions_per_zone)):
                break
            if item["computable"] and item["cost_units"] <= remaining:
                remaining = round(remaining - item["cost_units"], 2)
                total_cost = round(total_cost + item["cost_units"], 2)
                total_benefit = round(total_benefit + item["estimated_benefit"], 2)
                picked.append(item)
        if picked:
            plan.append({"priority_rank": idx, "location_id": m.get("location_id"), "location_name": name,
                         "eco_risk_score": risk, "interventions": picked})

    first = priorities[0]
    top = plan[0]["interventions"] if plan else []
    risk_txt = "veri yok" if first["eco_risk_score"] is None else f"{first['eco_risk_score']}/100"
    headline = (f"'{first['location_name']}' (EcoRisk: {risk_txt}) için {budget_units:g} göreli bütçe birimiyle "
                f"öne çıkan müdahaleler: {', '.join(i['title'] for i in top)}. Bu sezgisel bir önceliklendirmedir; "
                "bütçe ve maliyetler göreli birimdir, TL veya gerçek fiyat değildir." if top else
                "Mevcut veri ve bütçeyle hesaplanabilir bir müdahale önceliği oluşturulamadı.")
    return {**base, "status": "ok", "headline": headline, "remaining_budget_units": remaining,
            "total_cost_units": total_cost, "total_estimated_benefit": total_benefit,
            "zone_priorities": priorities, "selected_plan": plan, "missing_fields_report": missing_report}


# --------------------------------------------------------------------------- what-if

TURKEY_BBOX = (35.8, 42.2, 25.6, 44.9)  # lat_min, lat_max, lon_min, lon_max

VARIABLE_LABELS = {"aqi": "Avrupa AQI", "pm25": "PM2.5", "no2": "NO2", "temperature_c": "Sıcaklık",
                   "wind_speed_ms": "Rüzgâr hızı"}
CURRENT_FIELDS = (  # (id, etiket, birim, kaynak, ondalık)
    ("eco_risk_score", "EcoRisk", "/100", "CityCo sezgisel skoru", 1),
    ("aqi", "Avrupa AQI", "", "CAMS model", 0),
    ("pm25", "PM2.5", "µg/m³", "CAMS model", 1),
    ("no2", "NO2", "µg/m³", "CAMS model", 1),
    ("temperature_c", "Sıcaklık", "°C", "Open-Meteo model", 1),
    ("wind_speed_ms", "Rüzgâr", "m/s", "Open-Meteo model", 1),
    ("green_area_ratio_pct", "Kayıtlı yeşil alan", "%", "OSM (300 m yarıçap)", 1),
    ("built_up_ratio_pct", "Yapılaşma oranı", "%", "OSM (300 m yarıçap)", 1),
    ("building_count", "Bina sayısı", "", "OSM (300 m yarıçap)", 0),
    ("annual_solar_irradiance", "Yıllık yatay ışınım", "kWh/m²", "PVGIS 2005-2023", 0),
)
NOT_COMPUTED_REASONS = {
    "aqi": "Avrupa AQI birden çok kirleticinin saatlik ortalamalarından hesaplanır; bu müdahale için konuma "
           "uygulanabilir, doğrulanmış bir etki modeli yok.",
    "pm25": "Ağaç/yeşil alanın partikül etkisi tür, taç yapısı, sokak geometrisi ve rüzgâra bağlıdır "
            "(Janhäll 2015); yerel dağılım modeli olmadan sayısal değer üretilmez.",
    "no2": "NO2 esas olarak trafik kaynaklıdır; trafik verisi ve dağılım modeli olmadan hesaplanamaz.",
    "temperature_c": "Ağaç gölgesi altındaki yüzeyler belirgin biçimde serinler, ancak alan ortalamalı hava "
                     "sıcaklığı değişimi mikroklima modeli (ör. ENVI-met) gerektirir.",
    "eco_risk_score": "EcoRisk, AQI/PM2.5/NO2/sıcaklık bileşenlerinden hesaplanır; bu bileşenlerin müdahale "
                      "sonrası değeri bilinmediği için yeniden hesaplanmadı.",
}
QUALITATIVE = {
    "add_trees": {
        "short": "İlk 1-3 yılda fidanların taç alanı küçüktür; gölge ve karbon tutumu sınırlıdır. Bu dönemde "
                 "sulama ve bakım, ağaçların yaşaması için belirleyicidir.",
        "long": "10-20 yılda taç büyüdükçe gölge alanı ve karbon tutumu artar; gölgelenen yüzeylerde yaz sıcaklığı "
                "belirgin biçimde düşer. Partikül tutma etkisi küçük ve konuma bağlıdır; dar sokaklarda sık taç "
                "havalanmayı azaltabilir.",
    },
    "green_area_boost": {
        "short": "Geçirimli yüzey artışı yağmur suyu sızmasını hemen artırır; bitki örtüsü geliştikçe yüzey "
                 "sıcaklığı düşer.",
        "long": "Yeşil alan olgunlaştıkça gölge, serinletme ve biyoçeşitlilik faydası artar; hava kalitesine etkisi "
                "küçük ve konuma bağlıdır.",
    },
    "solar_buildings": {
        "short": "Kurulumdan hemen sonra elektrik üretir ve şebekeden çekilen elektriği azaltır.",
        "long": "Paneller yaklaşık 25 yıl boyunca yılda ~%0,5 verim kaybıyla üretmeye devam eder. Yerel hava "
                "kalitesine doğrudan etkisi yoktur; önlenen emisyon şebekedeki santrallerde gerçekleşir.",
    },
    "close_street_traffic": {
        "short": "Cadde üzerinde trafik kaynaklı NO2 ve gürültü hemen azalır; ancak trafik çevre sokaklara kayabilir.",
        "long": "Kalıcı yayalaştırma, araç kullanımını azaltırsa bölgesel emisyonları düşürebilir.",
    },
}


def _in_turkey(lat: float | None, lon: float | None) -> bool | None:
    if lat is None or lon is None:
        return None
    a, b, c, d = TURKEY_BBOX
    return a <= lat <= b and c <= lon <= d


def _pct(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return round((a - b) / abs(b) * 100.0, 1)


def _cmp(cid: str, label: str, unit: str, before: float | None, after: float | None, basis: str,
         lower_is_better: bool | None = True, decimals: int = 1) -> dict[str, Any]:
    delta = None if before is None or after is None else round(after - before, decimals)
    status = ("not_computed" if delta is None else "unchanged" if delta == 0 else
              "neutral" if lower_is_better is None else
              "improved" if (delta < 0) == lower_is_better else "worsened")
    return {"id": cid, "label": label, "unit": unit, "before": before, "after": after, "delta": delta,
            "delta_pct": _pct(after, before), "status": status, "basis": basis}


def _recommendations(m: dict[str, Any], tree: dict | None, solar: dict | None, green: dict | None,
                     var_changes: list[dict[str, Any]], traffic: bool) -> list[str]:
    out: list[str] = []
    wind, tmax = m.get("wind_speed_ms"), m.get("temperature_max_forecast_c")
    if tree:
        share = tree.get("planting_share_of_open_land_pct")
        if share is not None and share > 40:
            out.append(f"Gerekli dikim alanı, bina ve yeşil alan dışındaki alanın yaklaşık %{share:.0f}'i; dikimi tek "
                       "noktada değil sokak, okul bahçesi ve park kenarlarına yayın.")
        out.append("Kuraklığa dayanıklı, yerli ve açık taçlı türler seçin; ilk 3 yıl düzenli sulama ve bakım planlayın "
                   "(kentsel ağaçlarda yıllık kayıp ~%4).")
        if wind is not None and wind < 2:
            out.append("Rüzgâr zayıf; dar sokaklarda sık dikimden kaçının, ağaçları geniş caddeler ve açık alanlarda "
                       "aralıklı konumlandırın.")
        if tmax is not None and tmax >= 28:
            out.append("Gölgenin en çok işe yaradığı yerler: yaya yolları, otobüs durakları ve binaların güney/batı "
                       "cepheleri.")
    if solar:
        if m.get("shade_ratio") is not None and m["shade_ratio"] > 0.3:
            out.append("Bu noktada bina gölgesi yüksek; GES için önce çevresinden yüksek ve gölgesiz çatıları seçin.")
        out.append("Her bina için PVGIS ile çatıya özgü (eğim, yön) üretim hesabı ve çatı taşıma kapasitesi kontrolü yaptırın.")
    if green:
        np_ = m.get("nearest_park_m")
        if np_ is not None and np_ > 300:
            out.append(f"En yakın park ~{np_:.0f} m uzakta; yeni yeşil alanı cep parkı olarak konut yoğun bölgeye koyun.")
        out.append("Yeşil alan artışını otopark ve beton avlu gibi geçirimsiz yüzeylerin dönüştürülmesiyle sağlayın.")
    if any(c.get("variable") == "pm25" for c in var_changes):
        out.append("PM2.5'i gerçekten düşürmek için başlıca kaynaklara (trafik, kömür/odun ile ısınma, inşaat tozu) "
                   "yönelik önlemler gerekir; ağaçlandırma tek başına sınırlı etkilidir.")
    if traffic:
        out.append("Trafik kapatmanın etkisini ölçmek için öncesi/sonrası NO2 ölçümü (pasif tüp veya sensör) yapın.")
    return out[:5]


def build_chart_payload(
    location_id: str | None,
    location_name: str | None,
    report: dict[str, Any],
    visual_hints: dict[str, Any],
    cams_forecast: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Frontend grafikleri ve Digital-Twin için hazır JSON. Hesaplanamayan değerler null kalır.

    Farklı birimlerdeki büyüklükler (EcoRisk, AQI, PM2.5) aynı eksende çizilmez: her karşılaştırma ayrı bir
    öğedir. CAMS tahmini yalnızca "müdahalesiz" eğri olarak verilir.
    """
    computed = report["computed"]
    comparisons = [c for c in report["comparisons"] if c["after"] is not None or c.get("after_range")]
    rel = report["reliability"]
    actions_label = ", ".join(report["applied_actions"]) or "değişiklik yok"
    highlights = [f"{c['label']} {c['value_text']}" for c in computed[:3]]
    short_caption = (f"{location_name or 'Seçilen konum'} ({actions_label}): "
                     + ("; ".join(highlights) if highlights else "sayısal olarak hesaplanabilen bir etki yok")
                     + f". {len(report['not_computed'])} parametrenin etkisi hesaplanamadı. Senaryo, gerçek veri değildir.")
    forecast = None
    if cams_forecast:
        forecast = {"metric": "PM2.5", "unit": "µg/m³",
                    "source": "CAMS model tahmini (gelecek; ölçüm değildir)",
                    "series_label": "Müdahalesiz tahmin (CAMS)",
                    "timestamps": [p.get("timestamp") for p in cams_forecast],
                    "baseline": [p.get("value") for p in cams_forecast],
                    "with_intervention": None,
                    "note": "Müdahale sonrası eğri, doğrulanmış bir etki modeli olmadığı için çizilmez."}
    risk_b = next((c for c in report["current_state"] if c["id"] == "eco_risk_score"), {}).get("value")
    risk_cmp = next((c for c in comparisons if c["id"] == "eco_risk_score"), None)
    return {
        "version": 2,
        "short_caption": short_caption,
        "is_simulated": True,
        "current_cards": report["current_state"],
        "result_cards": computed,
        "comparisons": comparisons,
        "timeline": report.get("timeline"),
        "not_computed": report["not_computed"],
        "forecast_comparison": forecast,
        "reliability": rel,
        "assumptions": report["assumptions"],
        "sources": report["sources"],
        "highlighted_zone": {
            "location_id": location_id, "location_name": location_name,
            "before_color": _risk_to_color(risk_b),
            "color_code": _risk_to_color(risk_cmp["after"]) if risk_cmp else None,
        },
        "twin_visual_hints": visual_hints,
    }


def simulate_what_if(
    records: list[dict[str, Any]] | None = None,
    zone_index: int | None = None,
    add_trees: int = 0,
    solar_buildings: int = 0,
    close_street_traffic: bool = False,
    green_roof_pct_boost: float = 0.0,
    custom_actions: list[dict[str, Any]] | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    prioritize_highest_risk: bool = True,
    variable_changes: list[dict[str, Any]] | None = None,
    cams_forecast: list[dict[str, Any]] | None = None,
    green_area_increase: bool = False,
    tree_assumptions: dict[str, Any] | None = None,
    solar_assumptions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pairs = _prepare(records)
    if not pairs:
        return {"status": "insufficient_data", "is_simulated": True,
                "summary": "Seçilen konum için gerçek veri olmadığından senaryo hesaplanamadı (örnek veri kullanılmaz).",
                "applied_actions": [], "before": None, "after": None, "delta": None, "effects": [],
                "missing_fields": list(SCENARIO_FIELDS), "not_available_in_cityco": list(NOT_AVAILABLE_FIELDS),
                "data_completeness_pct": 0.0, "assumptions": SIMULATION_ASSUMPTIONS, "chart_payload": None,
                "report": None}

    idx = 0
    if target_zone_id or target_zone_name:
        for i, (raw, zone) in enumerate(pairs):
            if (target_zone_id and str(zone.get("location_id", "")).lower() == target_zone_id.lower()) or \
               (target_zone_name and target_zone_name.lower() in str(zone.get("location_name", "")).lower()):
                idx = i
                break
    elif zone_index is not None:
        idx = max(0, min(int(zone_index), len(pairs) - 1))
    elif prioritize_highest_risk and len(pairs) > 1:
        idx = max(range(len(pairs)), key=lambda i: _num(pairs[i][1].get("eco_risk_score")) or -1)

    raw, zone = copy.deepcopy(pairs[idx][0]), pairs[idx][1]
    m = _metrics(raw, zone)
    flat = _flat(raw)
    for key in ("built_up_ratio_pct", "green_area_m2", "nearest_park_m", "shade_ratio", "latitude", "longitude",
                "temperature_max_forecast_c", "analysis_radius_m"):
        m[key] = _num(flat.get(key))
    radius = m.get("analysis_radius_m") or sm.DEFAULT_ANALYSIS_RADIUS_M
    missing = inspect_missing_fields(m)
    inputs = ("aqi", "pm25", "no2", "temperature_c", "wind_speed_ms")
    before_vals = {k: m.get(k) for k in inputs}
    after_vals = dict(before_vals)
    applied, effects, notes = [], [], []
    computed: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    used_sources: set[str] = set()
    assumptions: list[str] = []
    qualitative: dict[str, dict[str, str]] = {}

    def result(cid: str, label: str, value: float | None, unit: str, text: str, basis: str, group: str,
               sources: list[str], detail: str | None = None) -> None:
        if value is None:
            return
        computed.append({"id": cid, "label": label, "value": value, "unit": unit, "value_text": text,
                         "basis": basis, "group": group, "detail": detail, "kind": "estimate", "sources": sources})
        used_sources.update(sources)

    # 1) Kullanıcının açıkça verdiği değişken değişiklikleri ("ya olursa").
    for ch in variable_changes or []:
        var = ch.get("variable")
        if var not in VARIABLE_UNITS:
            continue
        base_val = after_vals.get(var)
        if ch.get("value") is not None:
            new = _num(ch.get("value"))
        elif ch.get("delta") is not None and base_val is not None:
            new = base_val + (_num(ch.get("delta")) or 0.0)
        elif ch.get("delta_pct") is not None and base_val is not None:
            new = base_val * (1 + (_num(ch.get("delta_pct")) or 0.0) / 100.0)
        else:
            notes.append(f"{VARIABLE_LABELS[var]}: mevcut değer bilinmediği için göreli değişiklik uygulanamadı.")
            continue
        if new is None:
            continue
        low, high = VARIABLE_RANGES[var]
        new = round(min(high, max(low, new)), 2)
        after_vals[var] = new
        applied.append(f"{VARIABLE_LABELS[var]}: {base_val if base_val is not None else 'veri yok'} → {new} "
                       f"{VARIABLE_UNITS[var]}")
        effects.append({"action": "variable_change", "variable": var, "baseline": base_val, "simulated": new,
                        "basis": "Kullanıcı tanımlı varsayım (ölçüm veya tahmin değildir)."})
        comparisons.append(_cmp(var, VARIABLE_LABELS[var], VARIABLE_UNITS[var], base_val, new,
                                "Kullanıcı tanımlı değişiklik (varsayım)", lower_is_better=None
                                if var == "wind_speed_ms" else True))
    touched = {e["variable"] for e in effects if e["action"] == "variable_change"}

    # 2) Ağaçlandırma.
    tree = None
    if add_trees and add_trees > 0:
        tree = sm.tree_model(int(add_trees), radius_m=radius, built_up_pct=m.get("built_up_ratio_pct"),
                             green_m2=m.get("green_area_m2"), green_pct=m.get("green_area_ratio_pct"),
                             wind_ms=m.get("wind_speed_ms"), overrides=tree_assumptions)
        ta = tree["assumptions"]
        src = tree["sources"]
        applied.append(f"+{tree['count']} ağaç")
        result("tree_co2_year1", "Ek karbon tutumu (1. yıl)", tree["first_year_annual_co2_t"], "t CO2/yıl",
               f"~{tree['first_year_annual_co2_t']:.1f} t CO2/yıl", "Taç alanı × 0,28 kg C/m²/yıl (Nowak 2013)",
               "carbon", src, "Fidanlar küçük olduğu için ilk yıllarda düşüktür.")
        result("tree_co2_mature", f"Ek karbon tutumu ({ta['years_to_mature_crown']}. yıl)", tree["mature_annual_co2_t"],
               "t CO2/yıl", f"~{tree['mature_annual_co2_t']:.1f} t CO2/yıl",
               "Olgun taç alanı ve yıllık ~%4 ağaç kaybı ile", "carbon", src,
               "Brüt tutum tahmini; net emisyon azaltımı değildir.")
        result("tree_co2_cumulative", f"{ta['years_to_mature_crown']} yılda toplam ek karbon tutumu",
               tree["cumulative_co2_20y_t"], "t CO2", f"~{tree['cumulative_co2_20y_t']:.0f} t CO2",
               "Yıllık tahminlerin toplamı", "carbon", src)
        result("tree_planting_area", "Gereken dikim alanı", tree["planting_area_m2"], "m²",
               f"~{tree['planting_area_m2']:,.0f} m²".replace(",", "."),
               f"Ağaç başına {ta['planting_spacing_m']:g} m × {ta['planting_spacing_m']:g} m aralık (varsayım)", "area", src,
               f"Analiz alanının (300 m yarıçap) %{tree['planting_area_share_pct']:.1f}'i.")
        result("tree_canopy_mature", f"Tahmini ek taç alanı ({ta['years_to_mature_crown']}. yıl)", tree["canopy_mature_m2"],
               "m²", f"~{tree['canopy_mature_m2']:,.0f} m²".replace(",", "."),
               f"Taç çapı {ta['crown_diameter_at_planting_m']:g} m → {ta['crown_diameter_mature_m']:g} m (varsayım)",
               "area", src, f"1. yılda ~{tree['canopy_year1_m2']:,.0f} m²; öğle saatinde gölge alanı yaklaşık taç alanı kadardır."
               .replace(",", "."))
        notes.extend(tree["notes"])
        assumptions.append(
            f"Ağaç: dikimde {ta['crown_diameter_at_planting_m']:g} m, {ta['years_to_mature_crown']} yılda "
            f"{ta['crown_diameter_mature_m']:g} m taç çapına doğrusal büyüme; {ta['planting_spacing_m']:g} m dikim aralığı; "
            f"yıllık %{ta['annual_mortality'] * 100:g} kayıp (Roman & Scatena 2011); taç alanı başına "
            f"{ta['sequestration_kg_c_per_m2_canopy_year']} kg C/m²/yıl brüt tutum (Nowak ve ark. 2013, ABD kentsel "
            "ortalaması). Tür, yaş ve dikim yeri bilinmediği için bunlar senaryo varsayımıdır.")
        assumptions.append("CO2 değerleri 'ek karbon tutumu tahmini'dir; bakım, sulama ve budama emisyonları dahil "
                           "değildir, net emisyon azaltımı olarak yorumlanmamalıdır.")
        effects.append({"action": "add_trees", "count": tree["count"],
                        "annual_co2_uptake_tons": tree["mature_annual_co2_t"],
                        "first_year_co2_uptake_tons": tree["first_year_annual_co2_t"],
                        "planting_area_m2": tree["planting_area_m2"], "canopy_mature_m2": tree["canopy_mature_m2"],
                        "air_quality_effect": None, "green_area_effect": None, "basis": "scenario_models.tree_model"})
        qualitative["add_trees"] = QUALITATIVE["add_trees"]
        if tree["green_ratio_range_pct"] and not (green_roof_pct_boost or green_area_increase):
            lo, hi = tree["green_ratio_range_pct"]
            comparisons.append({**_cmp("green_area_ratio_pct", "Yeşil alan oranı (aralık)", "%", lo, None,
                                       "Taç alanı mevcut yeşil alanla çakışabilir"),
                                "after_range": [lo, hi],
                                "note": f"Ağaçlar mevcut yeşil alanlara dikilirse oran değişmez (%{lo:.1f}); "
                                        f"tamamı yeşil olmayan alana dikilirse en fazla ~%{hi:.1f} olur. "
                                        "Dikim yerleri bilinmeden kesin değer verilemez."})

    # 3) Yeşil alan artırma.
    green = None
    green_before = m.get("green_area_ratio_pct")
    if (green_roof_pct_boost and green_roof_pct_boost > 0) or green_area_increase:
        green = sm.green_area_model(green_roof_pct_boost or None, radius_m=radius, green_pct=green_before,
                                    built_up_pct=m.get("built_up_ratio_pct"), green_m2=m.get("green_area_m2"))
        applied.append(f"+{green['boost_pct_points']:g} puan yeşil alan")
        result("green_added_area", "Eklenen yeşil alan", green["added_area_m2"], "m²",
               f"~{green['added_area_m2']:,.0f} m²".replace(",", "."),
               f"+{green['boost_pct_points']:g} yüzde puanı × analiz alanı (π·{radius:.0f}²)", "area", green["sources"],
               None if green["share_of_open_land_pct"] is None else
               f"Bina ve kayıtlı yeşil alan dışındaki alanın ~%{green['share_of_open_land_pct']:.0f}'i.")
        result("green_tree_cover_co2", "Alan tamamen ağaçla örtülürse karbon tutumu (üst sınır)",
               green["tree_cover_upper_co2_t"], "t CO2/yıl", f"en fazla ~{green['tree_cover_upper_co2_t']:.1f} t CO2/yıl",
               "Olgun taç örtüsü varsayımıyla üst sınır; çim/çalı alanında çok daha düşüktür", "carbon", green["sources"])
        comparisons.append(_cmp("green_area_ratio_pct", "Kayıtlı yeşil alan oranı", "%", green_before,
                                green["green_ratio_after_pct"], "OSM oranı + senaryo artışı", lower_is_better=False))
        notes.extend(green["notes"])
        if green["boost_is_assumed"]:
            assumptions.append(f"Yeşil alan: artış miktarı belirtilmediği için +{green['boost_pct_points']:g} yüzde puanı "
                               "örnek senaryo olarak varsayıldı; farklı bir oran yazabilirsiniz.")
        effects.append({"action": "green_area_boost", "green_area_ratio_pct_before": green_before,
                        "green_area_ratio_pct_after": green["green_ratio_after_pct"],
                        "added_area_m2": green["added_area_m2"], "air_quality_effect": None,
                        "basis": "scenario_models.green_area_model"})
        qualitative["green_area_boost"] = QUALITATIVE["green_area_boost"]

    # 4) Çatı GES.
    solar = None
    if solar_buildings and solar_buildings > 0:
        solar = sm.solar_model(int(solar_buildings), annual_ghi_kwh_m2=m.get("annual_solar_irradiance"),
                               building_count=m.get("building_count"), overrides=solar_assumptions)
        sa = solar["assumptions"]
        applied.append(f"{solar['buildings']} binaya GES")
        result("solar_capacity", "Kurulu güç", solar["installed_kwp"], "kWp", f"{solar['installed_kwp']:g} kWp",
               f"Bina başına {sa['kwp_per_building']:g} kWp (varsayım)", "energy", ["IEC61724"],
               f"~{solar['panel_area_m2']:,} m² panel alanı.".replace(",", "."))
        if solar["annual_energy_kwh"] is not None:
            mwh = round(solar["annual_energy_kwh"] / 1000.0, 1)
            result("solar_energy", "Yıllık elektrik üretimi", mwh, "MWh/yıl", f"~{mwh:g} MWh/yıl",
                   f"PVGIS yatay ışınım × PR {sa['performance_ratio']}", "energy", ["IEC61724"],
                   f"Özgül verim ~{solar['specific_yield_kwh_per_kwp']} kWh/kWp; 25 yılda ~{solar['energy_25y_mwh']:g} MWh.")
            in_tr = _in_turkey(m.get("latitude"), m.get("longitude"))
            if in_tr is False:
                notes.append("Önlenen emisyon Türkiye şebeke faktörüyle hesaplanır; bu konum Türkiye dışında olduğu "
                             "için CO2 değeri verilmedi.")
            else:
                result("solar_co2_avoided", "Önlenen şebeke emisyonu", solar["annual_co2_avoided_t"], "t CO2/yıl",
                       f"~{solar['annual_co2_avoided_t']:.1f} t CO2/yıl",
                       f"Türkiye şebeke faktörü {sa['grid_emission_factor_kg_per_kwh']} t/MWh (ETKB)", "carbon",
                       ["ETKB2024"], "Yerinde değil, şebekedeki santrallerde önlenen emisyon.")
        notes.extend(solar["notes"])
        assumptions.append(
            f"GES: bina başına {sa['kwp_per_building']:g} kWp (~{sa['kwp_per_building'] * sa['module_area_m2_per_kwp']:g} "
            f"m² panel), performans oranı {sa['performance_ratio']} (IEC 61724, ~%14 sistem kaybı), PVGIS 2005-2023 "
            "yatay ışınımı (eğimli panelde üretim genellikle daha yüksektir: sonuç muhafazakârdır), yıllık %0,5 "
            "verim kaybı. Çatıların gerçek alanı, yönü ve gölgelenmesi bilinmiyor.")
        effects.append({"action": "solar_buildings", "count": solar["buildings"],
                        "annual_energy_kwh": solar["annual_energy_kwh"],
                        "annual_co2_avoided_tons": solar["annual_co2_avoided_t"] if _in_turkey(
                            m.get("latitude"), m.get("longitude")) is not False else None,
                        "installed_kwp": solar["installed_kwp"], "air_quality_effect": None,
                        "basis": "scenario_models.solar_model"})
        qualitative["solar_buildings"] = QUALITATIVE["solar_buildings"]

    if close_street_traffic:
        applied.append("cadde trafiğe kapatma")
        effects.append({"action": "close_street_traffic", "air_quality_effect": None, "annual_co2_avoided_tons": None,
                        "basis": "Trafik yoğunluğu verisi yok; etkisi hesaplanamaz."})
        qualitative["close_street_traffic"] = QUALITATIVE["close_street_traffic"]
    for act in custom_actions or []:
        label = str((act or {}).get("label") or "").strip() if isinstance(act, dict) else ""
        if label:
            applied.append(label)
            effects.append({"action": "custom", "label": label, "air_quality_effect": None,
                            "annual_co2_avoided_tons": None,
                            "basis": "Bu müdahalenin etkisi için CityCo'da veri veya doğrulanmış katsayı yok."})

    # 5) Hava kalitesi / sıcaklık / EcoRisk: yalnızca kullanıcı değişkenleriyle hesaplanır.
    physical = [e for e in effects if e["action"] not in ("variable_change",)]
    unknown_effect = bool(physical)
    computed_inputs = dict(after_vals)
    if unknown_effect:
        for var in inputs:
            if var not in touched:
                after_vals[var] = None
    before_risk = compute_eco_risk(*(before_vals[k] for k in inputs))
    after_risk = compute_eco_risk(*(computed_inputs[k] for k in inputs))
    b_score = before_risk.get("eco_risk_score")
    a_score = None if unknown_effect else after_risk.get("eco_risk_score")
    if touched and not unknown_effect and b_score is not None and a_score is not None:
        held = [VARIABLE_LABELS[v] for v in inputs if v not in touched and before_vals[v] is not None]
        comparisons.append(_cmp("eco_risk_score", "EcoRisk (sezgisel)", "/100", b_score, a_score,
                                "EcoRisk formülüyle yeniden hesaplandı" + (
                                    f"; {', '.join(held)} sabit tutuldu" if held else "")))
    effect_status = {var: ("computed" if var in touched else "not_computed" if unknown_effect else
                           "held_constant") for var in inputs}
    effect_status["eco_risk_score"] = "not_computed" if unknown_effect else ("computed" if touched else "held_constant")

    not_computed = []
    if unknown_effect:
        for var in ("aqi", "pm25", "no2", "temperature_c"):
            if var in touched:
                continue
            not_computed.append({"id": var, "label": VARIABLE_LABELS[var], "before": before_vals[var],
                                 "unit": VARIABLE_UNITS[var], "reason": NOT_COMPUTED_REASONS[var]})
        not_computed.append({"id": "eco_risk_score", "label": "EcoRisk", "before": b_score, "unit": "/100",
                             "reason": NOT_COMPUTED_REASONS["eco_risk_score"]})
    elif touched and "aqi" not in touched and before_vals["aqi"] is not None:
        not_computed.append({"id": "aqi", "label": "Avrupa AQI", "before": before_vals["aqi"], "unit": "",
                             "reason": "Avrupa AQI birden çok kirleticinin saatlik ortalamalarından hesaplanır; "
                                       "yalnızca seçilen değişken değiştirilerek yeniden hesaplanmadı (sabit tutuldu)."})
    for e in effects:
        if e["action"] == "close_street_traffic":
            not_computed.append({"id": "traffic", "label": "Trafik kapatmanın NO2/CO2 etkisi", "before": None,
                                 "unit": "", "reason": "Trafik sayımı ve dağılım modeli verisi yok."})
        if e["action"] == "custom":
            not_computed.append({"id": f"custom:{e['label']}", "label": e["label"], "before": None, "unit": "",
                                 "reason": e["basis"]})
    if "pm25" in touched:
        g = sm.pm25_guideline(before_vals["pm25"], after_vals["pm25"])
        if g:
            used_sources.update(g["sources"])
            result("pm25_who_ratio", "PM2.5 / WHO 24 saatlik kılavuz", g["after_ratio"], "×",
                   f"{g['before_ratio']:.1f}× → {g['after_ratio']:.1f}×",
                   f"WHO 2021 24 saatlik kılavuz değeri {g['who_24h']:g} µg/m³", "air", g["sources"],
                   "1,0× altı kılavuz değerin altında demektir.")
            assumptions.append("PM2.5 değişikliği kullanıcının varsaydığı bir değerdir; hangi önlemle sağlanacağı "
                               "ve ne kadar süreceği hesaplanmadı.")

    current_state = []
    cur_values = {**m, "eco_risk_score": b_score}
    for cid, label, unit, source, dec in CURRENT_FIELDS:
        v = cur_values.get(cid)
        current_state.append({"id": cid, "label": label, "value": None if v is None else round(v, dec),
                              "unit": unit, "source": source})

    computable = len(computed) + len([c for c in comparisons if c["after"] is not None])
    total_effects = computable + len(not_computed)
    reliability = {
        "baseline_completeness_pct": missing["data_completeness_pct"],
        "baseline_missing_fields": missing["missing_fields"],
        "effect_computability_pct": None if not total_effects else round(computable / total_effects * 100.0),
        "computed_count": computable, "not_computed_count": len(not_computed),
        "note": "Mevcut durum verisinin tamlığı ile senaryo etkisinin hesaplanabilirliği ayrı göstergelerdir.",
    }
    tree_timeline = None
    if tree:
        tree_timeline = {"title": "Ağaçların zamanla gelişimi (tahmin)", "x_label": "Yıl",
                         "years": [r["year"] for r in tree["timeline"]],
                         "series": [{"key": "annual_co2_t", "label": "Ek karbon tutumu", "unit": "t CO2/yıl",
                                     "values": [r["annual_co2_t"] for r in tree["timeline"]]},
                                    {"key": "canopy_m2", "label": "Taç alanı", "unit": "m²",
                                     "values": [r["canopy_m2"] for r in tree["timeline"]]},
                                    {"key": "surviving_trees", "label": "Yaşayan ağaç", "unit": "adet",
                                     "values": [r["surviving_trees"] for r in tree["timeline"]]}],
                         "model": "Doğrusal taç büyümesi + sabit yıllık kayıp (senaryo varsayımı; türe özgü "
                                  "büyüme modeli değildir)."}
    report = {
        "applied_actions": applied,
        "current_state": current_state,
        "computed": computed,
        "comparisons": comparisons,
        "not_computed": not_computed,
        "qualitative": qualitative,
        "timeline": tree_timeline,
        "assumptions": assumptions,
        "notes": notes,
        "recommendations": _recommendations(m, tree, solar, green, variable_changes or [], close_street_traffic),
        "reliability": reliability,
        "sources": [{"id": s, "text": sm.SOURCES[s]} for s in sorted(used_sources) if s in sm.SOURCES],
    }

    def d(a: float | None, b: float | None) -> float | None:
        return None if a is None or b is None else round(a - b, 2)

    green_after = green["green_ratio_after_pct"] if green else (None if tree else green_before)
    before_m = {"eco_risk_score": b_score, **before_vals, "green_area_ratio_pct": green_before}
    after_m = {"eco_risk_score": a_score, **after_vals, "green_area_ratio_pct": green_after}
    delta_m = {"eco_risk_score": d(a_score, b_score), "aqi": d(after_vals["aqi"], before_vals["aqi"]),
               "pm25": d(after_vals["pm25"], before_vals["pm25"]),
               "green_area_ratio_pct": d(green_after, green_before)}
    loc_id, loc_name = m.get("location_id"), m.get("location_name")

    parts = [f"Senaryo ({', '.join(applied) or 'değişiklik yok'}):"]
    parts += [f"{c['label']} {c['value_text']}." for c in computed]
    for c in comparisons:
        if c["after"] is not None and c["id"] not in {e["variable"] for e in effects if e["action"] == "variable_change"}:
            parts.append(f"{c['label']} {c['before']} → {c['after']} {c['unit']}.")
        elif c["after"] is not None and c["id"] == "eco_risk_score":
            parts.append(f"EcoRisk {c['before']:.1f} → {c['after']:.1f} ({c['delta']:+.1f}).")
    if unknown_effect:
        parts.append("AQI, PM2.5, NO2, sıcaklık ve EcoRisk üzerindeki etki doğrulanmış bir model olmadığı için "
                     "sayısal olarak hesaplanmadı (sıfır etki anlamına gelmez).")
    parts.append("Gerçek veriler değişmedi.")
    summary = " ".join(parts)

    in_tr = _in_turkey(m.get("latitude"), m.get("longitude"))
    hints = {
        "location_id": loc_id, "latitude": m.get("latitude"), "longitude": m.get("longitude"),
        "is_scenario": True, "placement": "representative",
        "representative_radius_m": radius,
        "added_trees": tree["count"] if tree else 0,
        "tree_canopy_mature_m2": tree["canopy_mature_m2"] if tree else None,
        "tree_planting_area_m2": tree["planting_area_m2"] if tree else None,
        "solar_buildings": solar["buildings"] if solar else 0,
        "solar_panel_area_m2": solar["panel_area_m2"] if solar else None,
        "green_area_added_m2": green["added_area_m2"] if green else None,
        "traffic_closed": bool(close_street_traffic),
        "custom_actions": [e["label"] for e in effects if e["action"] == "custom"],
        "label": "Simülasyon görselleştirmesi — temsili yerleşim; gerçek dikim/kurulum yeri değildir.",
        "grid_factor_applies": in_tr is not False,
    }
    chart = build_chart_payload(loc_id, loc_name, report, hints, cams_forecast)
    return {
        "status": "ok", "is_simulated": True, "location_id": loc_id, "location_name": loc_name,
        "applied_actions": applied, "summary": summary, "before": before_m, "after": after_m, "delta": delta_m,
        "effects": effects, "effect_status": effect_status, "assumptions_text": assumptions, "notes": notes,
        "eco_risk_missing_components": after_risk.get("missing_components"),
        "missing_fields": missing["missing_fields"], "not_available_in_cityco": missing["not_available_in_cityco"],
        "data_completeness_pct": missing["data_completeness_pct"], "assumptions": SIMULATION_ASSUMPTIONS,
        "report": report, "chart_payload": chart,
    }


def assumption_text(effects: list[dict[str, Any]]) -> list[str]:
    """Geriye dönük uyumluluk: varsayım cümleleri artık simulate_what_if()['assumptions_text'] içinde."""
    return []


def build_jury_brief(records: list[dict[str, Any]] | None = None, budget_units: float = 100.0) -> dict[str, Any]:
    """Optimizasyon + örnek paket senaryosu (500 ağaç, 20 bina GES, trafik kapatma) tek çağrıda."""
    opt = optimize_interventions(records=records, budget_units=budget_units)
    sim = simulate_what_if(records=records, add_trees=500, solar_buildings=20, close_street_traffic=True)
    return {"status": sim["status"], "optimization": opt, "default_what_if": sim,
            "chart_payload": sim.get("chart_payload"), "missing_fields": sim.get("missing_fields", []),
            "data_completeness_pct": sim.get("data_completeness_pct")}


def load_sample_records() -> list[dict[str, Any]]:
    """YALNIZCA açık test/demo modu için örnek kayıtlar (is_mock=True olarak etiketlenmelidir)."""
    from pathlib import Path

    path = Path(__file__).resolve().parent / "data" / "sample_data.json"
    return json.loads(path.read_text(encoding="utf-8")).get("records") or []


if __name__ == "__main__":
    print("TEST MODU: örnek veri (is_mock=True), gerçek konum verisi değildir.\n")
    brief = build_jury_brief(records=load_sample_records(), budget_units=100.0)
    print(brief["optimization"]["headline"])
    print(brief["default_what_if"]["summary"])
    print(json.dumps(brief["chart_payload"], ensure_ascii=False, indent=2))
