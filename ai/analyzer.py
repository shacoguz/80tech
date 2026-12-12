from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from normalizer import HEALTHY_BENCHMARKS, evaluate_metric_health, normalize_records

DEFAULT_SYSTEM_LOSS_RATIO = 0.14  # Sözleşme Bölüm 10.3: ~%14 sistem kaybı
DEFAULT_PANEL_EFFICIENCY = 0.20  # %20 tipik panel verimliliği (varsayım)
DEFAULT_PEAK_SUN_FACTOR = 0.15  # 1000 W/m2 referansına göre kWp ölçek çarpanı
DEFAULT_EFFECTIVE_SUN_HOURS_YEAR = 1400.0  # Yıllık eşdeğer güneşlenme saati (varsayım)
DEFAULT_CO2_KG_PER_KWH = 0.44  # MWh -> ton CO2 dönüşümü için referans faktör (varsayım)

MOCK_RECORDS: list[dict[str, Any]] = [
    {
        "location": {
            "id": "zone-sogutlucesme",
            "name": "Söğütlüçeşme Kavşak & E-5 Bağlantısı",
            "latitude": 40.9912,
            "longitude": 29.0375,
        },
        "environment": {
            "aqi": 129,
            "pm25": 49.8,
            "pm10": 84.5,
            "no2": 64.1,
            "temperature_c": 30.4,
            "humidity_pct": 54,
            "wind_speed_ms": 1.9,
            "wind_direction_deg": 50,
            "solar_radiation_wm2": 650,
        },
        "solar": {
            "suitable_rooftop_m2": 18500.0,
        },
    },
    {
        "location": {
            "id": "zone-moda-sahil",
            "name": "Moda Sahil & Park Koridoru",
            "latitude": 40.9785,
            "longitude": 29.0268,
        },
        "environment": {
            "aqi": 54,
            "pm25": 14.2,
            "pm10": 28.0,
            "no2": 21.5,
            "temperature_c": 27.1,
            "humidity_pct": 62,
            "wind_speed_ms": 4.2,
            "wind_direction_deg": 210,
            "solar_radiation_wm2": 710,
        },
        "solar": {
            "suitable_rooftop_m2": 9200.0,
        },
    },
    {
        "location": {
            "id": "zone-sanayi-batisi",
            "name": "Batı Sanayi & Depolama Bölgesi",
            "latitude": 40.9850,
            "longitude": 29.0620,
        },
        "environment": {
            "aqi": 152,
            "pm25": 61.4,
            "pm10": 102.0,
            "no2": 78.3,
            "temperature_c": 32.2,
            "humidity_pct": 48,
            "wind_speed_ms": 1.4,
            "wind_direction_deg": 85,
            "solar_radiation_wm2": 680,
        },
        "solar": {
            "suitable_rooftop_m2": 26400.0,
        },
    },
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _build_meta(is_mock: bool, source: str = "SampleData") -> dict[str, Any]:
    return {
        "source": source,
        "is_mock": is_mock,
        "is_simulated": False,
        "timestamp": _utc_now_iso(),
    }


def _safe_float(value: Any, default: float) -> float:
    try:
        if value is None or (isinstance(value, float) and np.isnan(value)):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _normalize_records(
    records: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], bool]:
    if records and len(records) > 0:
        return normalize_records(records), False
    return normalize_records(MOCK_RECORDS), True


