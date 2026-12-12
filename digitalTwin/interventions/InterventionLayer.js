// Sözleşme Bölüm 5.1, 5.4 & 10.4 uyumlu simülasyon müdahale verileri (POST /api/simulate bağlanana kadar)
export const FALLBACK_INTERVENTIONS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: true,
    timestamp: '2026-12-12T18:00:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'int-solar-01',
        building_id: 'bldg-kadikoy-01',
        zone_id: 'zone-sogutlucesme',
        intervention_type: 'solar_panel',
        title: 'Söğütlüçeşme İş Merkezi Çatı GES',
        base_height_m: 32,
        top_height_m: 33.4,
        estimated_capacity_kwp: 218,
        annual_generation_mwh: 305,
        annual_co2_offset_tons: 134,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.03656, 40.99135],
            [29.03704, 40.99135],
            [29.03704, 40.99165],
            [29.03656, 40.99165],
            [29.03656, 40.99135],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'int-solar-02',
        building_id: 'bldg-kadikoy-02',
        zone_id: 'zone-sogutlucesme',
        intervention_type: 'solar_panel',
        title: 'Hasanpaşa Kompleksi Batı Çatı GES',
        base_height_m: 20,
        top_height_m: 21.4,
        estimated_capacity_kwp: 190,
        annual_generation_mwh: 266,
        annual_co2_offset_tons: 117,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.03786, 40.99046],
            [29.03818, 40.99046],
            [29.03818, 40.99094],
            [29.03786, 40.99094],
            [29.03786, 40.99046],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'int-greenroof-01',
        building_id: 'bldg-kadikoy-02',
        zone_id: 'zone-sogutlucesme',
        intervention_type: 'green_roof',
        title: 'Hasanpaşa Kompleksi Doğu Yeşil Çatı',
        base_height_m: 20,
        top_height_m: 21.0,
        cooling_effect_c: -1.4,
        annual_co2_offset_tons: 18,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.03822, 40.99046],
            [29.03854, 40.99046],
            [29.03854, 40.99094],
            [29.03822, 40.99094],
            [29.03822, 40.99046],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'int-trees-01',
        zone_id: 'zone-sogutlucesme',
        intervention_type: 'afforestation',
        title: 'E-5 & Söğütlüçeşme Tampon Ağaçlandırma Kuşağı',
        base_height_m: 0,
        top_height_m: 9,
        tree_count: 140,
        aqi_reduction: -24,
        annual_co2_offset_tons: 42,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0358, 40.9900],
            [29.0374, 40.9900],
            [29.0374, 40.99035],
            [29.0358, 40.99035],
            [29.0358, 40.9900],
          ],
        ],
      },
    },
  ],
};

// Müdahale sonrası (Simulated) iyileştirilmiş çevresel bölge verisi
export const FALLBACK_SIMULATED_ENVIRONMENT_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: true,
    timestamp: '2026-12-12T18:00:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'zone-sogutlucesme',
        name: 'Söğütlüçeşme Kavşak & E-5 Bağlantısı (Simüle)',
        latitude: 40.9912,
        longitude: 29.0375,
        aqi: 88,
        pm25: 31.2,
        pm10: 54.0,
        no2: 41.5,
        temperature_c: 28.1,
        humidity_pct: 58,
        green_area_pct: 29,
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
        name: 'Yoğurtçu Parkı & Kurbağalıdere Hattı (Simüle)',
        latitude: 40.9875,
        longitude: 29.0345,
        aqi: 51,
        pm25: 14.8,
        pm10: 27.5,
        no2: 20.1,
        temperature_c: 25.9,
        humidity_pct: 63,
        green_area_pct: 66,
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

export const INTERVENTION_FILTER_OPTIONS = [
  { id: 'all', label: 'Tüm Müdahaleler' },
  { id: 'solar_panel', label: 'Güneş Panelleri' },
  { id: 'green_roof', label: 'Yeşil Çatılar' },
  { id: 'afforestation', label: 'Ağaçlandırma' },
];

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
          '#2563eb', // Fotovoltaik mavi
          'green_roof',
          '#10b981', // Yeşil çatı zümrüt yeşili
          'afforestation',
          '#15803d', // Ağaçlandırma orman yeşili
          '#8b5cf6',
        ],
        'fill-extrusion-base': ['coalesce', ['get', 'base_height_m'], 0],
        'fill-extrusion-height': ['coalesce', ['get', 'top_height_m'], 5],
        'fill-extrusion-opacity': 0.92,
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