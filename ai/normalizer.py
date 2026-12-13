from __future__ import annotations

from datetime import datetime
from typing import Any


# Gerçek dünyadaki sağlıklı / hedef referans değerler (kıyas ve skorlama için)
HEALTHY_BENCHMARKS: dict[str, dict[str, Any]] = {
    "aqi": {
        "ideal_max": 40.0,
        "good_max": 60.0,
        "unit": "European AQI",
        "averaging": "saatlik model değeri",
        "note": "Avrupa AQI: 0-20 iyi, 20-40 makul, 40-60 orta, 60-80 kötü, 80-100 çok kötü, >100 aşırı kötü.",
    },
    "pm25": {
        "ideal_max": 15.0,
        "good_max": 25.0,
        "unit": "ug/m3",
        "averaging": "24 saat (WHO 2021 kılavuzu 15 ug/m3)",
        "note": "Uzun/kısa vadeli sağlıklı maruziyet için düşük PM2.5 hedefi (0-15 ug/m3 ideal).",
    },
    "pm10": {
        "ideal_max": 45.0,
        "good_max": 50.0,
        "unit": "ug/m3",
        "averaging": "24 saat (WHO 2021 kılavuzu 45 ug/m3)",
        "note": "PM10 için sağlıklı günlük/referans hedef eşiği (0-45 ug/m3).",
    },
    "no2": {
        "ideal_max": 25.0,
        "good_max": 40.0,
        "unit": "ug/m3",
        "averaging": "24 saat (WHO 2021 kılavuzu 25 ug/m3)",
        "note": "Trafik/yanma kaynaklı NO2 için sağlıklı referans eşiği (0-25 ug/m3 ideal).",
    },
    "so2": {
        "ideal_max": 40.0,
        "good_max": 125.0,
        "unit": "ug/m3",
        "averaging": "24 saat (WHO 2021 kılavuzu 40 ug/m3)",
        "note": "Sanayi/kükürt kaynaklı SO2 için sağlıklı referans eşiği (0-40 ug/m3 ideal).",
    },
    "o3": {
        "ideal_max": 100.0,
        "good_max": 120.0,
        "unit": "ug/m3",
        "averaging": "8 saat (WHO 2021 kılavuzu 100 ug/m3)",
        "note": "Yüzey ozonu (O3) için güvenli referans eşiği (0-100 ug/m3).",
    },
    "co": {
        "ideal_max": 4.0,
        "good_max": 10.0,
        "unit": "mg/m3",
        "averaging": "24 saat (WHO 2021 kılavuzu 4 mg/m3)",
        "note": "Karbonmonoksit (CO) için güvenli ortam referans eşiği (0-4 mg/m3 ideal).",
    },
    "dust_density": {
        "ideal_max": 50.0,
        "good_max": 100.0,
        "unit": "ug/m3",
        "note": "Atmosferik toz yoğunluğu için düşük/sağlıklı eşik.",
    },
    "wind_speed_ms": {
        "ideal_min": 2.5,
        "ideal_max": 8.0,
        "unit": "m/s",
        "note": "Kentsel havalanma için sağlıklı rüzgâr bandı (2.5-8.0 m/s; çok durgun veya aşırı hamleli değil).",
    },
    "building_spacing_m": {
        "ideal_min": 12.0,
        "unit": "m",
        "note": "Rüzgâr geçişi ve gün ışığı için sağlıklı bina aralık mesafesi (>= 12 m).",
    },
    "green_area_ratio_pct": {
        "ideal_min": 25.0,
        "unit": "%",
        "note": "Kentsel yeşil alan oranı için sağlıklı hedef (>= %25).",
    },
    "ndvi": {
        "ideal_min": 0.45,
        "unit": "index",
        "note": "Sağlıklı ve yoğun bitki örtüsü için NDVI referansı (>= 0.45).",
    },
    "soil_ph": {
        "ideal_min": 6.0,
        "ideal_max": 7.5,
        "unit": "pH",
        "note": "Çoğu bitki ve tarım/yeşil alan için nötre yakın sağlıklı pH aralığı (6.0-7.5).",
    },
    "soil_moisture_pct": {
        "ideal_min": 25.0,
        "ideal_max": 45.0,
        "unit": "%",
        "note": "Sağlıklı kök bölgesi toprak nemi aralığı (%25-%45).",
    },
}


