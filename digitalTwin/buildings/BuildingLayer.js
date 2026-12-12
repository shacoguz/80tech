// Çok parçalı mimari detaylara sahip Karabük pilot yapıları (/api/buildings bağlanana kadar yedek veri)
export const FALLBACK_BUILDINGS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T20:15:00Z',
  },
  type: 'FeatureCollection',
  features: [
    // 1. Karabük Üniversitesi Mühendislik Kompleksi (Ana Blok + Üst Teras + Cam Atriyum Kubbesi)
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-01',
        zone_id: 'zone-karabuk-universite',
        name: 'Karabük Üniversitesi Mühendislik Kompleksi',
        arch_part: 'body',
        base_m: 2,
        height_m: 22,
        rooftop_area_m2: 2450,
        solar_suitability_score: 94,
        estimated_capacity_kwp: 368,
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6536, 41.2134],
            [32.6548, 41.2134],
            [32.6548, 41.2142],
            [32.6536, 41.2142],
            [32.6536, 41.2134],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-01-penthouse',
        parent_id: 'bldg-karabuk-01',
        zone_id: 'zone-karabuk-universite',
        name: 'KBÜ Mühendislik Araştırma Kulesi',
        arch_part: 'tower',
        base_m: 22,
        height_m: 28,
        rooftop_area_m2: 920,
        solar_suitability_score: 94,
        estimated_capacity_kwp: 368,
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6539, 41.2136],
            [32.6545, 41.2136],
            [32.6545, 41.2140],
            [32.6539, 41.2140],
            [32.6539, 41.2136],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-01-skylight',
        parent_id: 'bldg-karabuk-01',
        zone_id: 'zone-karabuk-universite',
        name: 'KBÜ Cam Atriyum Feneri',
        arch_part: 'skylight',
        base_m: 28,
        height_m: 30.5,
        rooftop_area_m2: 320,
        solar_suitability_score: 94,
        estimated_capacity_kwp: 368,
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.65405, 41.2137],
            [32.65435, 41.2137],
            [32.65435, 41.2139],
            [32.65405, 41.2139],
            [32.65405, 41.2137],
          ],
        ],
      },
    },

    // 2. Yenişehir Ticaret ve Kültür Kulesi (Podyum + Cam Kule + Çatı Asansör Dairesi)
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-02',
        zone_id: 'zone-karabuk-merkez',
        name: 'Yenişehir Ticaret ve Kültür Kulesi',
        arch_part: 'body',
        base_m: 2,
        height_m: 16,
        rooftop_area_m2: 1850,
        solar_suitability_score: 88,
        estimated_capacity_kwp: 278,
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6330, 41.2058],
            [32.6340, 41.2058],
            [32.6340, 41.2066],
            [32.6330, 41.2066],
            [32.6330, 41.2058],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-02-tower',
        parent_id: 'bldg-karabuk-02',
        zone_id: 'zone-karabuk-merkez',
        name: 'Yenişehir Cam Ofis Kulesi',
        arch_part: 'tower',
        base_m: 16,
        height_m: 34,
        rooftop_area_m2: 780,
        solar_suitability_score: 88,
        estimated_capacity_kwp: 278,
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.63325, 41.2060],
            [32.63375, 41.2060],
            [32.63375, 41.2064],
            [32.63325, 41.2064],
            [32.63325, 41.2060],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-02-hvac',
        parent_id: 'bldg-karabuk-02',
        zone_id: 'zone-karabuk-merkez',
        name: 'Çatı Teknik ve Asansör Kulesi',
        arch_part: 'hvac',
        base_m: 34,
        height_m: 37,
        rooftop_area_m2: 180,
        solar_suitability_score: 88,
        estimated_capacity_kwp: 278,
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6334, 41.20612],
            [32.6336, 41.20612],
            [32.6336, 41.20628],
            [32.6334, 41.20628],
            [32.6334, 41.20612],
          ],
        ],
      },
    },

    // 3. Kardemir Sanayi Yönetim ve Enerji Tesisi (Ana Hangar + Gözlem Kulesi)
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-03',
        zone_id: 'zone-karabuk-sanayi',
        name: 'Kardemir Sanayi Yönetim ve Hangar Alanı',
        arch_part: 'body',
        base_m: 2,
        height_m: 18,
        rooftop_area_m2: 3600,
        solar_suitability_score: 91,
        estimated_capacity_kwp: 540,
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6211, 41.1927],
            [32.6225, 41.1927],
            [32.6225, 41.1937],
            [32.6211, 41.1937],
            [32.6211, 41.1927],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-03-monitor',
        parent_id: 'bldg-karabuk-03',
        zone_id: 'zone-karabuk-sanayi',
        name: 'Kardemir Çatı Işıklık ve Enerji Kulesi',
        arch_part: 'skylight',
        base_m: 18,
        height_m: 22.5,
        rooftop_area_m2: 950,
        solar_suitability_score: 91,
        estimated_capacity_kwp: 540,
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6214, 41.1930],
            [32.6222, 41.1930],
            [32.6222, 41.1934],
            [32.6214, 41.1934],
            [32.6214, 41.1930],
          ],
        ],
      },
    },
  ],
};

