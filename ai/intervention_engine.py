"""CityCo müdahale senaryoları, bütçe önceliklendirmesi ve grafik verisi (chart_payload).

Gerçek veri ilkeleri (CityCo entegrasyonu):
- Girdi, seçilen koordinatın gerçek backend kaydıdır (services/ai_adapter.to_ai_record). Kayıt yoksa
  örnek veriye geçilmez: status = "insufficient_data".
- Eksik alanlar referans/varsayılan değerlerle DOLDURULMAZ; missing_fields içinde açıkça raporlanır.
- Ağaç, GES, trafik ve yeşil çatı müdahalelerinin yerel AQI/PM2.5/NO2 etkisi için doğrulanmış katsayı
  yoktur; bu etkiler hesaplanmaz (null + not). Yalnızca açık varsayımlarla hesaplanabilen büyüklükler
  (ağaç CO2 tutumu, PVGIS uzun dönem ışınımıyla GES üretimi) "varsayıma dayalı tahmin" olarak verilir.
- Kullanıcının açıkça verdiği değişken değişiklikleri (ör. "PM2.5 10 azalırsa") EcoRisk formülüyle
  yeniden hesaplanır; bu bir "ya olursa" senaryosudur, müdahale sonucu tahmini değildir.
- Gerçek kayıtlar hiçbir zaman değiştirilmez (kopya üzerinde çalışılır).
"""

from __future__ import annotations

import copy
import json
from typing import Any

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
    "co2_per_tree_kg_year": 22.0,
    "co2_per_tree_note": "Olgun ağaç için yaklaşık literatür değeri; tür, yaş ve iklime göre büyük ölçüde değişir. "
                         "Fidanlar ilk yıllarda çok daha az CO2 tutar.",
    "pv_panel_area_m2_per_building": 120.0,
    "pv_module_efficiency": 0.20,
    "pv_performance_ratio": 0.75,
    "grid_emission_factor_kg_per_kwh": 0.44,
    "pv_note": "GES üretimi = PVGIS yıllık yatay ışınım × panel alanı × verim × performans oranı. Bina başına "
               "panel alanı ve şebeke emisyon faktörü varsayımdır; gerçek çatı alanı/yönü bilinmez.",
    "air_quality_effects": "Ağaçlandırma, GES, trafik kapatma ve yeşil çatının yerel AQI/PM2.5/NO2 etkisi "
                           "doğrulanmış katsayı olmadan hesaplanamaz; bu nedenle null bırakılır.",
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


