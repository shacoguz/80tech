export const FALLBACK_BUILDINGS_GEOJSON = {
  meta: {
    source: 'CityCo backend (henüz veri yok)',
    is_mock: false,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

// Seçili bina vurgusu (orijinal DigitalTwin seçim rengi). Binaların kendisi orijinal dokularla çizilir;
// kayıtlı / tahmini yükseklik ayrımı renkle değil, bina seçildiğinde gösterilen bilgiyle yapılır.
export const SELECTED_BUILDING_COLOR = '#38bdf8';

export function getBuildingColorExpression() {
  return SELECTED_BUILDING_COLOR;
}

export function selectedBuildingFilter(selectedBuildingId = null) {
  return ['==', ['get', 'id'], selectedBuildingId || '__none__'];
}

export function setSelectedBuildingHighlight(map, selectedBuildingId = null) {
  if (map.getLayer('ecotwin-buildings-3d')) {
    map.setFilter('ecotwin-buildings-3d', selectedBuildingFilter(selectedBuildingId));
  }
}

const OSM_TO_BACKEND_PROPS = { render_height: 'render_height_m', render_min_height: 'min_height_m' };

function remapExpression(value) {
  if (Array.isArray(value)) {
    if (value[0] === 'get' && OSM_TO_BACKEND_PROPS[value[1]]) return ['get', OSM_TO_BACKEND_PROPS[value[1]]];
    return value.map(remapExpression);
  }
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, remapExpression(v)]));
  }
  return value;
}

export function backendBuildingLayerId(osmLayerId) {
  return osmLayerId.replace('osm-bldg-', 'cityco-bldg-');
}

/**
 * Orijinal DigitalTwin bina katmanlarını (cephe/çatı dokuları, kaide, zemin gölgesi) backend bina
 * kaynağına uygular. Geometri ve yükseklik backend'den gelir (render_height_m). Yüksekliği bilinmeyen
 * binalar yalnızca kaide/taban olarak çizilir; varsayılan bir yükseklik uydurulmaz. Dokular görseldir,
 * gerçek cephe veya çatı ölçümü değildir.
 */
export function registerTexturedBuildingLayers(map, osmBuildingLayerTemplates = [], beforeLayerId) {
  const ids = [];
  osmBuildingLayerTemplates.forEach((template) => {
    const id = backendBuildingLayerId(template.id);
    ids.push(id);
    if (map.getLayer(id)) return;
    const { source: _source, 'source-layer': _sourceLayer, filter, ...rest } = template;
    const needsHeight = !['osm-bldg-plinth', 'osm-bldg-ground-shadow'].includes(template.id);
    const baseFilter = filter ? remapExpression(filter) : null;
    const heightFilter = ['to-boolean', ['get', 'height_known']];
    const combined = needsHeight ? (baseFilter ? ['all', baseFilter, heightFilter] : heightFilter) : baseFilter;
    map.addLayer(
      {
        ...remapExpression(rest),
        id,
        source: 'ecotwin-buildings',
        ...(combined ? { filter: combined } : {}),
      },
      beforeLayerId && map.getLayer(beforeLayerId) ? beforeLayerId : undefined,
    );
  });
  return ids;
}

function toNumberOrNull(value) {
  if (value === null || value === undefined || value === '' || value === 'null') return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

/** Tıklanan backend binasının özelliklerini (MapLibre düzleştirir) gerçek değerlere çevirir; eksikler null. */
export function buildingPropertiesToSelection(props = {}) {
  const bool = (v) => v === true || v === 'true';
  return {
    id: props.id ?? null,
    osm_id: toNumberOrNull(props.osm_id),
    osm_type: props.osm_type ?? null,
    osm_url: props.osm_url ?? null,
    name: props.name && props.name !== 'null' ? props.name : null,
    building_type: props.building_type && props.building_type !== 'null' ? props.building_type : null,
    height_m: toNumberOrNull(props.height_m),
    estimated_height_m: toNumberOrNull(props.estimated_height_m),
    is_estimated: bool(props.is_estimated),
    height_known: bool(props.height_known),
    height_source: props.height_source && props.height_source !== 'null' ? props.height_source : null,
    levels: toNumberOrNull(props.levels),
    estimated_levels: toNumberOrNull(props.estimated_levels),
    footprint_area_m2: toNumberOrNull(props.footprint_area_m2),
    is_selected_point_building: bool(props.is_selected_point_building),
    source: props.source ?? 'OpenStreetMap (CityCo backend)',
    is_mock: false,
  };
}

export function registerBuildingLayer(
  map,
  buildingsGeoJson = FALLBACK_BUILDINGS_GEOJSON,
  onSelectBuilding,
  clickableLayerIds = []
) {
  if (!map.getSource('ecotwin-buildings')) {
    map.addSource('ecotwin-buildings', {
      type: 'geojson',
      data: buildingsGeoJson,
    });
  }

  // Yalnızca seçili binanın yarı saydam vurgusu (dokulu bina üzerine).
  if (!map.getLayer('ecotwin-buildings-3d')) {
    map.addLayer({
      id: 'ecotwin-buildings-3d',
      type: 'fill-extrusion',
      source: 'ecotwin-buildings',
      filter: selectedBuildingFilter(null),
      paint: {
        'fill-extrusion-color': SELECTED_BUILDING_COLOR,
        'fill-extrusion-height': ['+', ['coalesce', ['get', 'render_height_m'], 0], 1.6],
        'fill-extrusion-base': ['coalesce', ['get', 'min_height_m'], 0],
        'fill-extrusion-opacity': 0.45,
      },
    });
  }

  if (onSelectBuilding) {
    const handler = (e) => {
      const feature = e.features?.[0];
      if (!feature) return;
      onSelectBuilding({
        ...buildingPropertiesToSelection(feature.properties || {}),
        clicked_latitude: Number(e.lngLat.lat.toFixed(6)),
        clicked_longitude: Number(e.lngLat.lng.toFixed(6)),
      });
    };
    let lastClick = null;
    ['ecotwin-buildings-3d', ...clickableLayerIds].forEach((layerId) => {
      map.on('click', layerId, (e) => {
        if (lastClick === e.originalEvent) return; // gövde + çatı aynı tıklamada iki kez tetiklemesin
        lastClick = e.originalEvent;
        handler(e);
      });
    });
  }
}