export function getBuildingColorExpression(selectedBuildingId) {
  return [
    'case',
    ['==', ['get', 'id'], selectedBuildingId || ''],
    '#06b6d4',
    ['==', ['get', 'arch_part'], 'skylight'],
    '#38bdf8',
    ['==', ['get', 'arch_part'], 'hvac'],
    '#475569',
    ['>=', ['get', 'solar_suitability_score'], 90],
    '#10b981',
    ['>=', ['get', 'solar_suitability_score'], 80],
    '#22c55e',
    '#eab308',
  ];
}

export function registerBuildingLayer(map, buildingsGeoJson, onSelectBuilding) {
  if (!map.getSource('ecotwin-buildings')) {
    map.addSource('ecotwin-buildings', {
      type: 'geojson',
      data: buildingsGeoJson,
    });
  }

  // 1. Zemin gölgesi (Ambient Occlusion)
  if (!map.getLayer('ecotwin-buildings-shadow')) {
    map.addLayer({
      id: 'ecotwin-buildings-shadow',
      type: 'fill',
      source: 'ecotwin-buildings',
      filter: ['==', ['coalesce', ['get', 'arch_part'], 'body'], 'body'],
      paint: {
        'fill-color': '#020617',
        'fill-opacity': 0.45,
        'fill-translate': [5, 5],
      },
    });
  }

  // 2. Granit taş kaide / subasman
  if (!map.getLayer('ecotwin-buildings-plinth')) {
    map.addLayer({
      id: 'ecotwin-buildings-plinth',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      filter: ['==', ['coalesce', ['get', 'arch_part'], 'body'], 'body'],
      paint: {
        'fill-extrusion-color': '#1e293b',
        'fill-extrusion-base': 0,
        'fill-extrusion-height': 2,
        'fill-extrusion-opacity': 0.96,
      },
    });
  }

  // 3. Ana 3D çok parçalı mimari gövde ve kuleler
  if (!map.getLayer('ecotwin-buildings-3d')) {
    map.addLayer({
      id: 'ecotwin-buildings-3d',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      paint: {
        'fill-extrusion-color': getBuildingColorExpression(null),
        'fill-extrusion-base': ['coalesce', ['get', 'base_m'], 2],
        'fill-extrusion-height': ['get', 'height_m'],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.94,
      },
    });
  }

  // 4. Çatı parapet tacı
  if (!map.getLayer('ecotwin-buildings-roof')) {
    map.addLayer({
      id: 'ecotwin-buildings-roof',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      filter: ['!=', ['coalesce', ['get', 'arch_part'], 'body'], 'skylight'],
      paint: {
        'fill-extrusion-color': '#334155',
        'fill-extrusion-base': ['get', 'height_m'],
        'fill-extrusion-height': ['+', ['get', 'height_m'], 0.6],
        'fill-extrusion-opacity': 0.96,
      },
    });
  }

  map.on('click', 'ecotwin-buildings-3d', (e) => {
    const feature = e.features?.[0];
    if (!feature) return;

    const props = feature.properties;
    if (onSelectBuilding) {
      onSelectBuilding({
        id: props.parent_id || props.id,
        zone_id: props.zone_id,
        name: props.name,
        height_m: Number(props.height_m),
        rooftop_area_m2: Number(props.rooftop_area_m2),
        solar_suitability_score: Number(props.solar_suitability_score),
        estimated_capacity_kwp: Number(props.estimated_capacity_kwp),
        latitude: Number(props.latitude),
        longitude: Number(props.longitude),
      });
    }
  });

  map.on('mouseenter', 'ecotwin-buildings-3d', () => {
    map.getCanvas().style.cursor = 'pointer';
  });

  map.on('mouseleave', 'ecotwin-buildings-3d', () => {
    map.getCanvas().style.cursor = '';
  });
}