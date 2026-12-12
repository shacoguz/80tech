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
    source: 'UserCoordinateSelection',
    is_mock: true,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export const FALLBACK_WIND_CORRIDORS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: true,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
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

export function getEnvironmentFillColorExpression() {
  return [
    'interpolate',
    ['linear'],
    ['coalesce', ['get', 'aqi'], 80],
    50,
    '#22c55e',
    95,
    '#eab308',
    130,
    '#f97316',
    160,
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
  // 1. Kompakt Hava Kirliliği Alanı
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
        'fill-color': getEnvironmentFillColorExpression(),
        'fill-opacity': 0.18,
      },
    });
  }

  if (!map.getLayer('ecotwin-zones-outline')) {
    map.addLayer({
      id: 'ecotwin-zones-outline',
      type: 'line',
      source: 'ecotwin-env-zones',
      paint: {
        'line-color': '#f87171',
        'line-width': 1.4,
        'line-dasharray': [2, 2],
        'line-opacity': 0.72,
      },
    });
  }

  if (!map.getSource('ecotwin-pollution-points')) {
    map.addSource('ecotwin-pollution-points', {
      type: 'geojson',
      data: pollutionPointsGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-pollution-points')) {
    map.addLayer({
      id: 'ecotwin-pollution-points',
      type: 'circle',
      source: 'ecotwin-pollution-points',
      paint: {
        'circle-radius': 6,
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
        'circle-stroke-width': 2,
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
          'AQI ',
          ['to-string', ['coalesce', ['get', 'aqi'], 0]],
          ' • PM2.5 ',
          ['to-string', ['coalesce', ['get', 'pm25'], 0]],
        ],
        'text-font': ['Noto Sans Regular'],
        'text-size': 11,
        'text-offset': [0, 1.45],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#fecaca',
        'text-halo-color': 'rgba(2, 6, 23, 0.92)',
        'text-halo-width': 1.5,
      },
    });
  }

  // 2. Windy Tarzı Rüzgâr Akış Hatları + Akan Parçacık İzleri
  if (!map.getSource('ecotwin-wind-corridors')) {
    map.addSource('ecotwin-wind-corridors', {
      type: 'geojson',
      data: windCorridorsGeoJson,
    });
  }

  if (!map.getSource('ecotwin-wind-particles')) {
    map.addSource('ecotwin-wind-particles', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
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
        'line-width': 1.3,
        'line-opacity': 0.28,
      },
    });
  }

  if (!map.getLayer('ecotwin-wind-particles')) {
    map.addLayer({
      id: 'ecotwin-wind-particles',
      type: 'line',
      source: 'ecotwin-wind-particles',
      layout: {
        'line-cap': 'round',
        'line-join': 'round',
      },
      paint: {
        'line-color': '#e0f2fe',
        'line-width': 2.4,
        'line-opacity': 0.92,
      },
    });
  }

  if (!map.getLayer('ecotwin-wind-labels')) {
    map.addLayer({
      id: 'ecotwin-wind-labels',
      type: 'symbol',
      source: 'ecotwin-wind-corridors',
      filter: ['==', ['get', 'is_primary'], true],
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
        'text-size': 11,
        'text-offset': [0, -1.0],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#bae6fd',
        'text-halo-color': 'rgba(2, 6, 23, 0.92)',
        'text-halo-width': 1.5,
      },
    });
  }

  // 3. Güneşin Açısından Yukarıdan Eğimli Vuran Işınlar + Yön Okları + Foton Efekti
  if (!map.getSource('ecotwin-solar-rays')) {
    map.addSource('ecotwin-solar-rays', {
      type: 'geojson',
      data: solarRaysGeoJson,
    });
  }

  if (!map.getSource('ecotwin-solar-particles')) {
    map.addSource('ecotwin-solar-particles', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
    });
  }

  // Geniş altın ışık halesi (güneş hüzmesi)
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
        'line-width': 7.5,
        'line-opacity': 0.2,
      },
    });
  }

  // Ana eğimli güneş ışını çizgisi
  if (!map.getLayer('ecotwin-solar-beams')) {
    map.addLayer({
      id: 'ecotwin-solar-beams',
      type: 'line',
      source: 'ecotwin-solar-rays',
      layout: {
        'line-cap': 'round',
      },
      paint: {
        'line-color': '#facc15',
        'line-width': 1.8,
        'line-opacity': 0.56,
      },
    });
  }

  // Gökyüzünden zemine akan parlak foton dalgası efekti
  if (!map.getLayer('ecotwin-solar-particles')) {
    map.addLayer({
      id: 'ecotwin-solar-particles',
      type: 'line',
      source: 'ecotwin-solar-particles',
      layout: {
        'line-cap': 'round',
      },
      paint: {
        'line-color': '#fef9c3',
        'line-width': 2.9,
        'line-opacity': 0.96,
      },
    });
  }

  // Güneşin açısından zemine doğru inen ufak yön okları
  if (!map.getLayer('ecotwin-solar-arrows')) {
    map.addLayer({
      id: 'ecotwin-solar-arrows',
      type: 'symbol',
      source: 'ecotwin-solar-rays',
      layout: {
        'symbol-placement': 'line',
        'symbol-spacing': 34,
        'text-field': '➤',
        'text-font': ['Noto Sans Regular'],
        'text-size': 10,
        'text-keep-upright': false,
        'text-allow-overlap': true,
        'text-ignore-placement': true,
      },
      paint: {
        'text-color': '#fef08a',
        'text-halo-color': 'rgba(2, 6, 23, 0.88)',
        'text-halo-width': 1.2,
      },
    });
  }

  if (!map.getLayer('ecotwin-solar-labels')) {
    map.addLayer({
      id: 'ecotwin-solar-labels',
      type: 'symbol',
      source: 'ecotwin-solar-rays',
      filter: ['==', ['get', 'is_primary'], true],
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
        'text-size': 11,
        'text-offset': [0, 1.15],
        'text-allow-overlap': true,
      },
      paint: {
        'text-color': '#fef08a',
        'text-halo-color': 'rgba(2, 6, 23, 0.92)',
        'text-halo-width': 1.5,
      },
    });
  }
}

export function setAirPollutionVisibility(map, visible) {
  const vis = visible ? 'visible' : 'none';
  [
    'ecotwin-env-fill',
    'ecotwin-zones-outline',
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
  ['ecotwin-wind-lines', 'ecotwin-wind-particles', 'ecotwin-wind-labels'].forEach(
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
    'ecotwin-solar-beams-glow',
    'ecotwin-solar-beams',
    'ecotwin-solar-particles',
    'ecotwin-solar-arrows',
    'ecotwin-solar-labels',
  ].forEach((layerId) => {
    if (map.getLayer(layerId)) {
      map.setLayoutProperty(layerId, 'visibility', vis);
    }
  });
}