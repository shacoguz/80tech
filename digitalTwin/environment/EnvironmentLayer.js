// Karabük çevresel analiz bölgeleri (/api/environment & /api/air-quality bağlanana kadar)
export const FALLBACK_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T19:30:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-sanayi',
        name: 'Kardemir & Sanayi Kavşağı Bölgesi',
        latitude: 41.1935,
        longitude: 32.6225,
        aqi: 138,
        pm25: 54.2,
        pm10: 91.0,
        no2: 68.4,
        temperature_c: 31.2,
        humidity_pct: 48,
        green_area_pct: 10,
        solar_radiation_wm2: 625,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6160, 41.1885],
            [32.6290, 41.1885],
            [32.6290, 41.1985],
            [32.6160, 41.1985],
            [32.6160, 41.1885],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-merkez',
        name: 'Karabük Merkez & Yenişehir',
        latitude: 41.2055,
        longitude: 32.6335,
        aqi: 86,
        pm25: 29.4,
        pm10: 48.2,
        no2: 39.0,
        temperature_c: 28.6,
        humidity_pct: 53,
        green_area_pct: 26,
        solar_radiation_wm2: 615,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6260, 41.2000],
            [32.6420, 41.2000],
            [32.6420, 41.2105],
            [32.6260, 41.2105],
            [32.6260, 41.2000],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-universite',
        name: 'Karabük Üniversitesi & 100. Yıl',
        latitude: 41.2150,
        longitude: 32.6555,
        aqi: 54,
        pm25: 15.8,
        pm10: 28.5,
        no2: 22.1,
        temperature_c: 26.4,
        humidity_pct: 59,
        green_area_pct: 48,
        solar_radiation_wm2: 610,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6470, 41.2105],
            [32.6640, 41.2105],
            [32.6640, 41.2205],
            [32.6470, 41.2205],
            [32.6470, 41.2105],
          ],
        ],
      },
    },
  ],
};

// Başlangıçta rastgele rüzgâr koridoru yok; kullanıcı çizer veya AI/Backend gönderir
export const FALLBACK_WIND_CORRIDORS_GEOJSON = {
  meta: {
    source: 'UserOrAI',
    is_mock: false,
    is_simulated: true,
    timestamp: '2026-12-12T19:30:00Z',
  },
  type: 'FeatureCollection',
  features: [],
};

export const ENVIRONMENT_LAYER_OPTIONS = [
  { id: 'aqi', label: 'Hava Kirliliği (AQI)' },
  { id: 'temperature_c', label: 'Isı Adası (°C)' },
  { id: 'green_area_pct', label: 'Yeşil Alan (%)' },
  { id: 'solar_radiation_wm2', label: 'Güneş (W/m²)' },
];

export function calculateWindBearingDeg(startCoord, endCoord) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const toDeg = (rad) => (rad * 180) / Math.PI;
  const [lng1, lat1] = startCoord;
  const [lng2, lat2] = endCoord;
  const dLng = toRad(lng2 - lng1);
  const y = Math.sin(dLng) * Math.cos(toRad(lat2));
  const x =
    Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
    Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(dLng);
  return Math.round((toDeg(Math.atan2(y, x)) + 360) % 360);
}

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
        'fill-opacity': 0.25,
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
        'line-width': 4,
        'line-dasharray': [2, 2],
        'line-opacity': 0.95,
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
        'text-font': ['Noto Sans Regular'],
        'text-field': [
          'concat',
          ['to-string', ['get', 'wind_speed_ms']],
          ' m/s (',
          ['to-string', ['get', 'wind_direction_deg']],
          '°)',
        ],
        'text-size': 12,
        'text-offset': [0, -0.9],
      },
      paint: {
        'text-color': '#e0f2fe',
        'text-halo-color': '#0f172a',
        'text-halo-width': 1.5,
      },
    });
  }
}