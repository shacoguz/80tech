from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from normalizer import HEALTHY_BENCHMARKS, evaluate_metric_health, normalize_records

DEFAULT_SYSTEM_LOSS_RATIO = 0.14  # Sözleşme Bölüm 10.3: ~%14 sistem kaybı
DEFAULT_PANEL_EFFICIENCY = 0.20  # %20 tipik panel verimliliği (varsayım)
DEFAULT_PEAK_SUN_FACTOR = 0.15  # 1000 W/m2 referansına göre kWp ölçek çarpanı
USABLE_ROOF_RATIO = 0.65  # Çatı erişim/gölge payı (varsayım, yalnızca çatı alanı biliniyorsa)
# EcoRisk bileşen ağırlıkları (orijinal algoritma). Eksik bileşenlerde ağırlıklar orantılı normalleştirilir.
RISK_WEIGHTS = {"aqi": 0.35, "pm25": 0.25, "no2": 0.15, "heat": 0.15, "stagnation": 0.10}
MIN_RISK_COVERAGE = 0.5  # mevcut bileşen ağırlığı bunun altındaysa puan üretilmez (None)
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


def _build_meta(is_mock: bool, source: str | None = None) -> dict[str, Any]:
    source = source or ("SampleData" if is_mock else "EcoTwin backend location profile")
    return {
        "source": source,
        "is_mock": is_mock,
        "is_simulated": False,
        "timestamp": _utc_now_iso(),
    }


def _safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        if value is None or (isinstance(value, float) and np.isnan(value)):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _normalize_records(
    records: list[dict[str, Any]] | None,
    use_mock: bool = False,
) -> tuple[list[dict[str, Any]], bool]:
    """Gerçek kayıtlar varsa onları kullanır. MOCK_RECORDS yalnızca use_mock=True ile (test/demo)."""
    if records and len(records) > 0:
        return normalize_records(records), False
    if use_mock:
        return normalize_records(MOCK_RECORDS), True
    return [], False


def compute_eco_risk(aqi: float | None, pm25: float | None, no2: float | None, temp_c: float | None,
                     wind_ms: float | None) -> dict[str, Any]:
    """Orijinal EcoRisk formülü; eksik bileşenler atlanır, kalan ağırlıklar orantılı normalleştirilir."""
    risks: dict[str, float | None] = {
        # Backend AQI = Avrupa AQI (100 = "aşırı kötü" eşiği) -> 100 risk
        "aqi": None if aqi is None else float(np.clip(aqi, 0.0, 100.0)),
        "pm25": None if pm25 is None else float(np.clip((pm25 / 75.0) * 100.0, 0.0, 100.0)),
        "no2": None if no2 is None else float(np.clip((no2 / 100.0) * 100.0, 0.0, 100.0)),
        "heat": None if temp_c is None else float(np.clip(((temp_c - 20.0) / 20.0) * 100.0, 0.0, 100.0)),
        # Düşük rüzgâr hızı kirletici birikimini artırır
        "stagnation": None if wind_ms is None else float(
            np.clip(((5.0 - max(wind_ms, 0.1)) / 5.0) * 100.0, 0.0, 100.0)),
    }
    available = {k: v for k, v in risks.items() if v is not None}
    coverage = sum(RISK_WEIGHTS[k] for k in available)
    missing = [k for k, v in risks.items() if v is None]
    if coverage < MIN_RISK_COVERAGE or not ({"aqi", "pm25"} & set(available)):
        score = None
    else:
        score = float(np.clip(sum(RISK_WEIGHTS[k] * v for k, v in available.items()) / coverage, 0.0, 100.0))
    level = None if score is None else ("high" if score >= 70.0 else "medium" if score >= 40.0 else "low")
    return {
        "eco_risk_score": None if score is None else round(score, 2),
        "risk_level": level,
        "data_coverage": round(coverage, 2),
        "missing_components": missing,
        "components": {k: (None if v is None else round(v, 2)) for k, v in risks.items()},
        "weights": RISK_WEIGHTS,
        "score_type": "heuristic",
        "method": ("Proje kapsamında geliştirilmiş sezgisel değerlendirme (doğrulanmış sağlık/risk modeli değildir). "
                   "Ağırlıklı EcoRisk (Avrupa AQI %35, PM2.5 %25, NO2 %15, sıcaklık %15, rüzgâr durgunluğu %10); eksik "
                   "bileşenler çıkarılıp kalan ağırlıklar normalleştirilir. Kapsam < %50 veya AQI ve PM2.5 "
                   "ikisi de yoksa puan null."),
    }


