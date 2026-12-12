// Sözleşme Bölüm 5.1 & 5.4 uyumlu çevrimdışı yedek bina verisi (/api/buildings bağlanana kadar)
export const FALLBACK_BUILDINGS_GEOJSON = {
  meta: {
    source: 'SampleData',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T17:30:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'bldg-kadikoy-01',
        zone_id: 'zone-sogutlucesme',
        name: 'Söğütlüçeşme İş Merkezi',
        height_m: 32,
        rooftop_area_m2: 1450,
        solar_suitability_score: 91,
        estimated_capacity_kwp: 218,
        latitude: 40.9915,
        longitude: 29.0368,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0365, 40.9913],
            [29.0371, 40.9913],
            [29.0371, 40.9917],
            [29.0365, 40.9917],
            [29.0365, 40.9913],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-kadikoy-02',
        zone_id: 'zone-sogutlucesme',
        name: 'Hasanpaşa Kültür ve Spor Kompleksi',
        height_m: 20,
        rooftop_area_m2: 2400,
        solar_suitability_score: 86,
        estimated_capacity_kwp: 360,
        latitude: 40.9907,
        longitude: 29.0382,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0378, 40.9904],
            [29.0386, 40.9904],
            [29.0386, 40.9910],
            [29.0378, 40.9910],
            [29.0378, 40.9904],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'bldg-kadikoy-03',
        zone_id: 'zone-sogutlucesme',
        name: 'E-5 Kavşak Ticari Blok B',
        height_m: 42,
        rooftop_area_m2: 980,
        solar_suitability_score: 64,
        estimated_capacity_kwp: 147,
        latitude: 40.9920,
        longitude: 29.0385,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [29.0382, 40.9918],
            [29.0388, 40.9918],
            [29.0388, 40.9922],
            [29.0382, 40.9922],
            [29.0382, 40.9918],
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
    '#06b6d4', // Seçili bina: Camgöbeği vurgu
    ['>=', ['get', 'solar_suitability_score'], 80],
    '#22c55e', // Yüksek güneş potansiyeli: Yeşil
    ['>=', ['get', 'solar_suitability_score'], 60],
    '#eab308', // Orta güneş potansiyeli: Sarı
    '#94a3b8', // Düşük potansiyel: Gri
  ];
}

export function registerBuildingLayer(map, buildingsGeoJson, onSelectBuilding) {
  if (!map.getSource('ecotwin-buildings')) {
    map.addSource('ecotwin-buildings', {
      type: 'geojson',
      data: buildingsGeoJson,
    });
  }

  if (!map.getLayer('ecotwin-buildings-3d')) {
    map.addLayer({
      id: 'ecotwin-buildings-3d',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      paint: {
        'fill-extrusion-color': getBuildingColorExpression(null),
        'fill-extrusion-height': ['get', 'height_m'],
        'fill-extrusion-base': 0,
        'fill-extrusion-opacity': 0.88,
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