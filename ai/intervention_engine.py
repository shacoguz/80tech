from __future__ import annotations

import copy
import json
from typing import Any

from analyzer import analyze_environment
from normalizer import normalize_records

DEFAULT_REFERENCE_VALUES: dict[str, float] = {
    "aqi": 60.0,
    "pm25": 18.0,
    "no2": 25.0,
    "wind_speed_ms": 2.5,
    "solar_radiation_wm2": 500.0,
    "suitable_rooftop_m2": 5000.0,
    "green_area_ratio_pct": 20.0,
    "tree_count": 200.0,
    "building_spacing_m": 10.0,
    "traffic_density": 40.0,
}

SIMULATION_ASSUMPTIONS: dict[str, Any] = {
    "co2_per_tree_tons_year": 0.022,
    "co2_per_solar_building_tons_year": 4.5,
    "rooftop_m2_per_solar_building": 120.0,
    "co2_traffic_closure_tons_year": 18.0,
    "aqi_reduction_per_500_trees": 6.5,
    "pm25_reduction_per_500_trees": 3.2,
    "traffic_closure_aqi_multiplier": 0.82,
    "traffic_closure_no2_multiplier": 0.72,
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _risk_to_color(risk_score: float) -> str:
    if risk_score >= 65.0:
        return "red"
    if risk_score >= 45.0:
        return "orange"
    return "green"


def _flatten_keys(data: Any, out: dict[str, Any]) -> None:
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict):
                _flatten_keys(v, out)
            else:
                out[str(k).strip().lower()] = v


def _inspect_missing_fields(raw_record: dict[str, Any] | None) -> dict[str, Any]:
    """
    Detect missing/null sensor fields across flat or nested records so the UI
    and jury can clearly see which values were imputed with reference defaults.
    """
    if not isinstance(raw_record, dict):
        return {
            "missing_fields": list(DEFAULT_REFERENCE_VALUES.keys()),
            "imputed_defaults": dict(DEFAULT_REFERENCE_VALUES),
            "data_completeness_pct": 0.0,
            "is_degraded": True,
        }

    flat: dict[str, Any] = {}
    _flatten_keys(raw_record, flat)

    aliases: dict[str, tuple[str, ...]] = {
        "aqi": ("aqi", "air_quality_index"),
        "pm25": ("pm25", "pm2_5"),
        "no2": ("no2",),
        "wind_speed_ms": ("wind_speed_ms", "wind_speed"),
        "solar_radiation_wm2": ("solar_radiation_wm2", "solar_radiation", "irradiance_wm2"),
        "suitable_rooftop_m2": ("suitable_rooftop_m2", "rooftop_area_m2", "available_rooftop_m2"),
        "green_area_ratio_pct": ("green_area_ratio_pct", "green_ratio_pct", "green_space_pct"),
        "tree_count": ("tree_count", "trees"),
        "building_spacing_m": ("building_spacing_m", "avg_building_spacing_m"),
        "traffic_density": ("traffic_density", "traffic_load_pct"),
    }

    missing: list[str] = []
    imputed: dict[str, float] = {}

    for field, default_val in DEFAULT_REFERENCE_VALUES.items():
        keys_to_check = aliases.get(field, (field,))
        found_val = None
        for k in keys_to_check:
            if k in flat and flat[k] is not None and not (isinstance(flat[k], str) and not flat[k].strip()):
                found_val = flat[k]
                break
        if found_val is None:
            missing.append(field)
            imputed[field] = default_val

    total_fields = len(DEFAULT_REFERENCE_VALUES)
    present_fields = total_fields - len(missing)
    completeness = round((present_fields / total_fields) * 100.0, 1)

    return {
        "missing_fields": missing,
        "imputed_defaults": imputed,
        "data_completeness_pct": completeness,
        "is_degraded": len(missing) > 0,
    }


