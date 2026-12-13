const FALLBACK_ENVIRONMENT_DATA = {
  meta: {
    source: "SampleData",
    is_mock: true,
    is_simulated: false,
    timestamp: "2026-12-12T16:50:00Z"
  },
  location: {
    id: "zone-sogutlucesme",
    name: "Söğütlüçeşme Kavşak & E-5 Bağlantısı",
    latitude: 40.9912,
    longitude: 29.0375
  },
  environment: {
    aqi: 129,
    pm25: 49.8,
    pm10: 84.5,
    no2: 64.1,
    temperature_c: 30.4,
    humidity_pct: 54,
    wind_speed_ms: 1.9,
    wind_direction_deg: 50,
    solar_radiation_wm2: 650
  },
  solar: {
    suitable_rooftop_m2: 18500,
    estimated_capacity_kwp: 2775,
    annual_generation_mwh: 3885,
    annual_co2_offset_tons: 1710
  }
};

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