# Farklı kaynaklardan (TR/EN, düz veya iç içe) gelebilecek anahtar eşleşmeleri
FIELD_ALIASES: dict[str, list[str]] = {
    # Konum ve adres
    "location_id": ["location_id", "id", "zone_id", "station_id"],
    "location_name": ["location_name", "name", "zone_name", "station_name"],
    "latitude": ["latitude", "lat", "enlem"],
    "longitude": ["longitude", "lon", "lng", "boylam"],
    "province": ["province", "city", "il"],
    "district": ["district", "county", "ilce", "ilçe"],
    "neighborhood": ["neighborhood", "neighbourhood", "mahalle"],
    "street": ["street", "road_name", "cadde", "sokak"],
    "address": ["address", "full_address", "acik_adres", "açık_adres"],
    "building_name": ["building_name", "bina_adi", "bina_adı"],
    "altitude_m": ["altitude_m", "elevation_m", "rakim", "rakım"],
    "terrain_slope_deg": ["terrain_slope_deg", "slope_deg", "arazi_egimi", "arazi_eğimi"],
    "terrain_aspect": ["terrain_aspect", "aspect", "baki_yonu", "bakı_yönü"],
    # Rüzgâr
    "wind_speed_ms": ["wind_speed_ms", "wind_speed", "ruzgar_hizi", "rüzgâr_hızı"],
    "wind_direction_deg": ["wind_direction_deg", "wind_dir", "ruzgar_yonu", "rüzgâr_yönü"],
    "wind_gust_ms": ["wind_gust_ms", "gust_ms", "ruzgar_hamlesi", "rüzgâr_hamlesi"],
    "wind_speed_at_height_ms": [
        "wind_speed_at_height_ms",
        "wind_height_profile",
        "farkli_yuksekliklerde_ruzgar",
        "farklı_yüksekliklerdeki_rüzgâr_hızı",
    ],
    "prevailing_wind_direction": [
        "prevailing_wind_direction",
        "dominant_wind_direction",
        "hakim_ruzgar_yonu",
        "hâkim_rüzgâr_yönü",
    ],
    "annual_avg_wind_speed_ms": [
        "annual_avg_wind_speed_ms",
        "yearly_wind_speed_ms",
        "yillik_ortalama_ruzgar_hizi",
        "yıllık_ortalama_rüzgâr_hızı",
    ],
    # Güneş
    "solar_radiation_wm2": ["solar_radiation_wm2", "irradiance_wm2", "gunes_radyasyonu", "güneş_radyasyonu"],
    "direct_solar_irradiance": ["direct_solar_irradiance", "dni", "dogrudan_gunes_isinimi", "doğrudan_güneş_ışınımı"],
    "diffuse_solar_irradiance": ["diffuse_solar_irradiance", "dhi", "daginik_gunes_isinimi", "dağınık_güneş_ışınımı"],
    "sunshine_duration_hours": ["sunshine_duration_hours", "sunshine_hours", "guneslenme_suresi", "güneşlenme_süresi"],
    "sunrise_sunset": ["sunrise_sunset", "sun_times", "gunes_dogus_batis", "güneş_doğuş_batış_saatleri"],
    "sun_azimuth_deg": ["sun_azimuth_deg", "solar_azimuth", "gunesin_yonu", "güneşin_yönü"],
    "sun_elevation_deg": ["sun_elevation_deg", "solar_elevation", "yukseklik_acisi", "yükseklik_açısı"],
    "uv_index": ["uv_index", "uv", "uv_endeksi"],
    "annual_solar_irradiance": ["annual_solar_irradiance", "yillik_gunes_isinimi", "yıllık_güneş_ışınımı"],
    "monthly_solar_irradiance": ["monthly_solar_irradiance", "aylik_gunes_isinimi", "aylık_güneş_ışınımı"],
    "solar_potential_kwh": ["solar_potential_kwh", "gunes_enerjisi_uretim_potansiyeli", "güneş_enerjisi_üretim_potansiyeli"],
    "optimal_tilt_deg": ["optimal_tilt_deg", "panel_tilt_deg", "optimum_panel_egimi", "optimum_güneş_paneli_eğimi"],
    "optimal_orientation": ["optimal_orientation", "panel_orientation", "optimum_panel_yonu", "optimum_güneş_paneli_yönü"],
    # Meteoroloji ve iklim
    "temperature_c": ["temperature_c", "temp_c", "temperature", "sicaklik", "sıcaklık"],
    "feels_like_c": ["feels_like_c", "apparent_temperature", "hissedilen_sicaklik", "hissedilen_sıcaklık"],
    "humidity_pct": ["humidity_pct", "humidity", "nem_orani", "nem_oranı"],
    "precipitation_mm": ["precipitation_mm", "rainfall_mm", "yagis_miktari", "yağış_miktarı"],
    "snowfall_cm": ["snowfall_cm", "snow_cm", "kar_yagisi", "kar_yağışı"],
    "cloud_cover_pct": ["cloud_cover_pct", "clouds_pct", "bulutluluk_orani", "bulutluluk_oranı"],
    "pressure_hpa": ["pressure_hpa", "atmospheric_pressure", "atmosfer_basinci", "atmosfer_basıncı"],
    "dew_point_c": ["dew_point_c", "dew_point", "ciy_noktasi", "çiy_noktası"],
    "temp_min_c": ["temp_min_c", "min_temperature_c", "minimum_sicaklik", "minimum_sıcaklık"],
    "temp_max_c": ["temp_max_c", "max_temperature_c", "maksimum_sicaklik", "maksimum_sıcaklık"],
    "forecast_7d": ["forecast_7d", "weekly_forecast", "7_gunluk_hava_tahmini", "7_günlük_hava_tahmini"],
    "climate_12m": ["climate_12m", "last_12_months_climate", "son_12_aylik_iklim_verileri", "son_12_aylık_iklim_verileri"],
    "climate_5y": ["climate_5y", "last_5_years_climate", "son_5_yillik_iklim_istatistikleri", "son_5_yıllık_iklim_istatistikleri"],
    "monthly_avg_temp": ["monthly_avg_temp", "aylik_sicaklik_ortalamalari", "aylık_sıcaklık_ortalamaları"],
    "annual_avg_temp": ["annual_avg_temp", "yillik_sicaklik_ortalamalari", "yıllık_sıcaklık_ortalamaları"],
    "monthly_precip": ["monthly_precip", "aylik_yagis_miktarlari", "aylık_yağış_miktarları"],
    "annual_precip": ["annual_precip", "yillik_yagis_miktarlari", "yıllık_yağış_miktarları"],
    "annual_avg_humidity": ["annual_avg_humidity", "yillik_ortalama_nem", "yıllık_ortalama_nem"],
    "seasonal_shifts": ["seasonal_shifts", "mevsimsel_iklim_degisimleri", "mevsimsel_iklim_değişimleri"],
    "hottest_coldest_periods": ["hottest_coldest_periods", "en_sicak_ve_en_soguk_donemler", "en_sıcak_ve_en_soğuk_dönemler"],
    # Hava kalitesi
    "aqi": ["aqi", "air_quality_index", "hava_kalitesi_endeksi"],
    "pm25": ["pm25", "pm2_5", "pm_2_5"],
    "pm10": ["pm10", "pm_10"],
    "co": ["co", "carbon_monoxide", "karbonmonoksit"],
    "no2": ["no2", "nitrogen_dioxide", "azot_dioksit"],
    "so2": ["so2", "sulfur_dioxide", "kukurt_dioksit", "kükürt_dioksit"],
    "o3": ["o3", "ozone", "ozon"],
    "dust_density": ["dust_density", "atmospheric_dust", "atmosferik_toz_yogunlugu", "atmosferik_toz_yoğunluğu"],
    "air_stations": ["air_stations", "monitoring_stations", "olcum_istasyonlari", "ölçüm_istasyonları"],
    "air_24h": ["air_24h", "last_24h_pollution", "son_24_saatlik_hava_kirliligi"],
    # Yeşil alan ve bitki örtüsü
    "green_area_locations": ["green_area_locations", "yesil_alan_konumlari", "yeşil_alan_konumları"],
    "green_area_m2": ["green_area_m2", "yesil_alan_yuzolcumu", "yeşil_alan_yüzölçümü"],
    "green_area_ratio_pct": ["green_area_ratio_pct", "green_space_ratio", "yesil_alan_orani", "yeşil_alan_oranı"],
    "parks": ["parks", "parklar"],
    "forests": ["forests", "ormanlik_alanlar", "ormanlık_alanlar"],
    "gardens": ["gardens", "bahceler", "bahçeler"],
    "lawns": ["lawns", "cim_alanlari", "çim_alanları"],
    "tree_count": ["tree_count", "trees", "agac_sayisi", "ağaç_sayısı"],
    "nearest_park_m": ["nearest_park_m", "distance_to_park_m", "en_yakin_parka_uzaklik", "en_yakın_parka_uzaklık"],
    "ndvi": ["ndvi", "vegetation_index", "bitki_ortusu_yogunlugu", "bitki_örtüsü_yoğunluğu"],
    # Bina ve yapılaşma
    "building_coords": ["building_coords", "bina_koordinatlari", "bina_koordinatları"],
    "building_geometry": ["building_geometry", "bina_geometrileri"],
    "building_footprint_m2": ["building_footprint_m2", "bina_taban_alani", "bina_taban_alanı"],
    "building_height_m": ["building_height_m", "bina_yuksekligi", "bina_yüksekliği"],
    "floor_count": ["floor_count", "floors", "bina_kat_sayisi", "bina_kat_sayısı"],
    "building_type": ["building_type", "bina_turu", "bina_türü"],
    "suitable_rooftop_m2": ["suitable_rooftop_m2", "rooftop_area_m2", "cati_alani", "çatı_alanı"],
    "roof_type": ["roof_type", "cati_turu", "çatı_türü"],
    "roof_tilt_orientation": ["roof_tilt_orientation", "cati_yonu_ve_egimi", "çatı_yönü_ve_eğimi"],
    "building_count": ["building_count", "bolgedeki_bina_sayisi", "bölgedeki_bina_sayısı"],
    "building_density": ["building_density", "yapilasma_yogunlugu", "yapılaşma_yoğunluğu"],
    "building_spacing_m": ["building_spacing_m", "distance_between_buildings_m", "binalar_arasi_mesafe", "binalar_arası_mesafe"],
    # Tarım ve toprak
    "farmland_locations": ["farmland_locations", "tarim_arazilerinin_konumu", "tarım_arazilerinin_konumu"],
    "farmland_m2": ["farmland_m2", "tarim_arazilerinin_yuzolcumu", "tarım_arazilerinin_yüzölçümü"],
    "orchards": ["orchards", "meyve_bahceleri", "meyve_bahçeleri"],
    "soil_moisture_pct": ["soil_moisture_pct", "soil_moisture", "toprak_nemi"],
    "soil_temp_c": ["soil_temp_c", "soil_temperature_c", "toprak_sicakligi", "toprak_sıcaklığı"],
    "evapotranspiration": ["evapotranspiration", "et0", "referans_evapotranspirasyon"],
    "crop_water_need": ["crop_water_need", "bitkisel_su_ihtiyaci", "bitkisel_su_ihtiyacı"],
    "frost_risk": ["frost_risk", "don_riski"],
    "soil_type": ["soil_type", "toprak_turu", "toprak_türü"],
    "soil_ph": ["soil_ph", "toprak_ph_degeri", "toprak_ph_değeri"],
    # Yol, trafik, sanayi ve su
    "roads": ["roads", "cadde_ve_yollar"],
    "road_density": ["road_density", "yol_yogunlugu", "yol_yoğunluğu"],
    "industrial_zones": ["industrial_zones", "sanayi_bolgeleri", "sanayi_bölgeleri"],
    "factories": ["factories", "fabrika_konumlari", "fabrika_konumları"],
    "distance_to_industry_m": ["distance_to_industry_m", "sanayi_bolgelerine_uzaklik", "sanayi_bölgelerine_uzaklık"],
    "rivers": ["rivers", "nehirler_ve_akarsular"],
    "water_bodies": ["water_bodies", "goller_ve_su_alanlari", "göller_ve_su_alanları"],
    "traffic_density": ["traffic_density", "canli_trafik_yogunlugu", "canlı_trafik_yoğunluğu"],
    # Karbon ve genel profil
    "grid_carbon_factor": ["grid_carbon_factor", "carbon_intensity", "karbon_emisyon_faktoru", "karbon_emisyon_faktörü"],
    "annual_co2_reduction_tons": ["annual_co2_reduction_tons", "yillik_co2_azaltim_potansiyeli", "yıllık_co2_azaltım_potansiyeli"],
    "solar_co2_reduction_tons": ["solar_co2_reduction_tons", "gunes_ile_onlenen_co2", "güneş_ile_önlenen_cozi"],
    "tree_carbon_capture_tons": ["tree_carbon_capture_tons", "agaclandirma_karbon_tutma", "ağaçlandırmanın_karbon_tutma_potansiyeli"],
    "green_roof_potential": ["green_roof_potential", "yesil_cati_potansiyeli", "yeşil_çatı_potansiyeli"],
    "environmental_profile": ["environmental_profile", "genel_cevresel_profil", "konumun_genel_çevresel_profili"],
}


