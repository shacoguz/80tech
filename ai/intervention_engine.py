from __future__ import annotations

import copy
from typing import Any

from analyzer import analyze_environment
from normalizer import normalize_records


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _extract_zone_metrics(zone: dict[str, Any]) -> dict[str, float]:
    return {
        "eco_risk_score": _safe_float(zone.get("eco_risk_score"), 50.0),
        "aqi": _safe_float(zone.get("aqi"), 60.0),
        "pm25": _safe_float(zone.get("pm25"), 18.0),
        "no2": _safe_float(zone.get("no2"), 25.0),
        "wind_speed_ms": _safe_float(zone.get("wind_speed_ms"), 2.5),
        "solar_radiation_wm2": _safe_float(zone.get("solar_radiation_wm2"), 500.0),
        "suitable_rooftop_m2": _safe_float(zone.get("suitable_rooftop_m2"), 5000.0),
        "green_area_ratio_pct": _safe_float(zone.get("green_area_ratio_pct"), 20.0),
        "tree_count": _safe_float(zone.get("tree_count"), 200.0),
        "building_spacing_m": _safe_float(zone.get("building_spacing_m"), 10.0),
        "traffic_density": _safe_float(zone.get("traffic_density"), 40.0),
    }


def _score_interventions_for_zone(zone: dict[str, Any]) -> list[dict[str, Any]]:
    m = _extract_zone_metrics(zone)

    tree_benefit = (
        max(0.0, 30.0 - m["green_area_ratio_pct"]) * 1.1
        + max(0.0, m["pm25"] - 15.0) * 0.45
        + (8.0 if m["building_spacing_m"] < 12.0 else 2.0)
    )
    tree_cost = 25.0

    green_roof_benefit = (
        max(0.0, 25.0 - m["green_area_ratio_pct"]) * 0.95
        + max(0.0, m["solar_radiation_wm2"] - 400.0) * 0.04
        + max(0.0, m["aqi"] - 50.0) * 0.15
    )
    green_roof_cost = 30.0

    solar_benefit = (
        max(0.0, m["solar_radiation_wm2"] - 300.0) * 0.09
        + min(30.0, m["suitable_rooftop_m2"] / 1000.0) * 0.9
    )
    solar_cost = 35.0

    traffic_benefit = (
        max(0.0, m["traffic_density"] - 35.0) * 0.65
        + max(0.0, m["no2"] - 25.0) * 0.35
        + (8.0 if m["wind_speed_ms"] < 2.5 else 2.0)
    )
    traffic_cost = 40.0

    candidates = [
        {
            "id": "tree_planting",
            "title": "Rüzgâr Uyumlu Ağaçlandırma",
            "estimated_benefit": round(tree_benefit, 2),
            "cost_units": tree_cost,
            "efficiency_ratio": round(tree_benefit / tree_cost, 3),
            "rationale": (
                f"Yeşil alan %{m['green_area_ratio_pct']:.0f}, PM2.5 {m['pm25']:.1f} µg/m³ ve "
                f"bina aralığı {m['building_spacing_m']:.1f} m."
            ),
        },
        {
            "id": "green_roof",
            "title": "Yaygın Yeşil Çatı Uygulaması",
            "estimated_benefit": round(green_roof_benefit, 2),
            "cost_units": green_roof_cost,
            "efficiency_ratio": round(green_roof_benefit / green_roof_cost, 3),
            "rationale": (
                f"Güneş {m['solar_radiation_wm2']:.0f} W/m² ve yeşil alan %{m['green_area_ratio_pct']:.0f}; "
                "çatı ısısını ve su akışını dengeler."
            ),
        },
        {
            "id": "solar_rooftop",
            "title": "Çatı Tipi Fotovoltaik (GES) Kurulumu",
            "estimated_benefit": round(solar_benefit, 2),
            "cost_units": solar_cost,
            "efficiency_ratio": round(solar_benefit / solar_cost, 3),
            "rationale": (
                f"Güneş {m['solar_radiation_wm2']:.0f} W/m² ve uygun çatı {m['suitable_rooftop_m2']:.0f} m²."
            ),
        },
        {
            "id": "traffic_calming",
            "title": "Trafik Sakinleştirme / Düşük Emisyon Koridoru",
            "estimated_benefit": round(traffic_benefit, 2),
            "cost_units": traffic_cost,
            "efficiency_ratio": round(traffic_benefit / traffic_cost, 3),
            "rationale": (
                f"Trafik %{m['traffic_density']:.0f}, NO2 {m['no2']:.1f} µg/m³, rüzgâr {m['wind_speed_ms']:.1f} m/s."
            ),
        },
    ]

    candidates.sort(key=lambda x: (-x["efficiency_ratio"], -x["estimated_benefit"]))
    return candidates


