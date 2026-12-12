export const INTERVENTION_FILTER_OPTIONS = [
  { id: 'all', label: 'Tümü' },
  { id: 'solar_panel', label: 'Güneş Paneli' },
  { id: 'green_roof', label: 'Yeşil Çatı' },
  { id: 'tree_planting', label: 'Ağaçlandırma' },
  { id: 'wind_corridor', label: 'Rüzgâr Koridoru' },
];

export const FALLBACK_INTERVENTIONS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: false,
    is_simulated: true,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export const FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: false,
    is_simulated: true,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export function createFootprintPolygon(centerLng, centerLat, halfWidthDeg = 0.00018, halfHeightDeg = 0.00014) {
  return [
    [
      [Number((centerLng - halfWidthDeg).toFixed(6)), Number((centerLat - halfHeightDeg).toFixed(6))],
      [Number((centerLng + halfWidthDeg).toFixed(6)), Number((centerLat - halfHeightDeg).toFixed(6))],
      [Number((centerLng + halfWidthDeg).toFixed(6)), Number((centerLat + halfHeightDeg).toFixed(6))],
      [Number((centerLng - halfWidthDeg).toFixed(6)), Number((centerLat + halfHeightDeg).toFixed(6))],
      [Number((centerLng - halfWidthDeg).toFixed(6)), Number((centerLat - halfHeightDeg).toFixed(6))],
    ],
  ];
}

export function registerInterventionLayers(
  map,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  isSimulated = false,
  onSelectIntervention
) {
  if (!map.getSource('ecotwin-interventions')) {
    map.addSource('ecotwin-interventions', {
      type: 'geojson',
      data: interventionsGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-interventions-3d')) {
    map.addLayer({
      id: 'ecotwin-interventions-3d',
      type: 'fill-extrusion',
      source: 'ecotwin-interventions',
      layout: {
        visibility: isSimulated ? 'visible' : 'none',
      },
      paint: {
        'fill-extrusion-color': [
          'match',
          ['get', 'intervention_type'],
          'solar_panel',
          '#2563eb',
          'green_roof',
          '#16a34a',
          'tree_planting',
          '#15803d',
          'wind_corridor',
          '#06b6d4',
          '#8b5cf6',
        ],
        'fill-extrusion-base': ['coalesce', ['get', 'base_height_m'], 0],
        'fill-extrusion-height': ['coalesce', ['get', 'top_height_m'], 3],
        'fill-extrusion-opacity': 0.9,
      },
    });
  }

  if (onSelectIntervention) {
    map.on('click', 'ecotwin-interventions-3d', (e) => {
      const feature = e.features?.[0];
      if (!feature) return;
      onSelectIntervention(feature.properties || {});
    });
  }
}

export function updateInterventionLayerState(map, isSimulated, activeType = 'all') {
  if (!map.getLayer('ecotwin-interventions-3d')) return;

  map.setLayoutProperty(
    'ecotwin-interventions-3d',
    'visibility',
    isSimulated ? 'visible' : 'none'
  );

  if (activeType && activeType !== 'all') {
    map.setFilter('ecotwin-interventions-3d', [
      '==',
      ['get', 'intervention_type'],
      activeType,
    ]);
  } else {
    map.setFilter('ecotwin-interventions-3d', null);
  }
}