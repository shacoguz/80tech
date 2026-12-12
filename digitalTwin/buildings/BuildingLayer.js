// Karabük pilot binaları (/api/buildings bağlanana kadar yedek veri)
export const FALLBACK_BUILDINGS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T20:00:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-01',
        zone_id: 'zone-karabuk-universite',
        name: 'Karabük Üniversitesi Mühendislik Bloğu',
        height_m: 24,
        rooftop_area_m2: 2200,
        solar_suitability_score: 92,
        estimated_capacity_kwp: 330,
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6537, 41.2135],
            [32.6547, 41.2135],
            [32.6547, 41.2141],
            [32.6537, 41.2141],
            [32.6537, 41.2135],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-02',
        zone_id: 'zone-karabuk-merkez',
        name: 'Yenişehir Ticaret ve Kültür Merkezi',
        height_m: 28,
        rooftop_area_m2: 1650,
        solar_suitability_score: 85,
        estimated_capacity_kwp: 248,
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6331, 41.2059],
            [32.6339, 41.2059],
            [32.6339, 41.2065],
            [32.6331, 41.2065],
            [32.6331, 41.2059],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-karabuk-03',
        zone_id: 'zone-karabuk-sanayi',
        name: 'Kardemir Sanayi Yönetim ve Hangar Alanı',
        height_m: 18,
        rooftop_area_m2: 3400,
        solar_suitability_score: 89,
        estimated_capacity_kwp: 510,
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [32.6212, 41.1928],
            [32.6224, 41.1928],
            [32.6224, 41.1936],
            [32.6212, 41.1936],
            [32.6212, 41.1928],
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
    ['>=', ['get', 'solar_suitability_score'], 80],
    '#22c55e',
    ['>=', ['get', 'solar_suitability_score'], 60],
    '#eab308',
    '#cbd5e1',
  ];
}

export function registerBuildingLayer(map, buildingsGeoJson, onSelectBuilding) {
  if (!map.getSource('ecotwin-buildings')) {
    map.addSource('ecotwin-buildings', {
      type: 'geojson',
      data: buildingsGeoJson,
    });
  }

  // 1. Bina taş kaide / subasman katmanı
  if (!map.getLayer('ecotwin-buildings-plinth')) {
    map.addLayer({
      id: 'ecotwin-buildings-plinth',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      paint: {
        'fill-extrusion-color': '#1e293b',
        'fill-extrusion-base': 0,
        'fill-extrusion-height': 2,
        'fill-extrusion-opacity': 0.95,
      },
    });
  }

  // 2. Ana 3D bina gövdesi
  if (!map.getLayer('ecotwin-buildings-3d')) {
    map.addLayer({
      id: 'ecotwin-buildings-3d',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      paint: {
        'fill-extrusion-color': getBuildingColorExpression(null),
        'fill-extrusion-base': 2,
        'fill-extrusion-height': ['get', 'height_m'],
        'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-opacity': 0.92,
      },
    });
  }

  // 3. Çatı parapet / çatı tacı detayı
  if (!map.getLayer('ecotwin-buildings-roof')) {
    map.addLayer({
      id: 'ecotwin-buildings-roof',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      paint: {
        'fill-extrusion-color': '#334155',
        'fill-extrusion-base': ['get', 'height_m'],
        'fill-extrusion-height': ['+', ['get', 'height_m'], 0.7],
        'fill-extrusion-opacity': 0.95,
      },
    });
  }

  map.on('click', 'ecotwin-buildings-3d', (e) => {
    const feature = e.features?.[0];
    if (!feature) return;

    const props = feature.properties;
    if (onSelectBuilding) {
      onSelectBuilding({
        id: props.id,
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