def optimize_interventions(
    records: list[dict[str, Any]] | None = None,
    budget_units: float = 100.0,
    max_interventions_per_zone: int = 2,
) -> dict[str, Any]:
    analysis = analyze_environment(records=records)
    zones = analysis.get("zones", [])
    if not isinstance(zones, list) or not zones:
        return {
            "status": "empty",
            "budget_units": budget_units,
            "zone_priorities": [],
            "selected_plan": [],
            "total_cost_units": 0.0,
            "total_estimated_benefit": 0.0,
        }

    ranked_zones = sorted(
        zones,
        key=lambda z: (-_safe_float(z.get("eco_risk_score"), 0.0), -_safe_float(z.get("aqi"), 0.0)),
    )

    remaining_budget = max(0.0, float(budget_units))
    total_cost = 0.0
    total_benefit = 0.0
    zone_priorities: list[dict[str, Any]] = []
    selected_plan: list[dict[str, Any]] = []

    for idx, z in enumerate(ranked_zones, start=1):
        z_name = z.get("location_name") or f"Bölge-{idx}"
        z_id = z.get("location_id") or f"zone-{idx}"
        risk = _safe_float(z.get("eco_risk_score"), 0.0)
        candidates = _score_interventions_for_zone(z)

        zone_priorities.append(
            {
                "priority_rank": idx,
                "location_id": z_id,
                "location_name": z_name,
                "eco_risk_score": risk,
                "top_intervention": candidates[0]["title"] if candidates else None,
                "candidate_comparison": candidates,
            }
        )

        picked_for_zone: list[dict[str, Any]] = []
        for item in candidates:
            if len(picked_for_zone) >= max(1, int(max_interventions_per_zone)):
                break
            if item["cost_units"] <= remaining_budget:
                remaining_budget = round(remaining_budget - item["cost_units"], 2)
                total_cost = round(total_cost + item["cost_units"], 2)
                total_benefit = round(total_benefit + item["estimated_benefit"], 2)
                picked_for_zone.append(item)

        if picked_for_zone:
            selected_plan.append(
                {
                    "priority_rank": idx,
                    "location_id": z_id,
                    "location_name": z_name,
                    "eco_risk_score": risk,
                    "interventions": picked_for_zone,
                }
            )

    first_zone = zone_priorities[0] if zone_priorities else {}
    top_combo = selected_plan[0]["interventions"] if selected_plan else []
    headline = (
        f"Önce '{first_zone.get('location_name')}' (risk: {first_zone.get('eco_risk_score')}/100) ele alınmalı; "
        f"öne çıkan müdahaleler: {', '.join(i['title'] for i in top_combo)}."
        if first_zone
        else "Öncelikli müdahale planı oluşturulamadı."
    )

    return {
        "status": "ok",
        "headline": headline,
        "budget_units": budget_units,
        "remaining_budget_units": remaining_budget,
        "total_cost_units": total_cost,
        "total_estimated_benefit": total_benefit,
        "zone_priorities": zone_priorities,
        "selected_plan": selected_plan,
    }


