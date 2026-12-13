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
    is_mock: false,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export const FALLBACK_WIND_CORRIDORS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: false,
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
    ['coalesce', ['get', 'aqi'], -1],
    -1,
    '#94a3b8',
    0,
    '#50f0e6',
    20,
    '#50ccaa',
    40,
    '#f0e641',
    60,
    '#ff5050',
    80,
    '#960032',
    100,
    '#7d2181',
  ];
}

export function registerEnvironmentLayers(
  map,
  zonesGeoJson = FALLBACK_ENVIRONMENT_GEOJSON,
  windCorridorsGeoJson = FALLBACK_WIND_CORRIDORS_GEOJSON,
  pollutionPointsGeoJson = FALLBACK_POLLUTION_POINTS_GEOJSON,
  solarRaysGeoJson = FALLBACK_SOLAR_RAYS_GEOJSON
) {
  // 1. Sabit Mesafeli Hava Kirliliği Alanı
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
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 2, 11, 4, 15.6, 6],
        'circle-color': getEnvironmentFillColorExpression(), // Avrupa AQI ölçeği; veri yoksa gri
        'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 4, 0.5, 13, 2],
        'circle-stroke-color': '#ffffff',
      },
    });
  }

  if (!map.getLayer('ecotwin-pollution-labels')) {
    map.addLayer({
      id: 'ecotwin-pollution-labels',
      type: 'symbol',
      source: 'ecotwin-pollution-points',
      minzoom: 12.5,
      layout: {
        'text-field': [
          'concat',
          'AQI ',
          ['to-string', ['coalesce', ['get', 'aqi'], 'veri yok']],
          ' • PM2.5 ',
          ['to-string', ['coalesce', ['get', 'pm25'], 'veri yok']],
          ' (CAMS model, temsili)',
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

  // 2. Windy Tarzı Sabit Koridorlu Rüzgâr Akış Hatları + Akan Parçacık İzleri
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
      minzoom: 12.5,
      filter: ['==', ['get', 'is_primary'], true],
      layout: {
        'symbol-placement': 'line-center',
        'text-field': [
          'concat',
          '➤ ',
          ['to-string', ['get', 'wind_speed_ms']],
          ' m/s (',
          ['to-string', ['get', 'wind_direction_deg']],
          '° yönünden)',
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

  // 3. Gökyüzünden 3D Açıyla Süzülen Sabit Mesafeli Hacimsel Güneş Işınları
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

  if (!map.getSource('ecotwin-solar-3d-halo')) {
    map.addSource('ecotwin-solar-3d-halo', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
    });
  }

  if (!map.getSource('ecotwin-solar-3d-beams')) {
    map.addSource('ecotwin-solar-3d-beams', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
    });
  }

  if (!map.getSource('ecotwin-solar-ground-spots')) {
    map.addSource('ecotwin-solar-ground-spots', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
    });
  }

  // Zeminde sıcak güneş ışık havuzları (uzaklaştırınca küçülür)
  if (!map.getLayer('ecotwin-solar-ground-spots')) {
    map.addLayer({
      id: 'ecotwin-solar-ground-spots',
      type: 'circle',
      source: 'ecotwin-solar-ground-spots',
      paint: {
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          5,
          1,
          11,
          3.5,
          15.6,
          ['case', ['==', ['get', 'is_primary'], true], 10, 6.5],
        ],
        'circle-color': '#fde047',
        'circle-opacity': 0.24,
        'circle-blur': 0.75,
      },
    });
  }

  // Zemin izdüşümü ince ışık çizgisi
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
        'line-width': 1.2,
        'line-opacity': 0.32,
      },
    });
  }

  // Zemin çizgisi üzerinde süzülen ince parıltı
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
        'line-width': 1.8,
        'line-opacity': 0.55,
      },
    });
  }

  // 3D Havada Süzülen Geniş Altın Atmosferik Işık Halesi (fill-extrusion)
  if (!map.getLayer('ecotwin-solar-3d-halo')) {
    map.addLayer({
      id: 'ecotwin-solar-3d-halo',
      type: 'fill-extrusion',
      source: 'ecotwin-solar-3d-halo',
      paint: {
        'fill-extrusion-color': '#f59e0b',
        'fill-extrusion-base': ['coalesce', ['get', 'base_m'], 0],
        'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 40],
        'fill-extrusion-opacity': 0.14,
      },
    });
  }

  // 3D Havada Açıyla İnen İpeksi "Işık Süzmesi" Hüzmeleri (fill-extrusion)
  if (!map.getLayer('ecotwin-solar-3d-beams')) {
    map.addLayer({
      id: 'ecotwin-solar-3d-beams',
      type: 'fill-extrusion',
      source: 'ecotwin-solar-3d-beams',
      paint: {
        'fill-extrusion-color': ['coalesce', ['get', 'beam_color'], 'rgba(254, 240, 138, 0.48)'],
        'fill-extrusion-base': ['coalesce', ['get', 'base_m'], 0],
        'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 40],
        'fill-extrusion-opacity': 0.72,
      },
    });
  }

  // Güneşin açısından zemine doğru inen ufak yön okları
  if (!map.getLayer('ecotwin-solar-arrows')) {
    map.addLayer({
      id: 'ecotwin-solar-arrows',
      type: 'symbol',
      source: 'ecotwin-solar-rays',
      minzoom: 13,
      layout: {
        'symbol-placement': 'line',
        'symbol-spacing': 38,
        'text-field': '➤',
        'text-font': ['Noto Sans Regular'],
        'text-size': 9.5,
        'text-keep-upright': false,
        'text-allow-overlap': true,
        'text-ignore-placement': true,
      },
      paint: {
        'text-color': '#fef08a',
        'text-halo-color': 'rgba(2, 6, 23, 0.85)',
        'text-halo-width': 1.1,
      },
    });
  }

  if (!map.getLayer('ecotwin-solar-labels')) {
    map.addLayer({
      id: 'ecotwin-solar-labels',
      type: 'symbol',
      source: 'ecotwin-solar-rays',
      minzoom: 12.5,
      filter: ['==', ['get', 'is_primary'], true],
      layout: {
        'symbol-placement': 'line-center',
        'text-field': [
          'concat',
          '☀ ',
          ['to-string', ['coalesce', ['get', 'solar_radiation_wm2'], 'veri yok']],
          ' W/m² (anlık GHI)',
        ],
        'text-font': ['Noto Sans Regular'],
        'text-size': 11,
        'text-offset': [0, 1.25],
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

// Backend yeşil alan geometrileri (OSM'de kayıtlı; kayıt eksikliği oranı düşük gösterebilir)
export function registerGreenAreaLayer(map, greenAreasGeoJson = { type: 'FeatureCollection', features: [] }, visible = false) {
  const visibility = visible ? 'visible' : 'none';
  if (!map.getSource('cityco-green-areas')) {
    map.addSource('cityco-green-areas', { type: 'geojson', data: greenAreasGeoJson });
  }
  if (!map.getLayer('cityco-green-areas-fill')) {
    map.addLayer({
      id: 'cityco-green-areas-fill',
      type: 'fill',
      source: 'cityco-green-areas',
      layout: { visibility },
      paint: { 'fill-color': '#22c55e', 'fill-opacity': 0.16 },
    });
  }
  if (!map.getLayer('cityco-green-areas-outline')) {
    map.addLayer({
      id: 'cityco-green-areas-outline',
      type: 'line',
      source: 'cityco-green-areas',
      layout: { visibility },
      paint: { 'line-color': '#4ade80', 'line-width': 1.2, 'line-opacity': 0.55 },
    });
  }
}

// Analiz dairesi (backend bina/gölge/yeşil alan yarıçapı)
export function registerAnalysisAreaLayer(map) {
  if (!map.getSource('cityco-analysis-area')) {
    map.addSource('cityco-analysis-area', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  }
  if (!map.getLayer('cityco-analysis-area-outline')) {
    map.addLayer({
      id: 'cityco-analysis-area-outline',
      type: 'line',
      source: 'cityco-analysis-area',
      paint: { 'line-color': '#e2e8f0', 'line-width': 1.2, 'line-dasharray': [3, 3], 'line-opacity': 0.6 },
    });
  }
}

export function setGreenAreaVisibility(map, visible) {
  const vis = visible ? 'visible' : 'none';
  ['cityco-green-areas-fill', 'cityco-green-areas-outline'].forEach((layerId) => {
    if (map.getLayer(layerId)) map.setLayoutProperty(layerId, 'visibility', vis);
  });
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
    'ecotwin-solar-ground-spots',
    'ecotwin-solar-beams',
    'ecotwin-solar-particles',
    'ecotwin-solar-3d-halo',
    'ecotwin-solar-3d-beams',
    'ecotwin-solar-arrows',
    'ecotwin-solar-labels',
  ].forEach((layerId) => {
    if (map.getLayer(layerId)) {
      map.setLayoutProperty(layerId, 'visibility', vis);
    }
  });
}