// Başlangıçta rastgele müdahale yok; kullanıcı haritadan yerleştirir veya AI (POST /api/simulate) üretir
export const FALLBACK_INTERVENTIONS_GEOJSON = {
  meta: {
    source: 'UserOrAI',
    is_mock: false,
    is_simulated: true,
    timestamp: '2026-12-12T19:00:00Z',
  },
  type: 'FeatureCollection',
  features: [],
};

// Karabük simülasyon sonrası (Simulated) iyileşme projeksiyonu
export const FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: true,
    timestamp: '2026-12-12T19:00:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-karabuk-sanayi',
        name: 'Kardemir & Sanayi Kavşağı Bölgesi (Simüle)',
        latitude: 41.1935,
        longitude: 32.6225,
        aqi: 94,
        pm25: 34.5,
        pm10: 58.0,
        no2: 43.2,
        temperature_c: 28.7,
        humidity_pct: 53,
        green_area_pct: 28,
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
        name: 'Karabük Merkez & Yenişehir (Simüle)',
        latitude: 41.2055,
        longitude: 32.6335,
        aqi: 61,
        pm25: 19.8,
        pm10: 33.4,
        no2: 26.0,
        temperature_c: 26.9,
        humidity_pct: 57,
        green_area_pct: 41,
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
        name: 'Karabük Üniversitesi & 100. Yıl (Simüle)',
        latitude: 41.2150,
        longitude: 32.6555,
        aqi: 42,
        pm25: 12.1,
        pm10: 21.0,
        no2: 16.5,
        temperature_c: 25.3,
        humidity_pct: 62,
        green_area_pct: 58,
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

export const INTERVENTION_FILTER_OPTIONS = [
  { id: 'all', label: 'Tüm Müdahaleler' },
  { id: 'solar_panel', label: 'Güneş Panelleri' },
  { id: 'green_roof', label: 'Yeşil Çatılar' },
  { id: 'afforestation', label: 'Ağaçlandırma' },
];

export function createFootprintPolygon(lng, lat, halfLngDeg = 0.00022, halfLatDeg = 0.00015) {
  return [
    [
      [lng - halfLngDeg, lat - halfLatDeg],
      [lng + halfLngDeg, lat - halfLatDeg],
      [lng + halfLngDeg, lat + halfLatDeg],
      [lng - halfLngDeg, lat + halfLatDeg],
      [lng - halfLngDeg, lat - halfLatDeg],
    ],
  ];
}

export function registerInterventionLayers(
  map,
  interventionsGeoJson = FALLBACK_INTERVENTIONS_GEOJSON,
  isSimulatedMode = false,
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
        visibility: isSimulatedMode ? 'visible' : 'none',
      },
      paint: {
        'fill-extrusion-color': [
          'match',
          ['get', 'intervention_type'],
          'solar_panel',
          '#2563eb',
          'green_roof',
          '#10b981',
          'afforestation',
          '#15803d',
          '#8b5cf6',
        ],
        'fill-extrusion-base': ['coalesce', ['get', 'base_height_m'], 0],
        'fill-extrusion-height': ['coalesce', ['get', 'top_height_m'], 5],
        'fill-extrusion-opacity': 0.94,
      },
    });
  }

  map.on('click', 'ecotwin-interventions-3d', (e) => {
    const feature = e.features?.[0];
    if (!feature) return;

    if (onSelectIntervention) {
      onSelectIntervention({
        ...feature.properties,
      });
    }
  });

  map.on('mouseenter', 'ecotwin-interventions-3d', () => {
    map.getCanvas().style.cursor = 'pointer';
  });

  map.on('mouseleave', 'ecotwin-interventions-3d', () => {
    map.getCanvas().style.cursor = '';
  });
}

export function updateInterventionLayerState(
  map,
  isSimulatedMode,
  interventionFilter = 'all'
) {
  if (!map || !map.getLayer('ecotwin-interventions-3d')) return;

  map.setLayoutProperty(
    'ecotwin-interventions-3d',
    'visibility',
    isSimulatedMode ? 'visible' : 'none'
  );

  if (interventionFilter === 'all') {
    map.setFilter('ecotwin-interventions-3d', null);
  } else {
    map.setFilter('ecotwin-interventions-3d', [
      '==',
      ['get', 'intervention_type'],
      interventionFilter,
    ]);
  }
}