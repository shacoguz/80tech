// Sözleşme Bölüm 5.1 & 5.2 uyumlu çevrimdışı yedek çevresel veri (/api/environment & /api/air-quality bağlanana kadar)
export const FALLBACK_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T17:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-sogutlucesme',
        name: 'Söğütlüçeşme Kavşak & E-5 Bağlantısı',
        latitude: 40.9912,
        longitude: 29.0375,
        aqi: 129,
        pm25: 49.8,
        pm10: 84.5,
        no2: 64.1,
        temperature_c: 30.4,
        humidity_pct: 54,
        green_area_pct: 12,
        solar_radiation_wm2: 650,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0355, 40.9898],
            [29.0395, 40.9898],
            [29.0395, 40.9926],
            [29.0355, 40.9926],
            [29.0355, 40.9898],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'zone-yogurtcu-parki',
        name: 'Yoğurtçu Parkı & Kurbağalıdere Hattı',
        latitude: 40.9875,
        longitude: 29.0345,
        aqi: 62,
        pm25: 18.4,
        pm10: 34.0,
        no2: 26.5,
        temperature_c: 26.8,
        humidity_pct: 61,
        green_area_pct: 58,
        solar_radiation_wm2: 640,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0325, 40.9862],
            [29.0365, 40.9862],
            [29.0365, 40.9888],
            [29.0325, 40.9888],
            [29.0325, 40.9862],
          ],
        ],
      },
    },
  ],
};

// Rüzgâr koridoru yedek vektör verisi
export const FALLBACK_WIND_CORRIDORS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T17:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'wind-corridor-01',
        name: 'Kurbağalıdere - E-5 Hava Akım Koridoru',
        wind_speed_ms: 1.9,
        wind_direction_deg: 50,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [29.0330, 40.9868],
          [29.0355, 40.9892],
          [29.0388, 40.9921],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'wind-corridor-02',
        name: 'Hasanpaşa Kuzeydoğu Esinti Hattı',
        wind_speed_ms: 2.4,
        wind_direction_deg: 45,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [29.0392, 40.9924],
          [29.0372, 40.9906],
          [29.0348, 40.9885],
        ],
      },
    },
  ],
};

export const ENVIRONMENT_LAYER_OPTIONS = [
  { id: 'aqi', label: 'Hava Kirliliği (AQI)' },
  { id: 'temperature_c', label: 'Isı Adası (°C)' },
  { id: 'green_area_pct', label: 'Yeşil Alan (%)' },
  { id: 'solar_radiation_wm2', label: 'Güneş (W/m²)' },
];

export function getEnvironmentFillColorExpression(metric = 'aqi') {
  switch (metric) {
    case 'temperature_c':
      return [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'temperature_c'], 25],
        24, '#38bdf8',
        27, '#facc15',
        30, '#ef4444',
      ];
    case 'green_area_pct':
      return [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'green_area_pct'], 20],
        10, '#f97316',
        30, '#84cc16',
        55, '#16a34a',
      ];
    case 'solar_radiation_wm2':
      return [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'solar_radiation_wm2'], 500],
        400, '#64748b',
        550, '#eab308',
        650, '#f59e0b',
      ];
    case 'aqi':
    default:
      return [
        'interpolate',
        ['linear'],
        ['coalesce', ['get', 'aqi'], 50],
        50, '#22c55e',
        100, '#f59e0b',
        150, '#dc2626',
      ];
  }
}

export function registerEnvironmentLayers(
  map,
  envGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  windGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  activeMetric = 'aqi'
) {
  if (!map.getSource('ecotwin-env-zones')) {
    map.addSource('ecotwin-env-zones', {
      type: 'geojson',
      data: envGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-env-fill')) {
    map.addLayer({
      id: 'ecotwin-env-fill',
      type: 'fill',
      source: 'ecotwin-env-zones',
      paint: {
        'fill-color': getEnvironmentFillColorExpression(activeMetric),
        'fill-opacity': 0.28,
      },
    });
  }

  if (!map.getSource('ecotwin-wind-corridors')) {
    map.addSource('ecotwin-wind-corridors', {
      type: 'geojson',
      data: windGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-wind-lines')) {
    map.addLayer({
      id: 'ecotwin-wind-lines',
      type: 'line',
      source: 'ecotwin-wind-corridors',
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#38bdf8',
        'line-width': 3.5,
        'line-dasharray': [2, 2],
        'line-opacity': 0.85,
      },
    });
  }

  if (!map.getLayer('ecotwin-wind-labels')) {
    map.addLayer({
      id: 'ecotwin-wind-labels',
      type: 'symbol',
      source: 'ecotwin-wind-corridors',
      layout: {
        'symbol-placement': 'line-center',
        'text-field': [
          'concat',
          ['to-string', ['get', 'wind_speed_ms']],
          ' m/s (',
          ['to-string', ['get', 'wind_direction_deg']],
          '°)',
        ],
        'text-size': 11,
        'text-offset': [0, -0.8],
      },
      paint: {
        'text-color': '#e0f2fe',
        'text-halo-color': '#0f172a',
        'text-halo-width': 1.5,
      },
    });
  }
}