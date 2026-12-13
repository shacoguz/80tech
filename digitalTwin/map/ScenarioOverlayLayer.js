// CityCo senaryo görselleştirmesi: AI senaryosunun twin_visual_hints alanından TEK bir GeoJSON kaynağı ve
// üç hafif katman (temsili alan, ağaç işaretleri, GES işaretleri) üretir.
//
// Bu bir SİMÜLASYON görselidir: işaretler analiz alanı içinde düzenli (altın açı) bir desenle yerleştirilir;
// gerçek dikim yerlerini veya çatı tespitini temsil etmez. İşaret sayısı sınırlıdır (1 işaret ≈ N ağaç/bina),
// gerçek veri katmanlarına dokunulmaz ve konum değişince temizlenir.

const SOURCE_ID = 'cityco-scenario-overlay';
export const SCENARIO_LAYER_IDS = [
  'cityco-scenario-area-fill',
  'cityco-scenario-area-line',
  'cityco-scenario-solar',
  'cityco-scenario-trees',
];
const MAX_TREE_MARKERS = 60;
const MAX_SOLAR_MARKERS = 30;
const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const EMPTY = { type: 'FeatureCollection', features: [] };

function offset(lon, lat, dxM, dyM) {
  const dLat = dyM / 111320;
  const dLon = dxM / (111320 * Math.cos((lat * Math.PI) / 180));
  return [lon + dLon, lat + dLat];
}

function circlePolygon(lon, lat, radiusM, steps = 64) {
  const ring = [];
  for (let i = 0; i <= steps; i += 1) {
    const a = (i / steps) * Math.PI * 2;
    ring.push(offset(lon, lat, Math.cos(a) * radiusM, Math.sin(a) * radiusM));
  }
  return ring;
}

// Altın açı deseni: r = R·sqrt((i+0.5)/n) - alanı eşit yoğunlukta, rastgele olmayan temsili dağılım.
function pattern(lon, lat, count, rMin, rMax, phase) {
  const pts = [];
  for (let i = 0; i < count; i += 1) {
    const t = Math.sqrt((i + 0.5) / count);
    const r = rMin + (rMax - rMin) * t;
    const a = i * GOLDEN_ANGLE + phase;
    pts.push(offset(lon, lat, Math.cos(a) * r, Math.sin(a) * r));
  }
  return pts;
}

export function buildScenarioOverlay(hints) {
  const lat = Number(hints?.latitude);
  const lon = Number(hints?.longitude);
  if (!hints?.is_scenario || !Number.isFinite(lat) || !Number.isFinite(lon)) {
    return { geojson: EMPTY, legend: null };
  }
  const radius = Math.min(500, Math.max(100, Number(hints.representative_radius_m) || 300));
  const trees = Math.max(0, Math.round(Number(hints.added_trees) || 0));
  const solar = Math.max(0, Math.round(Number(hints.solar_buildings) || 0));
  const features = [
    {
      type: 'Feature',
      properties: { kind: 'area' },
      geometry: { type: 'Polygon', coordinates: [circlePolygon(lon, lat, radius)] },
    },
  ];
  const treeMarkers = Math.min(trees, MAX_TREE_MARKERS);
  const solarMarkers = Math.min(solar, MAX_SOLAR_MARKERS);
  pattern(lon, lat, treeMarkers, radius * 0.12, radius * 0.88, 0).forEach((c) =>
    features.push({ type: 'Feature', properties: { kind: 'tree' }, geometry: { type: 'Point', coordinates: c } })
  );
  pattern(lon, lat, solarMarkers, radius * 0.2, radius * 0.8, Math.PI / 3).forEach((c) =>
    features.push({ type: 'Feature', properties: { kind: 'solar' }, geometry: { type: 'Point', coordinates: c } })
  );
  return {
    geojson: { type: 'FeatureCollection', features },
    legend: {
      radius,
      trees,
      treeMarkers,
      treesPerMarker: treeMarkers ? Math.ceil(trees / treeMarkers) : 0,
      solar,
      solarMarkers,
      solarPerMarker: solarMarkers ? Math.ceil(solar / solarMarkers) : 0,
      greenAreaM2: hints.green_area_added_m2 ?? null,
    },
  };
}

function ensureLayers(map) {
  if (!map.getSource(SOURCE_ID)) {
    map.addSource(SOURCE_ID, { type: 'geojson', data: EMPTY });
  }
  const add = (layer) => {
    if (!map.getLayer(layer.id)) map.addLayer(layer);
  };
  add({
    id: 'cityco-scenario-area-fill',
    type: 'fill',
    source: SOURCE_ID,
    filter: ['==', ['get', 'kind'], 'area'],
    paint: { 'fill-color': '#10b981', 'fill-opacity': 0.07 },
  });
  add({
    id: 'cityco-scenario-area-line',
    type: 'line',
    source: SOURCE_ID,
    filter: ['==', ['get', 'kind'], 'area'],
    paint: { 'line-color': '#059669', 'line-width': 1.6, 'line-dasharray': [2, 2], 'line-opacity': 0.85 },
  });
  add({
    id: 'cityco-scenario-solar',
    type: 'circle',
    source: SOURCE_ID,
    filter: ['==', ['get', 'kind'], 'solar'],
    paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 12, 2.5, 15, 5, 17, 8],
      'circle-color': '#f59e0b',
      'circle-stroke-color': '#1e3a8a',
      'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 1, 16, 2],
      'circle-pitch-alignment': 'map',
    },
  });
  add({
    id: 'cityco-scenario-trees',
    type: 'circle',
    source: SOURCE_ID,
    filter: ['==', ['get', 'kind'], 'tree'],
    paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 12, 2.5, 15, 5.5, 17, 9],
      'circle-color': '#16a34a',
      'circle-opacity': 0.9,
      'circle-stroke-color': '#ecfdf5',
      'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 0.8, 16, 1.6],
      'circle-pitch-alignment': 'map',
    },
  });
}

export function applyScenarioOverlay(map, hints) {
  if (!map) return null;
  const { geojson, legend } = buildScenarioOverlay(hints);
  if (!hints && !map.getSource(SOURCE_ID)) return null; // hiç gösterilmediyse katman da oluşturulmaz
  ensureLayers(map);
  map.getSource(SOURCE_ID).setData(geojson);
  return legend;
}