def _to_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _find_alias_value(data: Any, candidates: list[str]) -> Any:
    """Search flat or nested dicts recursively for the first matching key."""
    candidate_set = {c.lower().strip() for c in candidates}

    def _walk(node: Any) -> tuple[bool, Any]:
        if isinstance(node, dict):
            for k, v in node.items():
                if str(k).lower().strip() in candidate_set and v is not None:
                    return True, v
            for v in node.values():
                if isinstance(v, (dict, list)):
                    found, val = _walk(v)
                    if found:
                        return True, val
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    found, val = _walk(item)
                    if found:
                        return True, val
        return False, None

    _, matched = _walk(data)
    return matched


def evaluate_metric_health(metric_key: str, value: Any) -> dict[str, Any]:
    """Compare a numeric value against HEALTHY_BENCHMARKS and return status + delta."""
    num = _to_float(value)
    bench = HEALTHY_BENCHMARKS.get(metric_key)
    if num is None or not bench:
        return {"value": num, "status": "unknown", "benchmark": bench}

    ideal_min = _to_float(bench.get("ideal_min"))
    ideal_max = _to_float(bench.get("ideal_max"))
    good_max = _to_float(bench.get("good_max"))

    status = "healthy"
    delta_note = "Sağlıklı referans aralıkta."

    if ideal_max is not None and num > ideal_max:
        diff = round(num - ideal_max, 2)
        if good_max is not None and num > good_max:
            status = "critical"
            delta_note = f"İdeal eşik ({ideal_max}) ve kabul edilebilir sınır ({good_max}) üzerinde (+{diff})."
        else:
            status = "elevated"
            delta_note = f"İdeal eşik ({ideal_max}) üzerinde (+{diff})."
    elif ideal_min is not None and num < ideal_min:
        diff = round(ideal_min - num, 2)
        status = "elevated"
        delta_note = f"İdeal minimum ({ideal_min}) altında (-{diff})."

    result = {
        "value": round(num, 3),
        "status": status,
        "delta_note": delta_note,
        "benchmark": bench,
    }
    if bench.get("averaging"):
        result["indicative_only"] = True
        result["comparison_note"] = (
            "Anlık değer, ortalama süresi farklı bir referansla kıyaslandı; gösterge niteliğindedir, "
            "kesin sağlık sınıflandırması değildir.")
    return result


