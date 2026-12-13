// node --test tests/  (Node >= 22; ek paket gerekmez)
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildVisualLayersForCoordinate,
  normalizeExternalEnvironmentData,
  normalizeLocationProfile,
  windFlowBearingDeg,
  withSunScenario,
} from '../../digitalTwin/environment/ExternalDataAdapter.js';
import { buildingPropertiesToSelection } from '../../digitalTwin/buildings/BuildingLayer.js';
import { createLatestRequest, getLocationProfile, postSimulation } from '../../digitalTwin/services/CityCoApi.js';

const square = (lng, lat, d = 0.0001) => ({
  type: 'Polygon',
  coordinates: [[[lng, lat], [lng + d, lat], [lng + d, lat + d], [lng, lat + d], [lng, lat]]],
});

// /api/location-profile yapısının (gerçek Karabük yanıtından) kısaltılmış hali
function profile(overrides = {}) {
  const base = {
    meta: { source: 'EcoTwin unified profile: Open-Meteo + CAMS', is_mock: false, is_simulated: true, timestamp: 'T' },
    location: { latitude: 41.2049, longitude: 32.6277 },
    address: { province: 'Karabük' },
    terrain: { elevation_m: 315 },
    environment: { aqi: 43, pm25: 20.1, pm10: 25.8, no2: 7.7, temperature_c: 5.1, humidity_pct: 93,
      wind_speed_ms: 1.97, wind_direction_deg: 240, solar_radiation_wm2: 0 },
    air_quality: { aqi: 43, aqi_category: 'moderate', pm25: 20.1, pm10: 25.8, no2: 7.7, co: 499, so2: 2.8, o3: 48, dust: 0 },
    solar_radiation: {
      now: { ghi_wm2: 0, is_day: false },
      sun: { elevation_deg: -56.31, azimuth_deg: 68.14, is_above_horizon: false },
      today: { ghi_total_kwh_m2: 0.553, sunshine_duration_h: 0, daylight_duration_h: 9.24 },
      long_term: { period: '2005-2023', annual_ghi_kwh_m2: 1541 },
    },
    buildings: {
      selected_building: null,
      nearby_buildings: [
        { osm_type: 'way', osm_id: 1, building_type: 'yes', geometry: square(32.6277, 41.2049), footprint_area_m2: 661.7,
          levels: null, min_height_m: null,
          height: { height_m: null, estimated_height_m: 15, estimated_levels: 5, is_estimated: true,
            height_source: 'assumed_default_levels' } },
        { osm_type: 'way', osm_id: 2, building_type: 'apartments', geometry: square(32.628, 41.205), footprint_area_m2: 300,
          levels: 4, min_height_m: null,
          height: { height_m: 12, estimated_height_m: null, estimated_levels: null, is_estimated: false,
            height_source: 'estimated_from_levels' } },
        { osm_type: 'way', osm_id: 3, geometry: square(32.629, 41.206), height: {} },
      ],
      summary: { nearby_truncated: false },
    },
    shadow: { instant: { is_shaded: null }, daily: { sun_access_h: 0.25, building_shade_h: 9, shade_ratio: 0.973 },
      data_quality: { result_status: 'ok' } },
    green_spaces: { analysis_radius_m: 300, green_ratio_percent: 0.01, green_area_m2: 16.7, nearest_park_distance_m: 421.9,
      features: [{ osm_type: 'way', osm_id: 9, categories: ['garden'], area_in_circle_m2: 16.7, geometry: square(32.624, 41.204) }] },
    urban_density: { building_count: 80, buildings_per_ha: 2.83, built_up_ratio_percent: 8.23, analysis_radius_m: 300 },
    details: { status: 'ok', blocks: { environment: { status: 'ok' }, air_quality: { status: 'ok' } } },
  };
  return { ...base, ...overrides };
}

test('gerçek backend değerleri aktarılır', () => {
  const n = normalizeExternalEnvironmentData(profile());
  assert.equal(n.kind, 'location_profile');
  const t = n.telemetry;
  assert.equal(t.aqi, 43);
  assert.equal(t.pm25, 20.1);
  assert.equal(t.no2, 7.7);
  assert.equal(t.wind_speed_ms, 1.97);
  assert.equal(t.annual_ghi_kwh_m2, 1541);
  assert.equal(t.shade_ratio, 0.973);
  assert.equal(t.green_ratio_pct, 0.01);
  assert.equal(t.co_ugm3, 499);
  assert.equal(t.is_mock, false);
  assert.equal(n.point.latitude, 41.2049);
});

test('gece ışınımı gerçek sıfırdır, güneş ışını çizilmez', () => {
  const n = normalizeLocationProfile(profile());
  assert.equal(n.telemetry.solar_radiation_wm2, 0);
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, n);
  assert.equal(v.solarRaysGeoJson.features.length, 0);
  assert.equal(v.telemetry.sun_rays_visible, false);
});