def simulate_what_if(
    records: list[dict[str, Any]] | None = None,
    zone_index: int = 0,
    add_trees: int = 0,
    solar_buildings: int = 0,
    close_street_traffic: bool = False,
    green_roof_pct_boost: float = 0.0,
) -> dict[str, Any]:
    norm_records = normalize_records(records)
    if not norm_records:
        base_analysis = analyze_environment(records=None)
        norm_records = normalize_records(base_analysis.get("zones"))

    safe_idx = max(0, min(int(zone_index), len(norm_records) - 1))
    before_record = copy.deepcopy(norm_records[safe_idx])
    after_record = copy.deepcopy(before_record)

    before_analysis = analyze_environment(records=[before_record])
    before_zone = before_analysis["zones"][0]

    applied_actions: list[str] = []
    extra_co2_tons = 0.0

    if add_trees > 0:
        trees = int(add_trees)
        cur_trees = _safe_float(after_record.get("tree_count"), 200.0)
        cur_green = _safe_float(after_record.get("green_area_ratio_pct"), 15.0)
        cur_pm25 = _safe_float(after_record.get("pm25"), 20.0)
        cur_aqi = _safe_float(after_record.get("aqi"), 60.0)

        after_record["tree_count"] = cur_trees + trees
        after_record["green_area_ratio_pct"] = min(75.0, round(cur_green + (trees / 100.0) * 1.5, 2))
        after_record["pm25"] = max(5.0, round(cur_pm25 - (trees / 500.0) * 3.2, 2))
        after_record["aqi"] = max(15.0, round(cur_aqi - (trees / 500.0) * 6.5, 2))
        extra_co2_tons += trees * 0.022
        applied_actions.append(f"+{trees} ağaç")

    if solar_buildings > 0:
        b_count = int(solar_buildings)
        cur_roof = _safe_float(after_record.get("suitable_rooftop_m2"), 5000.0)
        after_record["suitable_rooftop_m2"] = round(cur_roof + b_count * 120.0, 2)
        extra_co2_tons += b_count * 4.5
        applied_actions.append(f"{b_count} binaya GES")

    if close_street_traffic:
        cur_traffic = _safe_float(after_record.get("traffic_density"), 50.0)
        cur_no2 = _safe_float(after_record.get("no2"), 30.0)
        cur_pm25 = _safe_float(after_record.get("pm25"), 20.0)
        cur_aqi = _safe_float(after_record.get("aqi"), 60.0)

        after_record["traffic_density"] = max(5.0, round(cur_traffic * 0.55, 2))
        after_record["no2"] = max(8.0, round(cur_no2 * 0.72, 2))
        after_record["pm25"] = max(5.0, round(cur_pm25 * 0.84, 2))
        after_record["aqi"] = max(15.0, round(cur_aqi * 0.82, 2))
        extra_co2_tons += 18.0
        applied_actions.append("cadde trafiğe kapatıldı")

    if green_roof_pct_boost > 0:
        boost = float(green_roof_pct_boost)
        cur_green = _safe_float(after_record.get("green_area_ratio_pct"), 15.0)
        after_record["green_area_ratio_pct"] = min(75.0, round(cur_green + boost, 2))
        extra_co2_tons += boost * 3.0
        applied_actions.append(f"+{boost:.1f}% yeşil alan")

    after_analysis = analyze_environment(records=[after_record])
    after_zone = after_analysis["zones"][0]

    before_risk = _safe_float(before_zone.get("eco_risk_score"), 0.0)
    after_risk = _safe_float(after_zone.get("eco_risk_score"), 0.0)
    before_aqi = _safe_float(before_zone.get("aqi"), 0.0)
    after_aqi = _safe_float(after_zone.get("aqi"), 0.0)

    base_co2 = _safe_float(before_zone.get("annual_co2_reduction_tons"), 0.0)
    if base_co2 <= 0.0:
        base_co2 = _safe_float(before_zone.get("solar_co2_reduction_tons"), 120.0)
    after_co2 = round(base_co2 + extra_co2_tons, 1)
    before_co2 = round(base_co2, 1)

    summary_text = (
        f"Senaryo ({', '.join(applied_actions) or 'değişiklik yok'}) sonrası "
        f"'{after_zone.get('location_name')}': risk {before_risk:.1f} -> {after_risk:.1f} "
        f"({after_risk - before_risk:+.1f}), AQI {before_aqi:.0f} -> {after_aqi:.0f} "
        f"({after_aqi - before_aqi:+.0f}), yıllık CO2 kazanımı {before_co2:.1f} -> {after_co2:.1f} ton "
        f"({after_co2 - before_co2:+.1f} ton)."
    )

    return {
        "status": "ok",
        "is_simulated": True,
        "location_name": after_zone.get("location_name"),
        "applied_actions": applied_actions,
        "summary": summary_text,
        "before": {
            "eco_risk_score": before_risk,
            "aqi": before_aqi,
            "pm25": _safe_float(before_zone.get("pm25"), 0.0),
            "no2": _safe_float(before_zone.get("no2"), 0.0),
            "green_area_ratio_pct": _safe_float(before_zone.get("green_area_ratio_pct"), 0.0),
            "annual_co2_reduction_tons": before_co2,
        },
        "after": {
            "eco_risk_score": after_risk,
            "aqi": after_aqi,
            "pm25": _safe_float(after_zone.get("pm25"), 0.0),
            "no2": _safe_float(after_zone.get("no2"), 0.0),
            "green_area_ratio_pct": _safe_float(after_zone.get("green_area_ratio_pct"), 0.0),
            "annual_co2_reduction_tons": after_co2,
        },
        "delta": {
            "eco_risk_score": round(after_risk - before_risk, 2),
            "aqi": round(after_aqi - before_aqi, 2),
            "annual_co2_reduction_tons": round(after_co2 - before_co2, 2),
        },
    }


if __name__ == "__main__":
    import json
    from pathlib import Path

    sample_path = Path("data/sample_data.json")
    recs = None
    if sample_path.exists():
        raw = json.loads(sample_path.read_text(encoding="utf-8"))
        recs = raw.get("records")

    opt = optimize_interventions(records=recs, budget_units=100.0)
    print("=== OPTİMİZASYON ===")
    print(opt["headline"])
    for p in opt["selected_plan"]:
        print(f"- {p['location_name']}: {', '.join(i['title'] for i in p['interventions'])}")

    sim = simulate_what_if(
        records=recs,
        zone_index=0,
        add_trees=500,
        solar_buildings=20,
        close_street_traffic=True,
    )
    print("\n=== WHAT-IF SİMÜLASYON ===")
    print(sim["summary"])