def normalize_record(raw_record: dict[str, Any] | None, index: int = 0) -> dict[str, Any]:
    """Normalize a raw urban-twin dictionary into a consistent nested + flat structure."""
    src = raw_record if isinstance(raw_record, dict) else {}

    extracted: dict[str, Any] = {}
    for canonical_key, aliases in FIELD_ALIASES.items():
        extracted[canonical_key] = _find_alias_value(src, aliases)

    loc_id = extracted["location_id"] or f"zone-{index + 1}"
    loc_name = extracted["location_name"] or f"Bölge {index + 1}"
    # Eksik değerler None kalır: örnek koordinat veya sabit çevresel değer KULLANILMAZ.
    lat = _to_float(extracted["latitude"])
    lon = _to_float(extracted["longitude"])

    aqi_val = _to_float(extracted["aqi"])
    pm25_val = _to_float(extracted["pm25"])
    pm10_val = _to_float(extracted["pm10"])
    no2_val = _to_float(extracted["no2"])
    so2_val = _to_float(extracted["so2"])
    o3_val = _to_float(extracted["o3"])
    co_val = _to_float(extracted["co"])  # mg/m3 (backend µg/m3 değeri adaptörde bir kez dönüştürülür)
    temp_val = _to_float(extracted["temperature_c"])
    hum_val = _to_float(extracted["humidity_pct"])
    wind_val = _to_float(extracted["wind_speed_ms"])
    wind_dir_val = _to_float(extracted["wind_direction_deg"])
    solar_rad_val = _to_float(extracted["solar_radiation_wm2"])  # gece 0.0 gerçek sıfırdır
    rooftop_val = _to_float(extracted["suitable_rooftop_m2"])  # bilinmiyorsa None (varsayılan alan yok)

    health_checks = {
        key: evaluate_metric_health(key, extracted.get(key))
        for key in HEALTHY_BENCHMARKS
    }

    return {
        "location": {
            "id": str(loc_id),
            "name": str(loc_name),
            "latitude": lat,
            "longitude": lon,
            "province": extracted["province"],
            "district": extracted["district"],
            "neighborhood": extracted["neighborhood"],
            "street": extracted["street"],
            "address": extracted["address"],
            "building_name": extracted["building_name"],
            "altitude_m": _to_float(extracted["altitude_m"]),
            "terrain_slope_deg": _to_float(extracted["terrain_slope_deg"]),
            "terrain_aspect": extracted["terrain_aspect"],
        },
        "environment": {
            "aqi": aqi_val,
            "pm25": pm25_val,
            "pm10": pm10_val,
            "co": co_val,
            "no2": no2_val,
            "so2": so2_val,
            "o3": o3_val,
            "dust_density": _to_float(extracted["dust_density"]),
            "temperature_c": temp_val,
            "feels_like_c": _to_float(extracted["feels_like_c"]),
            "humidity_pct": hum_val,
            "precipitation_mm": _to_float(extracted["precipitation_mm"]),
            "snowfall_cm": _to_float(extracted["snowfall_cm"]),
            "cloud_cover_pct": _to_float(extracted["cloud_cover_pct"]),
            "pressure_hpa": _to_float(extracted["pressure_hpa"]),
            "dew_point_c": _to_float(extracted["dew_point_c"]),
            "temp_min_c": _to_float(extracted["temp_min_c"]),
            "temp_max_c": _to_float(extracted["temp_max_c"]),
            "wind_speed_ms": wind_val,
            "wind_direction_deg": wind_dir_val,
            "wind_gust_ms": _to_float(extracted["wind_gust_ms"]),
            "wind_speed_at_height_ms": extracted["wind_speed_at_height_ms"],
            "prevailing_wind_direction": extracted["prevailing_wind_direction"],
            "annual_avg_wind_speed_ms": _to_float(extracted["annual_avg_wind_speed_ms"]),
            "solar_radiation_wm2": solar_rad_val,
            "direct_solar_irradiance": _to_float(extracted["direct_solar_irradiance"]),
            "diffuse_solar_irradiance": _to_float(extracted["diffuse_solar_irradiance"]),
            "sunshine_duration_hours": _to_float(extracted["sunshine_duration_hours"]),
            "sunrise_sunset": extracted["sunrise_sunset"],
            "sun_azimuth_deg": _to_float(extracted["sun_azimuth_deg"]),
            "sun_elevation_deg": _to_float(extracted["sun_elevation_deg"]),
            "uv_index": _to_float(extracted["uv_index"]),
            "traffic_density": _to_float(extracted["traffic_density"]),
            "road_density": _to_float(extracted["road_density"]),
            "distance_to_industry_m": _to_float(extracted["distance_to_industry_m"]),
        },
        "solar": {
            "suitable_rooftop_m2": rooftop_val,
            "annual_solar_irradiance": _to_float(extracted["annual_solar_irradiance"]),
            "monthly_solar_irradiance": extracted["monthly_solar_irradiance"],
            "solar_potential_kwh": _to_float(extracted["solar_potential_kwh"]),
            "optimal_tilt_deg": _to_float(extracted["optimal_tilt_deg"]),
            "optimal_orientation": extracted["optimal_orientation"],
            "green_roof_potential": extracted["green_roof_potential"],
        },
        "urban_and_ecology": {
            "building_count": _to_float(extracted["building_count"]),
            "building_density": _to_float(extracted["building_density"]),
            "building_spacing_m": _to_float(extracted["building_spacing_m"]),
            "building_height_m": _to_float(extracted["building_height_m"]),
            "floor_count": _to_float(extracted["floor_count"]),
            "building_type": extracted["building_type"],
            "building_footprint_m2": _to_float(extracted["building_footprint_m2"]),
            "building_coords": extracted["building_coords"],
            "building_geometry": extracted["building_geometry"],
            "roof_type": extracted["roof_type"],
            "roof_tilt_orientation": extracted["roof_tilt_orientation"],
            "green_area_ratio_pct": _to_float(extracted["green_area_ratio_pct"]),
            "green_area_m2": _to_float(extracted["green_area_m2"]),
            "green_area_locations": extracted["green_area_locations"],
            "parks": extracted["parks"],
            "forests": extracted["forests"],
            "gardens": extracted["gardens"],
            "lawns": extracted["lawns"],
            "tree_count": _to_float(extracted["tree_count"]),
            "nearest_park_m": _to_float(extracted["nearest_park_m"]),
            "ndvi": _to_float(extracted["ndvi"]),
            "farmland_locations": extracted["farmland_locations"],
            "farmland_m2": _to_float(extracted["farmland_m2"]),
            "orchards": extracted["orchards"],
            "soil_moisture_pct": _to_float(extracted["soil_moisture_pct"]),
            "soil_temp_c": _to_float(extracted["soil_temp_c"]),
            "evapotranspiration": _to_float(extracted["evapotranspiration"]),
            "crop_water_need": extracted["crop_water_need"],
            "frost_risk": extracted["frost_risk"],
            "soil_type": extracted["soil_type"],
            "soil_ph": _to_float(extracted["soil_ph"]),
            "roads": extracted["roads"],
            "industrial_zones": extracted["industrial_zones"],
            "factories": extracted["factories"],
            "rivers": extracted["rivers"],
            "water_bodies": extracted["water_bodies"],
            "air_stations": extracted["air_stations"],
            "air_24h": extracted["air_24h"],
        },
        "climate_and_carbon": {
            "forecast_7d": extracted["forecast_7d"],
            "climate_12m": extracted["climate_12m"],
            "climate_5y": extracted["climate_5y"],
            "monthly_avg_temp": extracted["monthly_avg_temp"],
            "annual_avg_temp": _to_float(extracted["annual_avg_temp"]),
            "monthly_precip": extracted["monthly_precip"],
            "annual_precip": _to_float(extracted["annual_precip"]),
            "annual_avg_humidity": _to_float(extracted["annual_avg_humidity"]),
            "seasonal_shifts": extracted["seasonal_shifts"],
            "hottest_coldest_periods": extracted["hottest_coldest_periods"],
            "grid_carbon_factor": _to_float(extracted["grid_carbon_factor"]),
            "annual_co2_reduction_tons": _to_float(extracted["annual_co2_reduction_tons"]),
            "solar_co2_reduction_tons": _to_float(extracted["solar_co2_reduction_tons"]),
            "tree_carbon_capture_tons": _to_float(extracted["tree_carbon_capture_tons"]),
            "environmental_profile": extracted["environmental_profile"],
        },
        "health_checks": health_checks,
    }