def calculate_eco_risk_dataframe(
    records: list[dict[str, Any]] | None = None,
    use_mock: bool = False,
) -> tuple[pd.DataFrame, bool]:
    """Her bölge/kayıt için 0-100 aralığında EcoRisk Score hesaplar."""
    raw_records, is_mock = _normalize_records(records, use_mock)
    rows: list[dict[str, Any]] = []

    for item in raw_records:
        loc = item.get("location", {})
        env = item.get("environment", {})
        urb = item.get("urban_and_ecology", {})
        carb = item.get("climate_and_carbon", {})

        aqi = _safe_float(env.get("aqi"))
        pm25 = _safe_float(env.get("pm25"))
        pm10 = _safe_float(env.get("pm10"))
        no2 = _safe_float(env.get("no2"))
        so2 = _safe_float(env.get("so2"))
        o3 = _safe_float(env.get("o3"))
        co = _safe_float(env.get("co"))
        temp_c = _safe_float(env.get("temperature_c"))
        wind_ms = _safe_float(env.get("wind_speed_ms"))
        risk = compute_eco_risk(aqi, pm25, no2, temp_c, wind_ms)
        eco_risk_score = risk["eco_risk_score"]
        risk_level = risk["risk_level"]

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
                "latitude": _safe_float(loc.get("latitude")),
                "longitude": _safe_float(loc.get("longitude")),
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
                "humidity_pct": _safe_float(env.get("humidity_pct")),
                "wind_speed_ms": wind_ms,
                "wind_direction_deg": _safe_float(env.get("wind_direction_deg")),
                "wind_gust_ms": env.get("wind_gust_ms"),
                "prevailing_wind_direction": env.get("prevailing_wind_direction"),
                "solar_radiation_wm2": _safe_float(env.get("solar_radiation_wm2")),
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
                "eco_risk_score": eco_risk_score,
                "eco_risk_data_coverage": risk["data_coverage"],
                "eco_risk_missing_components": risk["missing_components"],
                "eco_risk_components": risk["components"],
                "risk_level": risk_level,
                "health_checks": health_checks,
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(by="eco_risk_score", ascending=False, na_position="last").reset_index(drop=True)
        df = df.astype(object).where(df.notna(), None)  # NaN -> None (JSON'da null)
    return df, is_mock


