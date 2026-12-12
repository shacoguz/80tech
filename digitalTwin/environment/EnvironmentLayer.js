import {
  FALLBACK_POLLUTION_POINTS_GEOJSON,
  FALLBACK_SOLAR_RAYS_GEOJSON,
} from './ExternalDataAdapter';

export const ENVIRONMENT_LAYER_OPTIONS = [
  { id: 'aqi', label: 'Hava Kirliliği (AQI)' },
  { id: 'solar_radiation_wm2', label: 'Güneş Işıkları (W/m²)' },
];

export const FALLBACK_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T21:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-universite',
        name: 'Karabük Üniversitesi ve 100. Yıl Bölgesi',
        aqi: 74,
        pm25: 22.4,
        temperature_c: 23.4,
        green_area_pct: 34,
        solar_radiation_wm2: 815,
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6475, 41.2095],
            [32.6605, 41.2095],
            [32.6605, 41.2180],
            [32.6475, 41.2180],
            [32.6475, 41.2095],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-merkez',
        name: 'Yenişehir ve Karabük Merkez',
        aqi: 118,
        pm25: 43.2,
        temperature_c: 26.8,
        green_area_pct: 18,
        solar_radiation_wm2: 785,
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6265, 41.2015],
            [32.6425, 41.2015],
            [32.6425, 41.2105],
            [32.6265, 41.2105],
            [32.6265, 41.2015],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-sanayi',
        name: 'Kardemir ve Sanayi Koridoru',
        aqi: 156,
        pm25: 64.5,
        temperature_c: 29.1,
        green_area_pct: 11,
        solar_radiation_wm2: 760,
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6135, 41.1885],
            [32.6315, 41.1885],
            [32.6315, 41.1985],
            [32.6135, 41.1985],
            [32.6135, 41.1885],
          ],
        ],
      },
    },
  ],
};

export const FALLBACK_WIND_CORRIDORS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T21:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'wind-corridor-01',
        name: 'Araç Çayı Kuzeydoğu Rüzgâr Akışı',
        wind_speed_ms: 3.4,
        wind_direction_deg: 42,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6240, 41.2145],
          [32.6365, 41.2055],
          [32.6485, 41.1975],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'wind-corridor-02',
        name: 'KBÜ Kampüs Vadi Hava Akımı',
        wind_speed_ms: 2.9,
        wind_direction_deg: 55,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6460, 41.2175],
          [32.6545, 41.2125],
          [32.6620, 41.2080],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'wind-corridor-03',
        name: 'Sanayi Havzası Tahliye Koridoru',
        wind_speed_ms: 2.2,
        wind_direction_deg: 35,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6140, 41.1980],
          [32.6235, 41.1920],
          [32.6320, 41.1875],
        ],
      },
    },
  ],
};

export function calculateWindBearingDeg(startCoord, endCoord) {
  const [lng1, lat1] = startCoord;
  const [lng2, lat2] = endCoord;
  const dLng = ((lng2 - lng1) * Math.PI) / 180;
  const rLat1 = (lat1 * Math.PI) / 180;
  const rLat2 = (lat2 * Math.PI) / 180;
  const y = Math.sin(dLng) * Math.cos(rLat2);
  const x =
    Math.cos(rLat1) * Math.sin(rLat2) -
    Math.sin(rLat1) * Math.cos(rLat2) * Math.cos(dLng);
  const brng = (Math.atan2(y, x) * 180) / Math.PI;
  return Math.round((brng + 360) % 360);
}

export function getEnvironmentFillColorExpression(metric = 'aqi') {
  if (metric === 'solar_radiation_wm2') {
    return [
      'interpolate',
      ['linear'],
      ['coalesce', ['get', 'solar_radiation_wm2'], 760],
      650,
      '#fde047',
      780,
      '#f59e0b',
      850,
      '#ea580c',
    ];
  }

  return [
    'interpolate',
    ['linear'],
    ['coalesce', ['get', 'aqi'], 80],
    50,
    '#22c55e',
    100,
    '#eab308',
    140,
    '#f97316',
    170,
    '#ef4444',
  ];
}