def build_chart_payload(
    location_id: str | None,
    location_name: str | None,
    before: dict[str, Any],
    after: dict[str, Any],
    delta: dict[str, Any],
    applied_actions: list[str],
    visual_params: dict[str, Any] | None = None,
    cams_forecast: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Frontend grafikleri ve Digital-Twin için hazır JSON. Hesaplanamayan değerler null kalır."""

    def kpi(cid: str, label: str, key: str, unit: str, lower_is_better: bool, basis: str) -> dict[str, Any]:
        b, a = before.get(key), after.get(key)
        d = delta.get(key)
        if b is None or a is None or d is None:
            status = "not_computed"
        elif d == 0:
            status = "unchanged"
        else:
            status = "improved" if (d < 0) == lower_is_better else "worsened"
        return {"id": cid, "label": label, "before": b, "after": a, "delta": d, "unit": unit,
                "status": status, "basis": basis}

    v = visual_params or {}
    actions_label = ", ".join(applied_actions) if applied_actions else "değişiklik yok"

    def pair(key: str, unit: str = "", d: int = 1) -> str:
        b, a = before.get(key), after.get(key)
        if b is None:
            return "veri yok"
        if a is None:
            return f"mevcut {b:.{d}f}{unit}, sonrası hesaplanamadı"
        return f"{b:.{d}f} → {a:.{d}f}{unit}"

    co2 = after.get("annual_co2_reduction_tons")
    short_caption = (
        f"{location_name or 'Seçilen konum'} ({actions_label}): EcoRisk {pair('eco_risk_score')}, "
        f"AQI {pair('aqi', '', 0)}; " + (f"varsayımlara dayalı kaba yıllık CO2 azaltımı ~{co2:.1f} ton "
                                         "(varsayımlar ayrıca belirtilir)."
                                         if isinstance(co2, (int, float)) and co2 > 0 else
                                         "CO2 etkisi hesaplanmadı.")
        + " Senaryo, gerçek veri değildir."
    )
    forecast = None
    if cams_forecast:
        forecast = {"metric": "PM2.5 (µg/m³)", "source": "CAMS model tahmini (gelecek; ölçüm değildir)",
                    "timestamps": [p.get("timestamp") for p in cams_forecast],
                    "baseline": [p.get("value") for p in cams_forecast],
                    "with_intervention": None,
                    "note": "Müdahale sonrası eğri doğrulanmış etki katsayısı olmadığı için hesaplanmaz."}
    return {
        "short_caption": short_caption,
        "is_simulated": True,
        "kpi_cards": [
            kpi("risk", "EcoRisk Skoru", "eco_risk_score", "puan", True, "Sezgisel EcoRisk formülü"),
            kpi("aqi", "Hava Kalitesi (AQI)", "aqi", "AQI", True, "CAMS model; yalnızca kullanıcı değişikliğiyle değişir"),
            kpi("co2", "Yıllık CO2 Azaltımı", "annual_co2_reduction_tons", "ton", False, "Varsayıma dayalı tahmin"),
        ],
        "bar_chart": {
            "labels": ["EcoRisk", "AQI", "PM2.5"],
            "before": [before.get("eco_risk_score"), before.get("aqi"), before.get("pm25")],
            "after": [after.get("eco_risk_score"), after.get("aqi"), after.get("pm25")],
        },
        "forecast_comparison": forecast,
        "highlighted_zone": {
            "location_id": location_id, "location_name": location_name,
            "before_color": _risk_to_color(before.get("eco_risk_score")),
            "color_code": _risk_to_color(after.get("eco_risk_score")),
        },
        "twin_visual_hints": {
            "location_id": location_id,
            "added_trees": int(v.get("add_trees", 0) or 0),
            "solar_buildings": int(v.get("solar_buildings", 0) or 0),
            "traffic_closed": bool(v.get("close_street_traffic", False)),
            "custom_actions": list(v.get("custom_actions") or []),
            "is_scenario": True,
        },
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
) -> dict[str, Any]:
    pairs = _prepare(records)
    if not pairs:
        return {"status": "insufficient_data", "is_simulated": True,
                "summary": "Seçilen konum için gerçek veri olmadığından senaryo hesaplanamadı (örnek veri kullanılmaz).",
                "applied_actions": [], "before": None, "after": None, "delta": None, "effects": [],
                "missing_fields": list(SCENARIO_FIELDS), "not_available_in_cityco": list(NOT_AVAILABLE_FIELDS),
                "data_completeness_pct": 0.0, "assumptions": SIMULATION_ASSUMPTIONS, "chart_payload": None}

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
    missing = inspect_missing_fields(m)
    inputs = ("aqi", "pm25", "no2", "temperature_c", "wind_speed_ms")
    before_vals = {k: m.get(k) for k in inputs}
    after_vals = dict(before_vals)
    applied, effects, notes = [], [], []
    co2_total, co2_known = 0.0, False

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
            notes.append(f"{var}: mevcut değer bilinmediği için göreli değişiklik uygulanamadı.")
            continue
        if new is None:
            continue
        low, high = VARIABLE_RANGES[var]
        new = round(min(high, max(low, new)), 2)
        after_vals[var] = new
        applied.append(f"{var}: {base_val if base_val is not None else 'veri yok'} → {new} {VARIABLE_UNITS[var]}")
        effects.append({"action": "variable_change", "variable": var, "baseline": base_val, "simulated": new,
                        "basis": "Kullanıcı tanımlı varsayım (ölçüm veya tahmin değildir)."})

    # 2) Müdahaleler: hava kalitesi etkisi hesaplanmaz; yalnızca açık varsayımlı büyüklükler.
    if add_trees > 0:
        trees = int(add_trees)
        co2 = round(trees * SIMULATION_ASSUMPTIONS["co2_per_tree_kg_year"] / 1000.0, 2)
        co2_total += co2
        co2_known = True
        applied.append(f"+{trees} ağaç")
        effects.append({"action": "add_trees", "count": trees, "annual_co2_uptake_tons": co2,
                        "air_quality_effect": None, "green_area_effect": None,
                        "basis": SIMULATION_ASSUMPTIONS["co2_per_tree_note"]})
    if solar_buildings > 0:
        n = int(solar_buildings)
        annual = m.get("annual_solar_irradiance")
        if annual is not None:
            kwh = annual * n * SIMULATION_ASSUMPTIONS["pv_panel_area_m2_per_building"] * \
                SIMULATION_ASSUMPTIONS["pv_module_efficiency"] * SIMULATION_ASSUMPTIONS["pv_performance_ratio"]
            co2 = round(kwh * SIMULATION_ASSUMPTIONS["grid_emission_factor_kg_per_kwh"] / 1000.0, 2)
            co2_total += co2
            co2_known = True
            effects.append({"action": "solar_buildings", "count": n, "annual_energy_kwh": round(kwh),
                            "annual_co2_avoided_tons": co2, "air_quality_effect": None,
                            "basis": SIMULATION_ASSUMPTIONS["pv_note"]})
        else:
            effects.append({"action": "solar_buildings", "count": n, "annual_energy_kwh": None,
                            "annual_co2_avoided_tons": None, "air_quality_effect": None,
                            "basis": "PVGIS yıllık ışınım verisi yok; üretim hesaplanamadı."})
        applied.append(f"{n} binaya GES")
    if close_street_traffic:
        applied.append("cadde trafiğe kapatma")
        effects.append({"action": "close_street_traffic", "air_quality_effect": None, "annual_co2_avoided_tons": None,
                        "basis": "Trafik yoğunluğu verisi yok; etkisi hesaplanamaz."})
    green_before = m.get("green_area_ratio_pct")
    green_after = green_before
    if green_roof_pct_boost and green_roof_pct_boost > 0:
        boost = float(green_roof_pct_boost)
        green_after = None if green_before is None else min(100.0, round(green_before + boost, 2))
        applied.append(f"+{boost:.1f} puan yeşil alan")
        effects.append({"action": "green_area_boost", "green_area_ratio_pct_before": green_before,
                        "green_area_ratio_pct_after": green_after, "air_quality_effect": None,
                        "basis": "Yeşil alan oranı kullanıcı senaryosuna göre artırıldı; AQI etkisi hesaplanmaz."})
    for act in custom_actions or []:
        label = str((act or {}).get("label") or "").strip() if isinstance(act, dict) else ""
        if label:
            applied.append(label)
            effects.append({"action": "custom", "label": label, "air_quality_effect": None,
                            "annual_co2_avoided_tons": None,
                            "basis": "Bu müdahalenin etkisi için CityCo'da veri veya doğrulanmış katsayı yok."})

    # Müdahalelerin (ağaç, GES, trafik, yeşil alan, özel eylem) AQI/PM2.5/NO2/sıcaklık/rüzgâr ve dolayısıyla
    # EcoRisk etkisi bilinmez: bu değerler "değişmedi" (sıfır etki) DEĞİL, "hesaplanamadı" (None) olarak döner.
    # Başlangıç (before) değerleri gerçek veridir ve korunur. Yalnızca kullanıcının açıkça değiştirdiği
    # değişkenler hesaplanmış sayılır.
    touched = {e["variable"] for e in effects if e["action"] == "variable_change"}
    unknown_effect = any(e["action"] != "variable_change" for e in effects)
    computed_inputs = dict(after_vals)
    if unknown_effect:
        for var in inputs:
            if var not in touched:
                after_vals[var] = None
    before_risk = compute_eco_risk(*(before_vals[k] for k in inputs))
    after_risk = compute_eco_risk(*(computed_inputs[k] for k in inputs))
    b_score = before_risk.get("eco_risk_score")
    a_score = None if unknown_effect else after_risk.get("eco_risk_score")
    if add_trees > 0 and not green_roof_pct_boost:
        green_after = None  # ağaçların yeşil alan oranına etkisi (taç alanı) bilinmiyor
    effect_status = {
        var: ("computed" if var in touched else "not_computed" if unknown_effect else "unchanged") for var in inputs}
    effect_status["eco_risk_score"] = "not_computed" if unknown_effect else ("computed" if touched else "unchanged")

    def d(a: float | None, b: float | None) -> float | None:
        return None if a is None or b is None else round(a - b, 2)

    co2_val = round(co2_total, 2) if co2_known else None
    before_m = {"eco_risk_score": b_score, **before_vals, "green_area_ratio_pct": green_before,
                "annual_co2_reduction_tons": 0.0 if co2_known else None}
    after_m = {"eco_risk_score": a_score, **after_vals, "green_area_ratio_pct": green_after,
               "annual_co2_reduction_tons": co2_val}
    delta_m = {"eco_risk_score": d(a_score, b_score), "aqi": d(after_vals["aqi"], before_vals["aqi"]),
               "pm25": d(after_vals["pm25"], before_vals["pm25"]),
               "green_area_ratio_pct": d(green_after, green_before), "annual_co2_reduction_tons": co2_val}
    loc_id, loc_name = m.get("location_id"), m.get("location_name")

    if b_score is None:
        risk_txt = "hesaplanamadı (başlangıç verisi eksik)"
    elif a_score is None:
        risk_txt = f"mevcut {b_score:.1f}; müdahale sonrası hesaplanamadı"
    else:
        risk_txt = f"{b_score:.1f} → {a_score:.1f} ({a_score - b_score:+.1f})"
    assumption_lines = assumption_text(effects)
    summary = (f"Senaryo ({', '.join(applied) or 'değişiklik yok'}): EcoRisk {risk_txt}. "
               + (f"Varsayıma dayalı yıllık CO2 azaltımı ~{co2_val:.1f} ton. " if co2_val else "")
               + ("Müdahalelerin AQI, PM2.5, NO2 ve EcoRisk üzerindeki etkisi doğrulanmış katsayı olmadığı için "
                  "hesaplanmadı (sıfır etki anlamına gelmez). " if unknown_effect else "")
               + "Gerçek veriler değişmedi."
               + (" Varsayımlar: " + " ".join(assumption_lines) if assumption_lines else ""))

    chart = build_chart_payload(loc_id, loc_name, before_m, after_m, delta_m, applied,
                                {"add_trees": add_trees, "solar_buildings": solar_buildings,
                                 "close_street_traffic": close_street_traffic,
                                 "custom_actions": [e["label"] for e in effects if e["action"] == "custom"]},
                                cams_forecast)
    return {
        "status": "ok", "is_simulated": True, "location_id": loc_id, "location_name": loc_name,
        "applied_actions": applied, "summary": summary, "before": before_m, "after": after_m, "delta": delta_m,
        "effects": effects, "effect_status": effect_status, "assumptions_text": assumption_lines, "notes": notes,
        "eco_risk_missing_components": after_risk.get("missing_components"),
        "missing_fields": missing["missing_fields"], "not_available_in_cityco": missing["not_available_in_cityco"],
        "data_completeness_pct": missing["data_completeness_pct"], "assumptions": SIMULATION_ASSUMPTIONS,
        "chart_payload": chart,
    }


def assumption_text(effects: list[dict[str, Any]]) -> list[str]:
    """Kullanıcıya gösterilecek açık varsayım cümleleri (yalnızca hesaplanan tahminler için)."""
    a = SIMULATION_ASSUMPTIONS
    lines = []
    if any(e["action"] == "add_trees" for e in effects):
        lines.append(f"Ağaç başına yılda yaklaşık {a['co2_per_tree_kg_year']:.0f} kg CO2 tutumu varsayıldı (olgun "
                     "ağaç; tür, yaş ve iklime göre çok değişir, fidanlarda ilk yıllarda çok daha azdır).")
    if any(e["action"] == "solar_buildings" and e.get("annual_energy_kwh") is not None for e in effects):
        lines.append(f"GES üretimi = PVGIS yıllık yatay ışınım × bina başına {a['pv_panel_area_m2_per_building']:.0f} "
                     f"m² panel (varsayım) × %{a['pv_module_efficiency'] * 100:.0f} modül verimi × "
                     f"{a['pv_performance_ratio']} performans oranı; CO2 için şebeke faktörü "
                     f"{a['grid_emission_factor_kg_per_kwh']} kg/kWh varsayıldı. Gerçek çatı alanı, yönü ve "
                     "gölgelenme bilinmez.")
    return lines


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
