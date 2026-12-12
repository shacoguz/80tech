export const FALLBACK_BUILDINGS_GEOJSON = {
  meta: {
    source: 'OSM3DBuildingsOnly',
    is_mock: false,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export function getBuildingColorExpression(selectedBuildingId = null) {
  return [
    'case',
    ['==', ['get', 'id'], selectedBuildingId || ''],
    '#38bdf8',
    '#22c55e',
  ];
}

export function registerBuildingLayer(
  map,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  onSelectBuilding
) {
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
        'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 12],
        'fill-extrusion-base': 0,
        'fill-extrusion-opacity': 0.9,
      },
    });
  }

  if (onSelectBuilding) {
    map.on('click', 'ecotwin-buildings-3d', (e) => {
      const feature = e.features?.[0];
      if (!feature) return;
      const props = feature.properties || {};
      onSelectBuilding({
        id: props.id,
        name: props.name,
        height_m: Number(props.height_m || 12),
        rooftop_area_m2: Number(props.rooftop_area_m2 || 300),
        solar_suitability_score: Number(props.solar_suitability_score || 80),
        estimated_capacity_kwp: Number(props.estimated_capacity_kwp || 40),
        latitude: Number(props.latitude || e.lngLat.lat.toFixed(6)),
        longitude: Number(props.longitude || e.lngLat.lng.toFixed(6)),
      });
    });
  }
}