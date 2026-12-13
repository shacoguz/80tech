const FALLBACK_ENVIRONMENT_DATA = {
  meta: {
    source: "SampleData",
    is_mock: true,
    is_simulated: false,
    timestamp: "2026-12-13T05:00:00Z"
  },
  location: {
    id: "zone-bati-sanayi",
    name: "Batı Sanayi & E-5 Bağlantısı",
    latitude: 40.9912,
    longitude: 29.0375
  },
  environment: {
    aqi: 142,
    pm25: 54.2,
    pm10: 89.4,
    no2: 68.0,
    temperature_c: 31.1,
    humidity_pct: 52,
    wind_speed_ms: 1.8,
    wind_direction_deg: 50,
    solar_radiation_wm2: 660
  },
  solar: {
    suitable_rooftop_m2: 21400,
    estimated_capacity_kwp: 3210,
    annual_generation_mwh: 4494,
    annual_co2_offset_tons: 1977
  }
};

export const DEMO_ZONES = [
  { id: "zone-bati-sanayi", name: "Batı Sanayi Bölgesi", baseAqi: 148, baseRisk: 81, baseCo2: 185 },
  { id: "zone-sogutlucesme", name: "Söğütlüçeşme Kavşağı", baseAqi: 129, baseRisk: 74, baseCo2: 142 },
  { id: "zone-merkez-carsi", name: "Merkez Çarşı & Meydan", baseAqi: 104, baseRisk: 58, baseCo2: 96 }
];

export const DEFAULT_SUGGESTED_INTENTS = [
  "Yeni ev / konut yapmak",
  "Var olan evi iyileştirmek",
  "Bahçe / dış alan bitkilendirmek",
  "Ev içi / balkon düzenlemek"
];

export function buildFallbackAssistantSession(zone) {
  const activeZone = zone || DEMO_ZONES[0];
  return {
    meta: {
      source: "SampleData",
      is_mock: true,
      is_simulated: false,
      timestamp: new Date().toISOString()
    },
    zone_id: activeZone.id,
    brief_analysis:
      `${activeZone.name} bölgesinde mevcut AQI (${activeZone.baseAqi}) ve kentsel ısı etkisi orta-yüksek seviyededir. ` +
      `Çatı güneş potansiyeli ve yüzey bitkilendirmesi birlikte ele alındığında hem mikro-iklim serinlemesi hem de ` +
      `yıllık karbon azaltımı için güçlü bir iyileştirme alanı bulunmaktadır.`,
    question: "Siz ise bu alanda ne yapmayı düşünüyorsunuz?",
    suggested_intents: [...DEFAULT_SUGGESTED_INTENTS]
  };
}

export function buildFallbackScenarioResponse(prompt, targetZoneId) {
  const zone = DEMO_ZONES.find((z) => z.id === targetZoneId) || DEMO_ZONES[0];
  const cleanPrompt = (prompt || "").trim();

  return {
    meta: {
      source: "SampleData",
      is_mock: true,
      is_simulated: true,
      timestamp: new Date().toISOString()
    },
    chart_payload: {
      short_caption: cleanPrompt
        ? `"${cleanPrompt}" aksiyonu ${zone.name} için uygulandığında hava kirliliği ve risk skoru iyileşir.`
        : `${zone.name} için seçilen müdahale sonrasında çevresel risk skoru düşer ve yıllık karbon kazanımı artar.`,
      kpi_cards: [
        {
          id: "eco_risk",
          label: "Eko-Risk",
          before: zone.baseRisk,
          after: Math.max(18, +(zone.baseRisk - 44.3).toFixed(1)),
          delta: "-44.3",
          unit: "puan"
        },
        {
          id: "aqi",
          label: "AQI",
          before: zone.baseAqi,
          after: Math.max(24, +(zone.baseAqi - 108.1).toFixed(1)),
          delta: "-108.1",
          unit: "AQI"
        },
        {
          id: "annual_co2",
          label: "Yıllık CO₂",
          before: zone.baseCo2,
          after: +(zone.baseCo2 + 119.0).toFixed(1),
          delta: "+119.0 ton",
          unit: "ton/yıl"
        }
      ],
      bar_chart: {
        labels: ["AQI", "PM2.5 (µg/m³)", "NO₂ (µg/m³)", "Isı Etkisi (°C)"],
        before: [zone.baseAqi, 54.2, 68.0, 31.1],
        after: [Math.max(24, +(zone.baseAqi - 108.1).toFixed(1)), 19.4, 27.5, 28.6]
      },
      forecast_comparison: {
        days: ["1. Gün", "2. Gün", "3. Gün", "4. Gün", "5. Gün"],
        baseline: [zone.baseAqi, zone.baseAqi + 4, zone.baseAqi + 7, zone.baseAqi + 5, zone.baseAqi + 9],
        with_intervention: [
          Math.round(zone.baseAqi * 0.78),
          Math.round(zone.baseAqi * 0.56),
          Math.round(zone.baseAqi * 0.41),
          Math.round(zone.baseAqi * 0.32),
          Math.max(24, Math.round(zone.baseAqi - 108.1))
        ]
      }
    },
    highlighted_zone: {
      zone_id: zone.id,
      before_color: "red",
      color_code: "green"
    },
    twin_visual_hints: {
      added_trees: 500,
      solar_buildings: 20,
      traffic_closed: cleanPrompt.toLowerCase().includes("trafik"),
      wind_corridor_status: "improved"
    },
    missing_fields: ["no2_hourly_station_2"]
  };
}

export async function fetchEnvironmentSummary() {
  try {
    const response = await fetch("/api/environment");
    if (!response.ok) {
      return FALLBACK_ENVIRONMENT_DATA;
    }
    const data = await response.json();
    return {
      ...FALLBACK_ENVIRONMENT_DATA,
      ...data,
      meta: {
        ...FALLBACK_ENVIRONMENT_DATA.meta,
        ...(data.meta || {})
      }
    };
  } catch {
    return FALLBACK_ENVIRONMENT_DATA;
  }
}

export async function startAssistantSession(zone) {
  const activeZone = zone || DEMO_ZONES[0];
  try {
    const response = await fetch("/api/v1/ai/assistant/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        zone_id: activeZone.id,
        zone_name: activeZone.name
      })
    });

    if (!response.ok) {
      return buildFallbackAssistantSession(activeZone);
    }

    const data = await response.json();
    const fallback = buildFallbackAssistantSession(activeZone);
    return {
      ...fallback,
      ...data,
      suggested_intents:
        Array.isArray(data?.suggested_intents) && data.suggested_intents.length > 0
          ? data.suggested_intents
          : fallback.suggested_intents
    };
  } catch {
    return buildFallbackAssistantSession(activeZone);
  }
}

export async function postAiScenario({ prompt, targetZoneId }) {
  const payload = {
    prompt,
    ...(targetZoneId ? { target_zone_id: targetZoneId } : {})
  };

  try {
    const response = await fetch("/api/v1/ai/scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      return buildFallbackScenarioResponse(prompt, targetZoneId);
    }

    const data = await response.json();
    if (!data?.chart_payload) {
      return buildFallbackScenarioResponse(prompt, targetZoneId);
    }

    return data;
  } catch {
    return buildFallbackScenarioResponse(prompt, targetZoneId);
  }
}