def calculate_eco_risk_dataframe(
    records: list[dict[str, Any]] | None = None,
) -> tuple[pd.DataFrame, bool]:
    """Her bölge/kayıt için 0-100 aralığında EcoRisk Score hesaplar."""
    raw_records, is_mock = _normalize_records(records)
    rows: list[dict[str, Any]] = []

    for item in raw_records:
        loc = item.get("location", {})
        env = item.get("environment", {})
        urb = item.get("urban_and_ecology", {})
        carb = item.get("climate_and_carbon", {})

        aqi = _safe_float(env.get("aqi"), 50.0)
        pm25 = _safe_float(env.get("pm25"), 15.0)
        pm10 = _safe_float(env.get("pm10"), 35.0)
        no2 = _safe_float(env.get("no2"), 25.0)
        so2 = _safe_float(env.get("so2"), 18.0)
        o3 = _safe_float(env.get("o3"), 65.0)
        co = _safe_float(env.get("co"), 1.2)
        temp_c = _safe_float(env.get("temperature_c"), 25.0)
        wind_ms = max(_safe_float(env.get("wind_speed_ms"), 2.0), 0.1)

        # Normalleştirilmiş risk bileşenleri (0-100)
        aqi_risk = np.clip((aqi / 200.0) * 100.0, 0.0, 100.0)
        pm25_risk = np.clip((pm25 / 75.0) * 100.0, 0.0, 100.0)
        no2_risk = np.clip((no2 / 100.0) * 100.0, 0.0, 100.0)
        heat_risk = np.clip(((temp_c - 20.0) / 20.0) * 100.0, 0.0, 100.0)
        # Düşük rüzgâr hızı kirletici birikimini artırır
        stagnation_risk = np.clip(((5.0 - wind_ms) / 5.0) * 100.0, 0.0, 100.0)

        eco_risk_score = float(
            np.clip(
                0.35 * aqi_risk
                + 0.25 * pm25_risk
                + 0.15 * no2_risk
                + 0.15 * heat_risk
                + 0.10 * stagnation_risk,
                0.0,
                100.0,
            )
        )

        if eco_risk_score >= 70.0:
            risk_level = "high"
        elif eco_risk_score >= 40.0:
            risk_level = "medium"
        else:
            risk_level = "low"

        health_checks = item.get("health_checks") or {
            "aqi": evaluate_metric_health("aqi", aqi),
            "pm25": evaluate_metric_health("pm25", pm25),
            "pm10": evaluate_metric_health("pm10", pm10),
            "no2": evaluate_metric_health("no2", no2),
            "so2": evaluate_metric_health("so2", so2),
            "o3": evaluate_metric_health("o3", o3),
            "co": evaluate_metric_health("co", co),
            "wind_speed_ms": evaluate_metric_health("wind_speed_ms", wind_ms),
        }

        rows.append(
            {
                "location_id": str(loc.get("id", "unknown-zone")),
                "location_name": str(loc.get("name", "Bilinmeyen Bölge")),
                "latitude": _safe_float(loc.get("latitude"), 0.0),
                "longitude": _safe_float(loc.get("longitude"), 0.0),
                "province": loc.get("province"),
                "district": loc.get("district"),
                "neighborhood": loc.get("neighborhood"),
                "address": loc.get("address"),
                "building_name": loc.get("building_name"),
                "altitude_m": loc.get("altitude_m"),
                "terrain_slope_deg": loc.get("terrain_slope_deg"),
                "terrain_aspect": loc.get("terrain_aspect"),
                "aqi": aqi,
                "pm25": pm25,
                "pm10": pm10,
                "no2": no2,
                "so2": so2,
                "o3": o3,
                "co": co,
                "temperature_c": temp_c,
                "humidity_pct": _safe_float(env.get("humidity_pct"), 55.0),
                "wind_speed_ms": wind_ms,
                "wind_direction_deg": _safe_float(env.get("wind_direction_deg"), 45.0),
                "wind_gust_ms": env.get("wind_gust_ms"),
                "prevailing_wind_direction": env.get("prevailing_wind_direction"),
                "solar_radiation_wm2": _safe_float(env.get("solar_radiation_wm2"), 550.0),
                "building_height_m": urb.get("building_height_m"),
                "floor_count": urb.get("floor_count"),
                "building_count": urb.get("building_count"),
                "building_density": urb.get("building_density"),
                "building_spacing_m": urb.get("building_spacing_m"),
                "green_area_ratio_pct": urb.get("green_area_ratio_pct"),
                "ndvi": urb.get("ndvi"),
                "tree_count": urb.get("tree_count"),
                "soil_type": urb.get("soil_type"),
                "soil_ph": urb.get("soil_ph"),
                "soil_moisture_pct": urb.get("soil_moisture_pct"),
                "frost_risk": urb.get("frost_risk"),
                "traffic_density": env.get("traffic_density"),
                "distance_to_industry_m": env.get("distance_to_industry_m"),
                "green_roof_potential": item.get("solar", {}).get("green_roof_potential"),
                "optimal_orientation": item.get("solar", {}).get("optimal_orientation"),
                "optimal_tilt_deg": item.get("solar", {}).get("optimal_tilt_deg"),
                "annual_co2_reduction_tons": carb.get("annual_co2_reduction_tons"),
                "eco_risk_score": round(eco_risk_score, 2),
                "risk_level": risk_level,
                "health_checks": health_checks,
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(by="eco_risk_score", ascending=False).reset_index(drop=True)
    return df, is_mock


def evaluate_solar_potential(
    records: list[dict[str, Any]] | None = None,
    panel_efficiency: float = DEFAULT_PANEL_EFFICIENCY,
    system_loss_ratio: float = DEFAULT_SYSTEM_LOSS_RATIO,
    effective_sun_hours_year: float = DEFAULT_EFFECTIVE_SUN_HOURS_YEAR,
    co2_kg_per_kwh: float = DEFAULT_CO2_KG_PER_KWH,
) -> dict[str, Any]:
    """Çatı alanı, ışınım, panel verimliliği ve sistem kayıplarıyla güneş potansiyelini sıralar."""
    raw_records, is_mock = _normalize_records(records)
    loss_ratio = float(np.clip(system_loss_ratio, 0.0, 0.9))
    efficiency = float(np.clip(panel_efficiency, 0.05, 0.45))

    ranked_items: list[dict[str, Any]] = []

    for item in raw_records:
        loc = item.get("location", {})
        env = item.get("environment", {})
        solar_in = item.get("solar", {})

        rooftop_m2 = max(_safe_float(solar_in.get("suitable_rooftop_m2"), 0.0), 0.0)
        irradiance_wm2 = max(_safe_float(env.get("solar_radiation_wm2"), 500.0), 0.0)

        # Işınım oranı (1000 W/m2 STC referansına göre ölçeklenir)
        irradiance_factor = np.clip(irradiance_wm2 / 1000.0, 0.2, 1.3)
        usable_panel_ratio = 0.65  # Çatı erişim/gölge payı (varsayım)

        estimated_kwp = (
            rooftop_m2
            * usable_panel_ratio
            * efficiency
            * DEFAULT_PEAK_SUN_FACTOR
            * irradiance_factor
            * 10.0
        )
        gross_mwh = (estimated_kwp * effective_sun_hours_year) / 1000.0
        net_generation_mwh = gross_mwh * (1.0 - loss_ratio)
        annual_co2_tons = (net_generation_mwh * 1000.0 * co2_kg_per_kwh) / 1000.0

        # Uygunluk skoru: kapasite ve ışınımın normalize birleşimi (0-100)
        suitability_score = float(
            np.clip(
                0.70 * np.clip(estimated_kwp / 3000.0, 0.0, 1.0) * 100.0
                + 0.30 * np.clip(irradiance_wm2 / 1000.0, 0.0, 1.0) * 100.0,
                0.0,
                100.0,
            )
        )

        ranked_items.append(
            {
                "location_id": str(loc.get("id", "unknown-zone")),
                "location_name": str(loc.get("name", "Bilinmeyen Bölge")),
                "suitability_score": round(suitability_score, 2),
                "inputs": {
                    "suitable_rooftop_m2": round(rooftop_m2, 2),
                    "solar_radiation_wm2": round(irradiance_wm2, 2),
                    "panel_efficiency": round(efficiency, 4),
                    "system_loss_ratio": round(loss_ratio, 4),
                },
                "solar": {
                    "suitable_rooftop_m2": round(rooftop_m2, 2),
                    "estimated_capacity_kwp": round(float(estimated_kwp), 2),
                    "annual_generation_mwh": round(float(net_generation_mwh), 2),
                    "annual_co2_offset_tons": round(float(annual_co2_tons), 2),
                },
            }
        )

    df = pd.DataFrame(ranked_items)
    if not df.empty:
        df = df.sort_values(by="suitability_score", ascending=False).reset_index(drop=True)
        sorted_items = df.to_dict(orient="records")
        for idx, entry in enumerate(sorted_items, start=1):
            entry["rank"] = idx
    else:
        sorted_items = []

    return {
        "meta": _build_meta(is_mock=is_mock, source="SampleData"),
        "rankings": sorted_items,
    }


def analyze_environment(records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Bölgesel risk, sağlıklı referans kıyasları ve güneş potansiyeli özetini döndürür."""
    risk_df, is_mock = calculate_eco_risk_dataframe(records)
    solar_result = evaluate_solar_potential(records)

    zones = risk_df.to_dict(orient="records") if not risk_df.empty else []
    avg_risk = round(float(risk_df["eco_risk_score"].mean()), 2) if not risk_df.empty else 0.0

    return {
        "meta": _build_meta(is_mock=is_mock, source="SampleData"),
        "healthy_benchmarks": HEALTHY_BENCHMARKS,
        "summary": {
            "zone_count": len(zones),
            "average_eco_risk_score": avg_risk,
            "highest_risk_zone": zones[0] if zones else None,
        },
        "zones": zones,
        "solar_rankings": solar_result["rankings"],
    }


if __name__ == "__main__":
    output = analyze_environment()
    print("is_mock:", output["meta"]["is_mock"])
    print("Zones:", output["zones"])
    print("Top Solar:", output["solar_rankings"][:1])