def _extract_zone_metrics(zone: dict[str, Any]) -> dict[str, float]:
    return {
        "eco_risk_score": _safe_float(zone.get("eco_risk_score"), 50.0),
        "aqi": _safe_float(zone.get("aqi"), DEFAULT_REFERENCE_VALUES["aqi"]),
        "pm25": _safe_float(zone.get("pm25"), DEFAULT_REFERENCE_VALUES["pm25"]),
        "no2": _safe_float(zone.get("no2"), DEFAULT_REFERENCE_VALUES["no2"]),
        "wind_speed_ms": _safe_float(zone.get("wind_speed_ms"), DEFAULT_REFERENCE_VALUES["wind_speed_ms"]),
        "solar_radiation_wm2": _safe_float(
            zone.get("solar_radiation_wm2"), DEFAULT_REFERENCE_VALUES["solar_radiation_wm2"]
        ),
        "suitable_rooftop_m2": _safe_float(
            zone.get("suitable_rooftop_m2"), DEFAULT_REFERENCE_VALUES["suitable_rooftop_m2"]
        ),
        "green_area_ratio_pct": _safe_float(
            zone.get("green_area_ratio_pct"), DEFAULT_REFERENCE_VALUES["green_area_ratio_pct"]
        ),
        "tree_count": _safe_float(zone.get("tree_count"), DEFAULT_REFERENCE_VALUES["tree_count"]),
        "building_spacing_m": _safe_float(
            zone.get("building_spacing_m"), DEFAULT_REFERENCE_VALUES["building_spacing_m"]
        ),
        "traffic_density": _safe_float(zone.get("traffic_density"), DEFAULT_REFERENCE_VALUES["traffic_density"]),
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


def build_chart_payload(
    location_id: str,
    location_name: str,
    before: dict[str, float],
    after: dict[str, float],
    delta: dict[str, float],
    applied_actions: list[str],
    visual_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build ready-to-render JSON arrays for Frontend charts (KPI cards, before/after bars,
    5-day forecast curves) and Digital-Twin map visual triggers.
    """
    b_risk = round(_safe_float(before.get("eco_risk_score"), 0.0), 1)
    a_risk = round(_safe_float(after.get("eco_risk_score"), 0.0), 1)
    d_risk = round(_safe_float(delta.get("eco_risk_score"), a_risk - b_risk), 1)

    b_aqi = round(_safe_float(before.get("aqi"), 0.0), 1)
    a_aqi = round(_safe_float(after.get("aqi"), 0.0), 1)
    d_aqi = round(_safe_float(delta.get("aqi"), a_aqi - b_aqi), 1)

    b_pm25 = round(_safe_float(before.get("pm25"), 0.0), 1)
    a_pm25 = round(_safe_float(after.get("pm25"), 0.0), 1)

    b_co2 = round(_safe_float(before.get("annual_co2_reduction_tons"), 0.0), 1)
    a_co2 = round(_safe_float(after.get("annual_co2_reduction_tons"), 0.0), 1)
    d_co2 = round(_safe_float(delta.get("annual_co2_reduction_tons"), a_co2 - b_co2), 1)

    v = visual_params or {}
    actions_label = ", ".join(applied_actions) if applied_actions else "müdahale"
    short_caption = (
        f"{location_name} için ({actions_label}): Eko-Risk {b_risk} -> {a_risk} ({d_risk:+.1f}), "
        f"AQI {b_aqi:.0f} -> {a_aqi:.0f} ({d_aqi:+.0f}), yıllık CO2 kazanımı {d_co2:+.1f} ton."
    )

    days = ["Gün 1", "Gün 2", "Gün 3", "Gün 4", "Gün 5"]
    baseline_curve = [round(max(10.0, b_aqi + i * 1.4), 1) for i in range(5)]
    intervention_curve = [round(max(10.0, a_aqi - i * 0.8), 1) for i in range(5)]

    return {
        "short_caption": short_caption,
        "kpi_cards": [
            {
                "id": "risk",
                "label": "Eko-Risk Skoru",
                "before": b_risk,
                "after": a_risk,
                "delta": d_risk,
                "unit": "puan",
                "status": "improved" if d_risk < 0 else "unchanged",
            },
            {
                "id": "aqi",
                "label": "Hava Kalitesi (AQI)",
                "before": b_aqi,
                "after": a_aqi,
                "delta": d_aqi,
                "unit": "AQI",
                "status": "improved" if d_aqi < 0 else "unchanged",
            },
            {
                "id": "co2",
                "label": "Yıllık CO2 Kazanımı",
                "before": b_co2,
                "after": a_co2,
                "delta": d_co2,
                "unit": "ton",
                "status": "improved" if d_co2 > 0 else "unchanged",
            },
        ],
        "bar_chart": {
            "labels": ["Eko-Risk", "AQI", "PM2.5"],
            "before": [b_risk, b_aqi, b_pm25],
            "after": [a_risk, a_aqi, a_pm25],
        },
        "forecast_comparison": {
            "metric": "AQI",
            "days": days,
            "baseline": baseline_curve,
            "with_intervention": intervention_curve,
        },
        "highlighted_zone": {
            "location_id": location_id,
            "location_name": location_name,
            "before_color": _risk_to_color(b_risk),
            "color_code": _risk_to_color(a_risk),
        },
        "twin_visual_hints": {
            "location_id": location_id,
            "added_trees": int(v.get("add_trees", 0)),
            "solar_buildings": int(v.get("solar_buildings", 0)),
            "traffic_closed": bool(v.get("close_street_traffic", False)),
            "custom_actions": list(v.get("custom_actions") or []),
            "wind_corridor_status": (
                "improved"
                if (v.get("add_trees", 0) > 0 or v.get("close_street_traffic") or v.get("custom_actions"))
                else "stable"
            ),
        },
    }


def optimize_interventions(
    records: list[dict[str, Any]] | None = None,
    budget_units: float = 100.0,
    max_interventions_per_zone: int = 2,
) -> dict[str, Any]:
    raw_list = records if isinstance(records, list) else []
    missing_report = [
        {
            "location_name": r.get("location_name") or f"Kayıt-{idx + 1}",
            **_inspect_missing_fields(r),
        }
        for idx, r in enumerate(raw_list)
        if isinstance(r, dict)
    ]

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
            "missing_fields_report": missing_report,
            "assumptions": SIMULATION_ASSUMPTIONS,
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
                "color_code": _risk_to_color(risk),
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
        "missing_fields_report": missing_report,
        "assumptions": SIMULATION_ASSUMPTIONS,
    }


def _select_target_zone_index(
    norm_records: list[dict[str, Any]],
    zone_index: int | None = None,
    target_zone_id: str | None = None,
    target_zone_name: str | None = None,
    prioritize_highest_risk: bool = True,
    raw_records: list[dict[str, Any]] | None = None,
) -> int:
    if target_zone_id:
        for idx, rec in enumerate(norm_records):
            if str(rec.get("location_id", "")).strip().lower() == target_zone_id.strip().lower():
                return idx

    if target_zone_name:
        needle = target_zone_name.strip().lower()
        for idx, rec in enumerate(norm_records):
            if needle in str(rec.get("location_name", "")).strip().lower():
                return idx

    if zone_index is not None:
        return max(0, min(int(zone_index), len(norm_records) - 1))

    if prioritize_highest_risk and len(norm_records) > 1:
        best_idx = 0
        best_key = (-1.0, -1.0)
        for idx, rec in enumerate(norm_records):
            zones = analyze_environment(records=[rec]).get("zones", [])
            if isinstance(zones, list) and zones:
                z = zones[0]
                key = (
                    _safe_float(z.get("eco_risk_score"), 0.0),
                    _safe_float(z.get("aqi"), 0.0),
                )
                if key > best_key:
                    best_key = key
                    best_idx = idx
        return best_idx

    return 0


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
) -> dict[str, Any]:
    raw_records = records if isinstance(records, list) else []
    norm_records = normalize_records(records)
    if not norm_records:
        base_analysis = analyze_environment(records=None)
        norm_records = normalize_records(base_analysis.get("zones"))

    safe_idx = _select_target_zone_index(
        norm_records=norm_records,
        zone_index=zone_index,
        target_zone_id=target_zone_id,
        target_zone_name=target_zone_name,
        prioritize_highest_risk=prioritize_highest_risk,
        raw_records=raw_records,
    )

    raw_target = raw_records[safe_idx] if safe_idx < len(raw_records) else norm_records[safe_idx]
    missing_info = _inspect_missing_fields(raw_target)

    before_record = copy.deepcopy(norm_records[safe_idx])
    after_record = copy.deepcopy(before_record)

    before_analysis = analyze_environment(records=[before_record])
    before_zone = before_analysis["zones"][0]

    applied_actions: list[str] = []
    extra_co2_tons = 0.0

    if add_trees > 0:
        trees = int(add_trees)
        cur_trees = _safe_float(after_record.get("tree_count"), DEFAULT_REFERENCE_VALUES["tree_count"])
        cur_green = _safe_float(after_record.get("green_area_ratio_pct"), DEFAULT_REFERENCE_VALUES["green_area_ratio_pct"])
        cur_pm25 = _safe_float(after_record.get("pm25"), DEFAULT_REFERENCE_VALUES["pm25"])
        cur_aqi = _safe_float(after_record.get("aqi"), DEFAULT_REFERENCE_VALUES["aqi"])

        after_record["tree_count"] = cur_trees + trees
        after_record["green_area_ratio_pct"] = min(75.0, round(cur_green + (trees / 100.0) * 1.5, 2))
        after_record["pm25"] = max(
            5.0, round(cur_pm25 - (trees / 500.0) * SIMULATION_ASSUMPTIONS["pm25_reduction_per_500_trees"], 2)
        )
        after_record["aqi"] = max(
            15.0, round(cur_aqi - (trees / 500.0) * SIMULATION_ASSUMPTIONS["aqi_reduction_per_500_trees"], 2)
        )
        extra_co2_tons += trees * SIMULATION_ASSUMPTIONS["co2_per_tree_tons_year"]
        applied_actions.append(f"+{trees} ağaç")

    if solar_buildings > 0:
        b_count = int(solar_buildings)
        cur_roof = _safe_float(after_record.get("suitable_rooftop_m2"), DEFAULT_REFERENCE_VALUES["suitable_rooftop_m2"])
        after_record["suitable_rooftop_m2"] = round(
            cur_roof + b_count * SIMULATION_ASSUMPTIONS["rooftop_m2_per_solar_building"], 2
        )
        extra_co2_tons += b_count * SIMULATION_ASSUMPTIONS["co2_per_solar_building_tons_year"]
        applied_actions.append(f"{b_count} binaya GES")

    if close_street_traffic:
        cur_traffic = _safe_float(after_record.get("traffic_density"), DEFAULT_REFERENCE_VALUES["traffic_density"])
        cur_no2 = _safe_float(after_record.get("no2"), DEFAULT_REFERENCE_VALUES["no2"])
        cur_pm25 = _safe_float(after_record.get("pm25"), DEFAULT_REFERENCE_VALUES["pm25"])
        cur_aqi = _safe_float(after_record.get("aqi"), DEFAULT_REFERENCE_VALUES["aqi"])

        after_record["traffic_density"] = max(5.0, round(cur_traffic * 0.55, 2))
        after_record["no2"] = max(8.0, round(cur_no2 * SIMULATION_ASSUMPTIONS["traffic_closure_no2_multiplier"], 2))
        after_record["pm25"] = max(5.0, round(cur_pm25 * 0.84, 2))
        after_record["aqi"] = max(15.0, round(cur_aqi * SIMULATION_ASSUMPTIONS["traffic_closure_aqi_multiplier"], 2))
        extra_co2_tons += SIMULATION_ASSUMPTIONS["co2_traffic_closure_tons_year"]
        applied_actions.append("cadde trafiğe kapatıldı")

    if green_roof_pct_boost > 0:
        boost = float(green_roof_pct_boost)
        cur_green = _safe_float(after_record.get("green_area_ratio_pct"), DEFAULT_REFERENCE_VALUES["green_area_ratio_pct"])
        after_record["green_area_ratio_pct"] = min(75.0, round(cur_green + boost, 2))
        extra_co2_tons += boost * 3.0
        applied_actions.append(f"+{boost:.1f}% yeşil alan")

    custom_labels: list[str] = []
    if custom_actions:
        for act in custom_actions:
            if not isinstance(act, dict):
                continue
            label = str(act.get("label") or "").strip()
            if not label:
                continue
            aqi_drop = max(0.0, min(45.0, _safe_float(act.get("aqi_drop"), 0.0)))
            pm25_drop = max(0.0, min(25.0, _safe_float(act.get("pm25_drop"), 0.0)))
            no2_drop = max(0.0, min(25.0, _safe_float(act.get("no2_drop"), 0.0)))
            co2_gain = max(0.0, min(150.0, _safe_float(act.get("co2_tons"), 0.0)))

            if aqi_drop > 0:
                after_record["aqi"] = max(
                    15.0, round(_safe_float(after_record.get("aqi"), DEFAULT_REFERENCE_VALUES["aqi"]) - aqi_drop, 2)
                )
            if pm25_drop > 0:
                after_record["pm25"] = max(
                    5.0, round(_safe_float(after_record.get("pm25"), DEFAULT_REFERENCE_VALUES["pm25"]) - pm25_drop, 2)
                )
            if no2_drop > 0:
                after_record["no2"] = max(
                    8.0, round(_safe_float(after_record.get("no2"), DEFAULT_REFERENCE_VALUES["no2"]) - no2_drop, 2)
                )
            extra_co2_tons += co2_gain
            applied_actions.append(label)
            custom_labels.append(label)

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

    loc_id = str(after_zone.get("location_id") or f"zone-{safe_idx + 1}")
    loc_name = str(after_zone.get("location_name") or f"Bölge-{safe_idx + 1}")

    before_metrics = {
        "eco_risk_score": before_risk,
        "aqi": before_aqi,
        "pm25": _safe_float(before_zone.get("pm25"), 0.0),
        "no2": _safe_float(before_zone.get("no2"), 0.0),
        "green_area_ratio_pct": _safe_float(before_zone.get("green_area_ratio_pct"), 0.0),
        "annual_co2_reduction_tons": before_co2,
    }
    after_metrics = {
        "eco_risk_score": after_risk,
        "aqi": after_aqi,
        "pm25": _safe_float(after_zone.get("pm25"), 0.0),
        "no2": _safe_float(after_zone.get("no2"), 0.0),
        "green_area_ratio_pct": _safe_float(after_zone.get("green_area_ratio_pct"), 0.0),
        "annual_co2_reduction_tons": after_co2,
    }
    delta_metrics = {
        "eco_risk_score": round(after_risk - before_risk, 2),
        "aqi": round(after_aqi - before_aqi, 2),
        "annual_co2_reduction_tons": round(after_co2 - before_co2, 2),
    }

    summary_text = (
        f"Senaryo ({', '.join(applied_actions) or 'değişiklik yok'}) sonrası "
        f"'{loc_name}': risk {before_risk:.1f} -> {after_risk:.1f} "
        f"({after_risk - before_risk:+.1f}), AQI {before_aqi:.0f} -> {after_aqi:.0f} "
        f"({after_aqi - before_aqi:+.0f}), yıllık CO2 kazanımı {before_co2:.1f} -> {after_co2:.1f} ton "
        f"({after_co2 - before_co2:+.1f} ton)."
    )

    chart_payload = build_chart_payload(
        location_id=loc_id,
        location_name=loc_name,
        before=before_metrics,
        after=after_metrics,
        delta=delta_metrics,
        applied_actions=applied_actions,
        visual_params={
            "add_trees": add_trees,
            "solar_buildings": solar_buildings,
            "close_street_traffic": close_street_traffic,
            "custom_actions": custom_labels,
        },
    )

    return {
        "status": "ok",
        "is_simulated": True,
        "location_id": loc_id,
        "location_name": loc_name,
        "applied_actions": applied_actions,
        "summary": summary_text,
        "before": before_metrics,
        "after": after_metrics,
        "delta": delta_metrics,
        "missing_fields": missing_info["missing_fields"],
        "data_completeness_pct": missing_info["data_completeness_pct"],
        "assumptions": SIMULATION_ASSUMPTIONS,
        "chart_payload": chart_payload,
    }


def build_jury_brief(
    records: list[dict[str, Any]] | None = None,
    budget_units: float = 100.0,
) -> dict[str, Any]:
    """
    Single-call executive summary combining optimization, highest-risk what-if simulation,
    missing-field transparency, and frontend chart payload.
    """
    opt = optimize_interventions(records=records, budget_units=budget_units)
    sim = simulate_what_if(
        records=records,
        add_trees=500,
        solar_buildings=20,
        close_street_traffic=True,
        prioritize_highest_risk=True,
    )
    return {
        "status": "ok",
        "optimization": opt,
        "default_what_if": sim,
        "chart_payload": sim.get("chart_payload"),
        "missing_fields": sim.get("missing_fields", []),
        "data_completeness_pct": sim.get("data_completeness_pct", 100.0),
    }


if __name__ == "__main__":
    from pathlib import Path

    sample_path = Path("data/sample_data.json")
    recs = None
    if sample_path.exists():
        raw = json.loads(sample_path.read_text(encoding="utf-8"))
        recs = raw.get("records")

    brief = build_jury_brief(records=recs, budget_units=100.0)
    print("=== OPTİMİZASYON ===")
    print(brief["optimization"]["headline"])

    print("\n=== EN RİSKLİ BÖLGE WHAT-IF SİMÜLASYON ===")
    print(brief["default_what_if"]["summary"])
    print(f"Veri Tamlığı: %{brief['data_completeness_pct']} | Eksik Alanlar: {brief['missing_fields']}")

    print("\n=== FRONTEND & DIGITAL-TWIN CHART PAYLOAD ===")
    print(json.dumps(brief["chart_payload"], ensure_ascii=False, indent=2))