test('gündüz güneş ışınları gerçek azimutla çizilir', () => {
  const p = profile();
  p.solar_radiation = { ...p.solar_radiation, now: { ghi_wm2: 310 }, sun: { elevation_deg: 22, azimuth_deg: 180, is_above_horizon: true } };
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, normalizeLocationProfile(p));
  assert.equal(v.solarRaysGeoJson.features.length, 5);
  const [sky] = v.solarRaysGeoJson.features[2].geometry.coordinates;
  assert.ok(sky[1] < 41.2049, 'azimut 180°: ışın güneyden gelir');
  assert.equal(v.solarRaysGeoJson.features[0].properties.solar_radiation_wm2, 310);
});

test('rüzgâr yönü meteorolojik: 240° yönünden esen rüzgâr 60° yönüne akar', () => {
  assert.equal(windFlowBearingDeg(240), 60);
  assert.equal(windFlowBearingDeg(0), 180);
  assert.equal(windFlowBearingDeg(null), null);
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, normalizeLocationProfile(profile()));
  const coords = v.windCorridorsGeoJson.features[2].geometry.coordinates;
  const start = coords[0];
  const end = coords[coords.length - 1];
  assert.ok(end[0] > start[0] && end[1] > start[1], 'akış kuzeydoğuya (60°) doğru');
  assert.equal(v.windCorridorsGeoJson.features[2].properties.wind_direction_deg, 240);
});

test('eksik veri null kalır, uydurma değer ve katman yok', () => {
  const p = profile({ environment: null, air_quality: null });
  p.details.blocks.environment.status = 'unavailable';
  p.details.blocks.air_quality.status = 'unavailable';
  const n = normalizeLocationProfile(p);
  for (const k of ['aqi', 'pm25', 'no2', 'wind_speed_ms', 'wind_direction_deg', 'temperature_c']) {
    assert.equal(n.telemetry[k], null, k);
  }
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, n, true);
  assert.equal(v.pollutionPointsGeoJson.features.length, 0);
  assert.equal(v.windCorridorsGeoJson.features.length, 0);
  assert.equal(v.zonesGeoJson.features.length, 0, 'sahte 110 m ölçüm dairesi yok');
});

test('veri yokken koordinattan değer üretilmez', () => {
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, null, false);
  assert.equal(v.telemetry.aqi, null);
  assert.equal(v.telemetry.wind_speed_ms, null);
  assert.equal(v.telemetry.solar_radiation_wm2, null);
  assert.equal(v.telemetry.sun_elevation_deg, null);
  assert.equal(v.telemetry.uv_index, undefined);
  assert.equal(v.pollutionPointsGeoJson.features.length + v.windCorridorsGeoJson.features.length
    + v.solarRaysGeoJson.features.length, 0);
});

test('simülasyon modu değerleri değiştirmez (AQI × 0.74 yok)', () => {
  const n = normalizeLocationProfile(profile());
  const normal = buildVisualLayersForCoordinate(32.6277, 41.2049, n, false);
  const sim = buildVisualLayersForCoordinate(32.6277, 41.2049, n, true);
  assert.equal(sim.telemetry.aqi, normal.telemetry.aqi);
  assert.equal(sim.telemetry.is_simulated, false);
});

test('genel biçimde eksik alanlar uydurulmaz', () => {
  const n = normalizeExternalEnvironmentData({ air_pollution: [{ latitude: 41, longitude: 32, aqi: 30 }] });
  assert.equal(n.telemetry.aqi, 30);
  assert.equal(n.telemetry.pm25, null);
  assert.equal(n.telemetry.no2, null);
  assert.equal(n.telemetry.wind_speed_ms, null);
});

test('binalar: kayıtlı, tahmini ve bilinmeyen yükseklik ayrılır', () => {
  const b = normalizeLocationProfile(profile()).buildingsGeoJson.features.map((f) => f.properties);
  assert.deepEqual([b[0].render_height_m, b[0].is_estimated, b[0].height_m, b[0].estimated_height_m], [15, true, null, 15]);
  assert.deepEqual([b[1].render_height_m, b[1].is_estimated, b[1].height_m, b[1].levels], [12, false, 12, 4]);
  assert.deepEqual([b[2].render_height_m, b[2].height_known, b[2].footprint_area_m2], [0, false, null]);
  assert.equal(b[0].id, 'way/1');
});

test('seçili nokta binası listeye ve seçime eklenir', () => {
  const p = profile();
  p.buildings.selected_building = { ...p.buildings.nearby_buildings[0], osm_id: 7 };
  const n = normalizeLocationProfile(p);
  assert.equal(n.selectedBuildingId, 'way/7');
  assert.equal(n.buildingsGeoJson.features[0].properties.is_selected_point_building, true);
});