def normalize_records(raw_records: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Normalize a list of raw records safely."""
    if not isinstance(raw_records, list) or not raw_records:
        return []
    return [normalize_record(item, idx) for idx, item in enumerate(raw_records)]


def normalize_series(
    raw_series: list[dict[str, Any]] | None,
    value_keys: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Normalize time-series entries to {'timestamp': ..., 'value': float}."""
    if not isinstance(raw_series, list) or not raw_series:
        return []

    keys = [k.lower() for k in (value_keys or ["value", "aqi", "pm25", "no2", "wind_speed_ms", "temperature_c"])]
    out: list[dict[str, Any]] = []

    for idx, row in enumerate(raw_series):
        if not isinstance(row, dict):
            continue
        ts = (
            row.get("timestamp")
            or row.get("datetime")
            or row.get("date")
            or row.get("time")
            or f"step-{idx + 1}"
        )
        if isinstance(ts, datetime):
            ts = ts.isoformat()

        val: float | None = None
        for k, v in row.items():
            if str(k).lower().strip() in keys:
                val = _to_float(v)
                if val is not None:
                    break
        if val is None:
            for v in row.values():
                val = _to_float(v)
                if val is not None:
                    break
        if val is not None:
            out.append({"timestamp": str(ts), "value": val})

    return out


if __name__ == "__main__":
    sample = normalize_record(
        {
            "il": "İstanbul",
            "bina_yuksekligi": 38,
            "binalar_arasi_mesafe": 6,
            "ruzgar_hizi": 1.3,
            "aqi": 148,
            "pm25": 54.0,
            "no2": 72.0,
            "yesil_alan_orani": 11.0,
            "toprak_ph_degeri": 6.8,
        }
    )
    print("Normalized location:", sample["location"]["name"], "| AQI status:", sample["health_checks"]["aqi"]["status"])
    print("Wind status:", sample["health_checks"]["wind_speed_ms"]["status"], "| Green status:", sample["health_checks"]["green_area_ratio_pct"]["status"])