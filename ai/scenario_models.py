"""CityCo senaryo hesap modelleri: ağaçlandırma, yeşil alan artırma, çatı GES ve PM2.5 kılavuz karşılaştırması.

İlkeler
- Yalnızca kaynağı ve geçerlilik sınırı belgelenmiş, şeffaf modeller kullanılır. Her sonuç "tahmin" olarak
  etiketlenir; varsayımlar (tür, taç çapı, dikim aralığı, kurulu güç...) çıktıda açıkça listelenir.
- Ağaç CO2 tutumu BRÜT ek karbon tutumu tahminidir; net emisyon azaltımı değildir (bakım, sulama, budama,
  ölüm/çürüme emisyonları dahil değildir).
- Ağaç örtüsü OSM yeşil alan oranına doğrudan EKLENMEZ: dikimin mevcut yeşil alanların içinde mi, yoksa
  yeşil olmayan (sert zemin) alanlarda mı yapılacağı bilinmediği için yeşil alan oranı bir ARALIK olarak verilir.
- AQI, PM2.5, NO2, sıcaklık ve EcoRisk için bu konuma uygulanabilir doğrulanmış bir müdahale-etki modeli
  yoktur; bu etkiler sayısal olarak üretilmez, nitel olarak açıklanır. Hesaplanamayan etki sıfır etki değildir.

Kaynaklar (yaklaşık değerler; ayrıntı için orijinal yayınlara bakınız)
- [NOWAK2013] Nowak, D.J., Greenfield, E.J., Hoehn, R.E., Lapoint, E. (2013). Carbon storage and sequestration
  by trees in urban and community areas of the United States. Environmental Pollution 178: 229-236.
  Kentsel ağaç örtüsü başına ortalama brüt tutum ≈ 0,28 kg C / m² taç / yıl (ABD ortalaması; iklime göre değişir).
- [ROMAN2011] Roman, L.A., Scatena, F.N. (2011). Street tree survival rates: Meta-analysis of previous studies
  and application to a field survey in Philadelphia, PA, USA. Urban Forestry & Urban Greening 10: 269-274.
  Kentsel sokak ağaçlarında yıllık ölüm oranı ≈ %3,5-5,1.
- [MCPHERSON2016] McPherson, E.G., van Doorn, N.S., Peper, P.J. (2016). Urban tree database and allometric
  equations. USDA Forest Service Gen. Tech. Rep. PSW-GTR-253. Taç çapı türe ve yaşa göre büyür; burada türe
  özgü denklem yerine orta boy yaprak döken bir ağaç için doğrusal taç çapı büyümesi VARSAYILIR.
- [IEC61724] IEC 61724-1 performans oranı (PR) tanımı: E = P_STC × H / G_STC × PR (G_STC = 1 kW/m²).
  PVGIS varsayılan sistem kaybı %14 ile uyumlu olarak PR = 0,80 kullanılır. Işınım PVGIS 2005-2023 uzun dönem
  YATAY ışınımıdır (eğimli panel için gerçek üretim genellikle daha yüksektir: sonuç muhafazakârdır).
- [ETKB2024] T.C. Enerji ve Tabii Kaynaklar Bakanlığı, Türkiye Ulusal Elektrik Şebekesi Emisyon Faktörü Bilgi
  Formu (ETKB-EVÇED-FRM-039 Rev.03, 2021 hesap yılı): güneş/rüzgâr için birleşik marj 0,6345 t CO2/MWh.
  Yalnızca Türkiye şebekesi için geçerlidir; GES ile ÖNLENEN şebeke emisyonu tahminidir.
- [WHO2021] WHO Global Air Quality Guidelines (2021): PM2.5 24 saatlik kılavuz değeri 15 µg/m³, yıllık 5 µg/m³.
- [JANHALL2015] Janhäll, S. (2015). Review on urban vegetation and particle air pollution - Deposition and
  dispersion. Atmospheric Environment 105: 130-137. Bitki örtüsünün partikül etkisi konuma bağlıdır; dar sokak
  kanyonlarında sık taç havalanmayı azaltıp yerel konsantrasyonu artırabilir.
"""

from __future__ import annotations

import math
from typing import Any

CO2_PER_C = 44.0 / 12.0
DEFAULT_ANALYSIS_RADIUS_M = 300.0

TREE_ASSUMPTIONS: dict[str, Any] = {
    "crown_diameter_at_planting_m": 2.0,
    "crown_diameter_mature_m": 8.0,
    "years_to_mature_crown": 20,
    "planting_spacing_m": 7.0,
    "annual_mortality": 0.04,
    "sequestration_kg_c_per_m2_canopy_year": 0.28,
}
TIMELINE_YEARS = (1, 3, 5, 10, 15, 20)

SOLAR_ASSUMPTIONS: dict[str, Any] = {
    "kwp_per_building": 10.0,
    "module_area_m2_per_kwp": 5.0,
    "performance_ratio": 0.80,
    "grid_emission_factor_kg_per_kwh": 0.6345,
    "annual_degradation": 0.005,
}