test('bina tıklama özellikleri: bilinmeyenler null, sabit 300 m² / 80 / 40 kWp yok', () => {
  const sel = buildingPropertiesToSelection({ id: 'way/3', height_m: 'null', footprint_area_m2: undefined,
    is_estimated: 'true', height_known: false });
  assert.equal(sel.height_m, null);
  assert.equal(sel.footprint_area_m2, null);
  assert.equal(sel.is_estimated, true);
  assert.equal('rooftop_area_m2' in sel || 'solar_suitability_score' in sel || 'estimated_capacity_kwp' in sel, false);
});

test('yeşil alan geometrileri aktarılır', () => {
  const g = normalizeLocationProfile(profile()).greenAreasGeoJson;
  assert.equal(g.features.length, 1);
  assert.equal(g.features[0].properties.categories, 'garden');
});

test('hızlı konum değişikliği: eski yanıt yok sayılır', async () => {
  const run = createLatestRequest();
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  const slow = run(() => gate);
  const fast = run(async () => 'yeni');
  release('eski');
  assert.deepEqual(await fast, { stale: false, value: 'yeni' });
  assert.equal((await slow).stale, true);
});

test('backend bağlantısı yoksa anlaşılır hata', async () => {
  const fetchImpl = async () => { throw new TypeError('Failed to fetch'); };
  await assert.rejects(getLocationProfile('http://127.0.0.1:9', 41, 32, { fetchImpl }),
    (err) => err.code === 'network' && /Backend bağlantısı kurulamadı/.test(err.message));
});

test('profil isteği include_geometry ile, simülasyon POST gövdesi doğru', async () => {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return { ok: true, json: async () => ({}) };
  };
  await getLocationProfile('http://127.0.0.1:8000/', 41.2049, 32.6277, { fetchImpl });
  assert.match(calls[0].url, /\/api\/location-profile\?latitude=41.2049&longitude=32.6277&include_geometry=true$/);
  await postSimulation('http://127.0.0.1:8000', { latitude: 41.2, longitude: 32.6, mode: 'tarim', changes: { pm25: { delta: -5 } } }, { fetchImpl });
  assert.equal(calls[1].init.method, 'POST');
  assert.deepEqual(JSON.parse(calls[1].init.body), { latitude: 41.2, longitude: 32.6, mode: 'tarim', changes: { pm25: { delta: -5 } } });
});

test('backend 422 hatası mesajıyla iletilir', async () => {
  const fetchImpl = async () => ({ ok: false, status: 422,
    json: async () => ({ error: { code: 'invalid_parameters', message: 'pm25: simulated value -5 outside the valid range' } }) });
  await assert.rejects(postSimulation('http://x', { latitude: 1, longitude: 1, changes: {} }, { fetchImpl }),
    (err) => err.status === 422 && err.code === 'invalid_parameters');
});

test('hava kalitesi: orijinal 110 m alan TEMSİLİ olarak, gerçek AQI ile çizilir', () => {
  const v = buildVisualLayersForCoordinate(32.6277, 41.2049, normalizeLocationProfile(profile()));
  const zone = v.zonesGeoJson.features[0].properties;
  assert.equal(zone.aqi, 43);
  assert.equal(zone.representative, true);
  assert.match(zone.label, /temsili/);
});

test('güneş senaryo zamanı açıkça etiketlenir, canlı veri değişmez', () => {
  const live = profile();
  live.shadow.timeline = [{ time_local: '2026-12-13T12:00:00+03:00', sun_elevation_deg: 24.88, sun_azimuth_deg: 181.2 }];
  live.solar_radiation.hourly_today = { time_local: ['2026-12-13T11:00', '2026-12-13T12:00'], ghi_wm2: [90, 97] };
  const scen = withSunScenario(live, 12);
  const t = normalizeLocationProfile(scen).telemetry;
  assert.equal(t.sun_elevation_deg, 24.88);
  assert.equal(t.solar_radiation_wm2, 97);
  assert.match(t.sun_scenario_time, /T12:00/);
  assert.equal(normalizeLocationProfile(live).telemetry.sun_elevation_deg, -56.31, 'canlı profil değişmedi');
  assert.equal(normalizeLocationProfile(live).telemetry.sun_scenario_time, null);
  assert.equal(buildVisualLayersForCoordinate(32.6277, 41.2049, normalizeLocationProfile(scen)).solarRaysGeoJson.features.length, 5);
  assert.equal(withSunScenario(profile(), 12).meta.sun_scenario, undefined, 'zaman çizelgesi yoksa senaryo yok');
});