export function registerEnvironmentLayers(
  map,
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  pollutionPointsGeoJson = FALLBACK_POLLUTION_POINTS_GEOJSON,
  solarRaysGeoJson = FALLBACK_SOLAR_RAYS_GEOJSON
) {
  // 1. Hava Kirliliği Bölge Katmanı
  if (!map.getSource('ecotwin-env-zones')) {
    map.addSource('ecotwin-env-zones', {
      type: 'geojson',
      data: zonesGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-env-fill')) {
    map.addLayer({
      id: 'ecotwin-env-fill',
      type: 'fill',
      source: 'ecotwin-env-zones',
      paint: {
        'fill-color': getEnvironmentFillColorExpression('aqi'),
        'fill-opacity': 0.22,
      },
    });
  }

  if (!map.getLayer('ecotwin-zones-outline')) {
    map.addLayer({
      id: 'ecotwin-zones-outline',
      type: 'line',
      source: 'ecotwin-env-zones',
      paint: {
        'line-color': '#ef4444',
        'line-width': 2,
        'line-opacity': 0.75,
      },
    });
  }

  // 2. Hava Kirliliği Sensör / İstasyon Noktaları (Dış Sitelerden Çekilen AQI & PM2.5)
  if (!map.getSource('ecotwin-pollution-points')) {
    map.addSource('ecotwin-pollution-points', {
      type: 'geojson',
      data: pollutionPointsGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-pollution-points-glow')) {
    map.addLayer({
      id: 'ecotwin-pollution-points-glow',
      type: 'circle',
      source: 'ecotwin-pollution-points',
      paint: {
        'circle-radius': 22,
        'circle-color': [
          'interpolate',
          ['linear'],
          ['coalesce', ['get', 'aqi'], 90],
          50,
          '#22c55e',
          110,
          '#f59e0b',
          150,
          '#ef4444',
        ],
        'circle-opacity': 0.28,
      },
    });
  }

  if (!map.getLayer('ecotwin-pollution-points')) {
    map.addLayer({
      id: 'ecotwin-pollution-points',
      type: 'circle',
      source: 'ecotwin-pollution-points',
      paint: {
        'circle-radius': 9,
        'circle-color': [
          'interpolate',
          ['linear'],
          ['coalesce', ['get', 'aqi'], 90],
          50,
          '#16a34a',
          110,
          '#d97706',
          150,
          '#dc2626',
        ],
        'circle-stroke-width': 2.5,
        'circle-stroke-color': '#ffffff',
      },
    });
  }

  if (!map.getLayer('ecotwin-pollution-labels')) {
    map.addLayer({
      id: 'ecotwin-pollution-labels',
      type: 'symbol',
      source: 'ecotwin-pollution-points',
      layout: {
        'text-field': [
          'concat',
          'AQI: ',
          ['to-string', ['coalesce', ['get', 'aqi'], 0]],
          ' • PM2.5: ',
          ['to-string', ['coalesce', ['get', 'pm25'], 0]],
          ' µg/m³',
        ],
        'text-font': ['Noto Sans Regular'],
        'text-size': 11.5,
        'text-offset': [0, 1.5],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#fecaca',
        'text-halo-color': 'rgba(2, 6, 23, 0.94)',
        'text-halo-width': 1.6,
      },
    });
  }

  // 3. Rüzgâr Akışı Koridorları (Animasyonlu Akış Şeritleri + Hız Etiketleri)
  if (!map.getSource('ecotwin-wind-corridors')) {
    map.addSource('ecotwin-wind-corridors', {
      type: 'geojson',
      data: windCorridorsGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-wind-glow')) {
    map.addLayer({
      id: 'ecotwin-wind-glow',
      type: 'line',
      source: 'ecotwin-wind-corridors',
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#0284c7',
        'line-width': 9,
        'line-opacity': 0.28,
      },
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
        'line-dasharray': [0, 2, 3, 1],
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
          '➤ ',
          ['to-string', ['coalesce', ['get', 'wind_speed_ms'], 2.5]],
          ' m/s (',
          ['to-string', ['coalesce', ['get', 'wind_direction_deg'], 45]],
          '°)',
        ],
        'text-font': ['Noto Sans Regular'],
        'text-size': 12,
        'text-offset': [0, -0.9],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#bae6fd',
        'text-halo-color': 'rgba(2, 6, 23, 0.94)',
        'text-halo-width': 1.6,
      },
    });
  }

  // 4. Güneş Işıkları ve Solar Radyasyon Demetleri
  if (!map.getLayer('ecotwin-solar-fill')) {
    map.addLayer({
      id: 'ecotwin-solar-fill',
      type: 'fill',
      source: 'ecotwin-env-zones',
      paint: {
        'fill-color': getEnvironmentFillColorExpression('solar_radiation_wm2'),
        'fill-opacity': 0.14,
      },
    });
  }

  if (!map.getSource('ecotwin-solar-rays')) {
    map.addSource('ecotwin-solar-rays', {
      type: 'geojson',
      data: solarRaysGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-solar-beams-glow')) {
    map.addLayer({
      id: 'ecotwin-solar-beams-glow',
      type: 'line',
      source: 'ecotwin-solar-rays',
      layout: {
        'line-cap': 'round',
      },
      paint: {
        'line-color': '#f59e0b',
        'line-width': 12,
        'line-opacity': 0.26,
      },
    });
  }

  if (!map.getLayer('ecotwin-solar-beams')) {
    map.addLayer({
      id: 'ecotwin-solar-beams',
      type: 'line',
      source: 'ecotwin-solar-rays',
      layout: {
        'line-cap': 'round',
      },
      paint: {
        'line-color': '#fde047',
        'line-width': 3,
        'line-dasharray': [4, 1.5],
      },
    });
  }

  if (!map.getLayer('ecotwin-solar-labels')) {
    map.addLayer({
      id: 'ecotwin-solar-labels',
      type: 'symbol',
      source: 'ecotwin-solar-rays',
      layout: {
        'symbol-placement': 'line-center',
        'text-field': [
          'concat',
          '☀ ',
          ['to-string', ['coalesce', ['get', 'solar_radiation_wm2'], 780]],
          ' W/m² • UV ',
          ['to-string', ['coalesce', ['get', 'uv_index'], 6]],
        ],
        'text-font': ['Noto Sans Regular'],
        'text-size': 12,
        'text-offset': [0, 0.9],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#fef08a',
        'text-halo-color': 'rgba(2, 6, 23, 0.95)',
        'text-halo-width': 1.6,
      },
    });
  }
}

export function setAirPollutionVisibility(map, visible) {
  const vis = visible ? 'visible' : 'none';
  [
    'ecotwin-env-fill',
    'ecotwin-zones-outline',
    'ecotwin-pollution-points-glow',
    'ecotwin-pollution-points',
    'ecotwin-pollution-labels',
  ].forEach((layerId) => {
    if (map.getLayer(layerId)) {
      map.setLayoutProperty(layerId, 'visibility', vis);
    }
  });
}

export function setWindFlowVisibility(map, visible) {
  const vis = visible ? 'visible' : 'none';
  ['ecotwin-wind-glow', 'ecotwin-wind-lines', 'ecotwin-wind-labels'].forEach(
    (layerId) => {
      if (map.getLayer(layerId)) {
        map.setLayoutProperty(layerId, 'visibility', vis);
      }
    }
  );
}

export function setSolarRaysVisibility(map, visible) {
  const vis = visible ? 'visible' : 'none';
  [
    'ecotwin-solar-fill',
    'ecotwin-solar-beams-glow',
    'ecotwin-solar-beams',
    'ecotwin-solar-labels',
  ].forEach((layerId) => {
    if (map.getLayer(layerId)) {
      map.setLayoutProperty(layerId, 'visibility', vis);
    }
  });
}