GREEN_DEFAULT_BOOST_PCT_POINTS = 5.0
WHO_PM25_24H = 15.0
WHO_PM25_ANNUAL = 5.0

SOURCES: dict[str, str] = {
    "NOWAK2013": "Nowak ve ark. (2013), Environmental Pollution 178:229-236 - kentsel ağaç örtüsü başına brüt karbon tutumu",
    "ROMAN2011": "Roman & Scatena (2011), Urban Forestry & Urban Greening 10:269-274 - sokak ağacı yıllık ölüm oranı",
    "MCPHERSON2016": "McPherson ve ark. (2016), USDA FS PSW-GTR-253 - kentsel ağaç büyüme (allometri) veritabanı",
    "IEC61724": "IEC 61724-1 performans oranı yöntemi; ışınım: PVGIS-SARAH3 2005-2023 uzun dönem ortalaması",
    "ETKB2024": "ETKB Türkiye Ulusal Elektrik Şebekesi Emisyon Faktörü Bilgi Formu (2021 hesap yılı, güneş/rüzgâr birleşik marjı 0,6345 t CO2/MWh)",
    "WHO2021": "WHO Küresel Hava Kalitesi Kılavuzu (2021) - PM2.5 kılavuz değerleri",
    "JANHALL2015": "Janhäll (2015), Atmospheric Environment 105:130-137 - bitki örtüsü ve partikül kirliliği",
}


def _num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def analysis_area_m2(radius_m: float | None) -> float:
    r = _num(radius_m) or DEFAULT_ANALYSIS_RADIUS_M
    return math.pi * r * r


def open_land_estimate_m2(area_m2: float, built_up_pct: float | None, green_m2: float | None) -> float | None:
    """Bina ve kayıtlı yeşil alan dışındaki alanın ÜST SINIRI (yollar, otoparklar, avlular dahil; hepsi dikime uygun değildir)."""
    if built_up_pct is None:
        return None
    free = area_m2 * (1.0 - max(0.0, min(100.0, built_up_pct)) / 100.0) - (green_m2 or 0.0)
    return max(0.0, free)


# --------------------------------------------------------------------------- trees


def _crown_diameter(year: float, a: dict[str, Any]) -> float:
    d0, dm, n = a["crown_diameter_at_planting_m"], a["crown_diameter_mature_m"], a["years_to_mature_crown"]
    return d0 + (dm - d0) * min(1.0, max(0.0, year) / n)