def evaluate_solar_potential(
    records: list[dict[str, Any]] | None = None,
    panel_efficiency: float = DEFAULT_PANEL_EFFICIENCY,
    system_loss_ratio: float = DEFAULT_SYSTEM_LOSS_RATIO,
    co2_kg_per_kwh: float = DEFAULT_CO2_KG_PER_KWH,
    use_mock: bool = False,
) -> dict[str, Any]:
    """Uzun dönem yıllık ışınıma (PVGIS, kWh/m2) göre güneş enerjisi potansiyeli.

    Panel kurulumu zorunlu değildir: çatı alanı bilinmiyorsa yalnızca m2 başına değerler verilir.
    Sabit güneşlenme saati veya varsayılan çatı alanı kullanılmaz.
    """
    raw_records, is_mock = _normalize_records(records, use_mock)
    loss_ratio = float(np.clip(system_loss_ratio, 0.0, 0.9))
    efficiency = float(np.clip(panel_efficiency, 0.05, 0.45))

    ranked_items: list[dict[str, Any]] = []
    for item in raw_records:
        loc = item.get("location", {})
        env = item.get("environment", {})
        solar_in = item.get("solar", {})

        annual_kwh_m2 = _safe_float(solar_in.get("annual_solar_irradiance"))
        rooftop_m2 = _safe_float(solar_in.get("suitable_rooftop_m2"))
        specific_yield = None if annual_kwh_m2 is None else annual_kwh_m2 * efficiency * (1.0 - loss_ratio)
        suitability = None if annual_kwh_m2 is None else float(
            np.clip((annual_kwh_m2 - 1000.0) / (2000.0 - 1000.0) * 100.0, 0.0, 100.0))

        capacity_kwp = generation_mwh = co2_tons = None
        if rooftop_m2 is not None and rooftop_m2 > 0 and specific_yield is not None:
            used_m2 = rooftop_m2 * USABLE_ROOF_RATIO
            capacity_kwp = used_m2 * efficiency  # 1000 W/m2 STC
            generation_mwh = used_m2 * specific_yield / 1000.0
            co2_tons = generation_mwh * co2_kg_per_kwh

        ranked_items.append(
            {
                "location_id": str(loc.get("id", "unknown-zone")),
                "location_name": str(loc.get("name", "Bilinmeyen Bölge")),
                "suitability_score": None if suitability is None else round(suitability, 2),
                "suitability_basis": "Yıllık yatay ışınım (PVGIS uzun dönem): 1000 kWh/m2 = 0, 2000 kWh/m2 = 100",
                "inputs": {
                    "annual_solar_irradiance_kwh_m2": annual_kwh_m2,
                    "solar_radiation_wm2_now": _safe_float(env.get("solar_radiation_wm2")),
                    "suitable_rooftop_m2": rooftop_m2,
                    "panel_efficiency": round(efficiency, 4),
                    "system_loss_ratio": round(loss_ratio, 4),
                },
                "specific_yield_kwh_per_m2_panel_year": None if specific_yield is None else round(specific_yield, 1),
                "solar": {
                    "suitable_rooftop_m2": rooftop_m2,
                    "estimated_capacity_kwp": None if capacity_kwp is None else round(capacity_kwp, 2),
                    "annual_generation_mwh": None if generation_mwh is None else round(generation_mwh, 2),
                    "annual_co2_offset_tons": None if co2_tons is None else round(co2_tons, 2),
                },
                "note": None if rooftop_m2 else "Çatı alanı bilinmiyor: kurulum kapasitesi hesaplanmadı (panel zorunlu değil).",
            }
        )

    ranked_items.sort(key=lambda e: (e["suitability_score"] is None, -(e["suitability_score"] or 0)))
    for idx, entry in enumerate(ranked_items, start=1):
        entry["rank"] = idx
    return {"meta": _build_meta(is_mock=is_mock), "rankings": ranked_items}


def analyze_environment(records: list[dict[str, Any]] | None = None, use_mock: bool = False,
                        source: str | None = None) -> dict[str, Any]:
    """Bölgesel risk, sağlıklı referans kıyasları ve güneş potansiyeli özetini döndürür.

    records yoksa ve use_mock=False ise örnek veri kullanılmaz: status = insufficient_data.
    """
    risk_df, is_mock = calculate_eco_risk_dataframe(records, use_mock)
    solar_result = evaluate_solar_potential(records, use_mock=use_mock)

    zones = risk_df.to_dict(orient="records") if not risk_df.empty else []
    scores = [z["eco_risk_score"] for z in zones if z.get("eco_risk_score") is not None]
    avg_risk = round(float(np.mean(scores)), 2) if scores else None

    return {
        "meta": _build_meta(is_mock=is_mock, source=source),
        "status": "ok" if zones else "insufficient_data",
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
    output = analyze_environment(use_mock=True)
    print("is_mock:", output["meta"]["is_mock"])
    print("Zones:", output["zones"])
    print("Top Solar:", output["solar_rankings"][:1])