def tree_model(count: int, *, radius_m: float | None, built_up_pct: float | None, green_m2: float | None,
               green_pct: float | None, wind_ms: float | None, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    a = {**TREE_ASSUMPTIONS, **{k: v for k, v in (overrides or {}).items() if v is not None}}
    n = max(0, int(count))
    area = analysis_area_m2(radius_m)
    seq_co2_per_m2 = a["sequestration_kg_c_per_m2_canopy_year"] * CO2_PER_C  # kg CO2 / m² taç / yıl

    def at_year(t: int) -> dict[str, float]:
        survivors = n * (1.0 - a["annual_mortality"]) ** t
        canopy = survivors * math.pi * _crown_diameter(t, a) ** 2 / 4.0
        return {"year": t, "surviving_trees": round(survivors), "canopy_m2": round(canopy),
                "annual_co2_t": round(canopy * seq_co2_per_m2 / 1000.0, 2)}

    timeline = [at_year(t) for t in TIMELINE_YEARS]
    cumulative = round(sum(at_year(t)["annual_co2_t"] for t in range(1, a["years_to_mature_crown"] + 1)), 1)
    planting_area = n * a["planting_spacing_m"] ** 2
    open_land = open_land_estimate_m2(area, built_up_pct, green_m2)
    mature = timeline[-1]
    green_range = None
    if green_pct is not None:
        upper = green_pct + mature["canopy_m2"] / area * 100.0
        if open_land is not None:
            upper = min(upper, green_pct + open_land / area * 100.0)
        green_range = [round(green_pct, 2), round(min(100.0, upper), 2)]

    notes = []
    if open_land is not None and planting_area > open_land:
        notes.append("Gerekli dikim alanı, analiz alanındaki bina ve kayıtlı yeşil alan dışı alanın üst sınırını aşıyor; "
                     "dikim daha geniş bir alana yayılmalı veya ağaç sayısı azaltılmalıdır.")
    if wind_ms is not None and wind_ms < 2.0:
        notes.append("Rüzgâr şu an zayıf; dar sokaklarda sık ve alçak taçlı ağaçlar havalanmayı azaltabilir "
                     "(Janhäll 2015). Açık taçlı türler ve aralıklı dikim tercih edilmelidir.")

    return {
        "count": n,
        "assumptions": a,
        "first_year_annual_co2_t": timeline[0]["annual_co2_t"],
        "mature_annual_co2_t": mature["annual_co2_t"],
        "cumulative_co2_20y_t": cumulative,
        "planting_area_m2": round(planting_area),
        "planting_area_share_pct": round(planting_area / area * 100.0, 1),
        "open_land_upper_m2": None if open_land is None else round(open_land),
        "planting_share_of_open_land_pct": None if not open_land else round(planting_area / open_land * 100.0, 1),
        "canopy_year1_m2": timeline[0]["canopy_m2"],
        "canopy_mature_m2": mature["canopy_m2"],
        "midday_shade_mature_m2": mature["canopy_m2"],
        "green_ratio_range_pct": green_range,
        "analysis_area_m2": round(area),
        "timeline": timeline,
        "notes": notes,
        "sources": ["NOWAK2013", "ROMAN2011", "MCPHERSON2016", "JANHALL2015"],
    }


# --------------------------------------------------------------------------- solar


def solar_model(buildings: int, *, annual_ghi_kwh_m2: float | None, building_count: float | None,
                overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    a = {**SOLAR_ASSUMPTIONS, **{k: v for k, v in (overrides or {}).items() if v is not None}}
    n = max(0, int(buildings))
    kwp = n * a["kwp_per_building"]
    out: dict[str, Any] = {
        "buildings": n, "assumptions": a, "installed_kwp": round(kwp, 1),
        "panel_area_m2": round(kwp * a["module_area_m2_per_kwp"]),
        "annual_ghi_kwh_m2": annual_ghi_kwh_m2,
        "share_of_buildings_pct": None if not building_count else round(min(100.0, n / building_count * 100.0), 1),
        "annual_energy_kwh": None, "specific_yield_kwh_per_kwp": None, "annual_co2_avoided_t": None,
        "energy_25y_mwh": None, "notes": [], "sources": ["IEC61724", "ETKB2024"],
    }
    if building_count is not None and n > building_count:
        out["notes"].append(f"İstenen bina sayısı ({n}), analiz alanındaki OSM bina sayısından ({building_count:.0f}) fazla.")
    if annual_ghi_kwh_m2 is None:
        out["notes"].append("PVGIS uzun dönem ışınım verisi alınamadı; enerji üretimi hesaplanmadı.")
        return out
    specific = annual_ghi_kwh_m2 * a["performance_ratio"]  # kWh/kWp/yıl (G_STC = 1 kW/m²)
    energy = kwp * specific
    deg = a["annual_degradation"]
    out.update(
        specific_yield_kwh_per_kwp=round(specific),
        annual_energy_kwh=round(energy),
        annual_co2_avoided_t=round(energy * a["grid_emission_factor_kg_per_kwh"] / 1000.0, 2),
        energy_25y_mwh=round(sum(energy * (1 - deg) ** y for y in range(25)) / 1000.0, 1),
    )
    return out


# --------------------------------------------------------------------------- green area


def green_area_model(boost_pct_points: float | None, *, radius_m: float | None, green_pct: float | None,
                     built_up_pct: float | None, green_m2: float | None) -> dict[str, Any]:
    assumed = boost_pct_points is None or boost_pct_points <= 0
    boost = GREEN_DEFAULT_BOOST_PCT_POINTS if assumed else float(boost_pct_points)
    area = analysis_area_m2(radius_m)
    added = boost / 100.0 * area
    open_land = open_land_estimate_m2(area, built_up_pct, green_m2)
    after = None if green_pct is None else round(min(100.0, green_pct + boost), 2)
    notes = []
    if assumed:
        notes.append(f"Artış miktarı belirtilmediği için örnek olarak +{boost:g} yüzde puanı varsayıldı.")
    if open_land is not None and added > open_land:
        notes.append("Eklenmek istenen yeşil alan, bina ve mevcut yeşil alan dışındaki alanın üst sınırını aşıyor.")
    return {
        "boost_pct_points": boost, "boost_is_assumed": assumed, "added_area_m2": round(added),
        "green_ratio_before_pct": green_pct, "green_ratio_after_pct": after,
        "open_land_upper_m2": None if open_land is None else round(open_land),
        "share_of_open_land_pct": None if not open_land else round(added / open_land * 100.0, 1),
        "tree_cover_upper_co2_t": round(added * TREE_ASSUMPTIONS["sequestration_kg_c_per_m2_canopy_year"] * CO2_PER_C / 1000.0, 1),
        "analysis_area_m2": round(area), "notes": notes, "sources": ["NOWAK2013"],
    }


def pm25_guideline(before: float | None, after: float | None) -> dict[str, Any] | None:
    if before is None or after is None:
        return None
    return {"who_24h": WHO_PM25_24H, "who_annual": WHO_PM25_ANNUAL,
            "before_ratio": round(before / WHO_PM25_24H, 2), "after_ratio": round(after / WHO_PM25_24H, 2),
            "sources": ["WHO2021"]}
