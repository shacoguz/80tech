export const FALLBACK_POLLUTION_POINTS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: false,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export const FALLBACK_SOLAR_RAYS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: false,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

// Metre cinsinden ofsetleri gerçek coğrafi koordinata çevirir (zoom seviyesinden bağımsız sabit mesafe)
function offsetMetersToLngLat(lng, lat, eastMeters, northMeters) {
  const mPerDegLat = 110540;
  const mPerDegLng = 111320 * Math.cos((lat * Math.PI) / 180) || 83000;
  return [
    Number((lng + eastMeters / mPerDegLng).toFixed(6)),
    Number((lat + northMeters / mPerDegLat).toFixed(6)),
  ];
}

export function createDirectionalRayCoords(
  lng,
  lat,
  bearingDeg,
  lengthMeters = 300,
  perpOffsetMeters = 0
) {
  const rad = (Number(bearingDeg) * Math.PI) / 180;
  const perpRad = rad + Math.PI / 2;
  const halfM = lengthMeters / 2;

  const shiftEast = Math.sin(perpRad) * perpOffsetMeters;
  const shiftNorth = Math.cos(perpRad) * perpOffsetMeters;

  const dxEast = Math.sin(rad) * halfM;
  const dyNorth = Math.cos(rad) * halfM;

  return [
    offsetMetersToLngLat(lng, lat, shiftEast - dxEast, shiftNorth - dyNorth),
    offsetMetersToLngLat(lng, lat, shiftEast + dxEast, shiftNorth + dyNorth),
  ];
}

// Gökyüzündeki güneşin konumundan zemine doğru 3D açıyla inen sabit mesafeli ışın koordinatı üretir
export function createSlantedSolarRayCoords(
  lng,
  lat,
  sunAzimuthDeg,
  sunElevationDeg,
  perpOffsetMeters = 0
) {
  const azRad = (Number(sunAzimuthDeg) * Math.PI) / 180;
  const perpRad = azRad + Math.PI / 2;
  // Yalnızca ışın UZUNLUĞU için görsel sınır (18-72°); yön gerçek azimuttur.
  const elevClamped = Math.max(18, Math.min(72, Number(sunElevationDeg)));
  const elevFactor = Math.cos((elevClamped * Math.PI) / 180);

  const toSunX = Math.sin(azRad);
  const toSunY = Math.cos(azRad);

  const perpX = Math.sin(perpRad);
  const perpY = Math.cos(perpRad);

  // Sabit gerçek dünya mesafesi (metre): gökyüzünde ~310m geriden başlayıp hedefin ~55m ilerisinde zemine iner
  const skyReachM = 310 * (0.72 + elevFactor * 0.65);
  const groundReachM = 55;

  const skyPerpM = perpOffsetMeters * 1.45;
  const groundPerpM = perpOffsetMeters * 0.72;

  const skyCoord = offsetMetersToLngLat(
    lng,
    lat,
    toSunX * skyReachM + perpX * skyPerpM,
    toSunY * skyReachM + perpY * skyPerpM
  );

  const groundCoord = offsetMetersToLngLat(
    lng,
    lat,
    -toSunX * groundReachM + perpX * groundPerpM,
    -toSunY * groundReachM + perpY * groundPerpM
  );

  return [skyCoord, groundCoord];
}

// Gökyüzünden zemine 3D açıyla inen sabit boyutlu hacimsel "ışık süzmesi" (fill-extrusion) geometrisini üretir
export function buildSolar3DVolumetricFeatures(solarRaysGeoJson, phase = 0) {
  const features = solarRaysGeoJson?.features;
  if (!Array.isArray(features) || features.length === 0) {
    return {
      haloGeoJson: { type: 'FeatureCollection', features: [] },
      beamsGeoJson: { type: 'FeatureCollection', features: [] },
      groundSpotsGeoJson: { type: 'FeatureCollection', features: [] },
    };
  }

  const haloFeatures = [];
  const beamFeatures = [];
  const spotFeatures = [];

  const maxAltM = 115;
  const segments = 12;
  const coreHalfM = 1.1;
  const haloHalfM = 3.2;

  features.forEach((ray, rayIdx) => {
    const coords = ray?.geometry?.coordinates;
    if (!Array.isArray(coords) || coords.length < 2) return;

    const skyPt = coords[0];
    const groundPt = coords[coords.length - 1];
    const midLat = (skyPt[1] + groundPt[1]) / 2;
    const latCorr = Math.cos((midLat * Math.PI) / 180) || 0.75;

    const dLng = groundPt[0] - skyPt[0];
    const dLat = groundPt[1] - skyPt[1];

    const vx = dLng * 111320 * latCorr;
    const vy = dLat * 110540;
    const vLen = Math.hypot(vx, vy) || 1;

    const px = -vy / vLen;
    const py = vx / vLen;

    const coreWLng = (px * coreHalfM) / (111320 * latCorr);
    const coreWLat = (py * coreHalfM) / 110540;

    const haloWLng = (px * haloHalfM) / (111320 * latCorr);
    const haloWLat = (py * haloHalfM) / 110540;

    const rayPhase = (phase + rayIdx * 0.16) % 1;

    for (let s = 0; s < segments; s++) {
      const t0 = s / segments;
      const t1 = (s + 1) / segments;
      const t1Overlap = Math.min(1, t1 + 0.015);
      const tMid = (t0 + t1) / 2;

      const c0Lng = skyPt[0] + dLng * t0;
      const c0Lat = skyPt[1] + dLat * t0;
      const c1Lng = skyPt[0] + dLng * t1Overlap;
      const c1Lat = skyPt[1] + dLat * t1Overlap;

      const baseM = Number(Math.max(0, (1 - t1) * maxAltM).toFixed(2));
      const heightM = Number(Math.max(baseM + 1.4, (1 - t0) * maxAltM).toFixed(2));

      const w1 = Math.pow(0.5 + 0.5 * Math.cos((tMid - rayPhase) * Math.PI * 2), 2.2);
      const w2 = Math.pow(
        0.5 + 0.5 * Math.cos((tMid - rayPhase + 0.5) * Math.PI * 2),
        2.2
      );
      const shimmer = Math.max(w1, w2 * 0.65);

      const envelope = 0.42 + 0.58 * Math.sin(tMid * Math.PI * 0.85);
      const alpha = Number(Math.min(0.84, (0.14 + shimmer * 0.68) * envelope).toFixed(3));

      const r = Math.round(251 + shimmer * 3);
      const g = Math.round(191 + shimmer * 58);
      const b = Math.round(36 + shimmer * 159);

      beamFeatures.push({
        type: 'Feature',
        properties: {
          id: `solar-3d-beam-${rayIdx}-${s}`,
          base_m: baseM,
          height_m: heightM,
          beam_color: `rgba(${r}, ${g}, ${b}, ${alpha})`,
        },
        geometry: {
          type: 'Polygon',
          coordinates: [
            [
              [c0Lng - coreWLng, c0Lat - coreWLat],
              [c0Lng + coreWLng, c0Lat + coreWLat],
              [c1Lng + coreWLng, c1Lat + coreWLat],
              [c1Lng - coreWLng, c1Lat - coreWLat],
              [c0Lng - coreWLng, c0Lat - coreWLat],
            ],
          ],
        },
      });

      haloFeatures.push({
        type: 'Feature',
        properties: {
          id: `solar-3d-halo-${rayIdx}-${s}`,
          base_m: baseM,
          height_m: heightM,
        },
        geometry: {
          type: 'Polygon',
          coordinates: [
            [
              [c0Lng - haloWLng, c0Lat - haloWLat],
              [c0Lng + haloWLng, c0Lat + haloWLat],
              [c1Lng + haloWLng, c1Lat + haloWLat],
              [c1Lng - haloWLng, c1Lat - haloWLat],
              [c0Lng - haloWLng, c0Lat - haloWLat],
            ],
          ],
        },
      });
    }

    spotFeatures.push({
      type: 'Feature',
      properties: {
        id: `solar-ground-spot-${rayIdx}`,
        is_primary: Boolean(ray?.properties?.is_primary),
      },
      geometry: {
        type: 'Point',
        coordinates: groundPt,
      },
    });
  });

  return {
    haloGeoJson: { type: 'FeatureCollection', features: haloFeatures },
    beamsGeoJson: { type: 'FeatureCollection', features: beamFeatures },
    groundSpotsGeoJson: { type: 'FeatureCollection', features: spotFeatures },
  };
}

// Sabit gerçek dünya mesafeli (metre) Windy tarzı kavisli rüzgâr akış çizgisi üretir
export function createWindyStreamlineCoords(
  lng,
  lat,
  bearingDeg,
  lengthMeters = 340,
  perpOffsetMeters = 0,
  wavePhase = 0,
  segments = 18
) {
  const rad = (Number(bearingDeg) * Math.PI) / 180;
  const perpRad = rad + Math.PI / 2;

  const dirX = Math.sin(rad);
  const dirY = Math.cos(rad);
  const perpX = Math.sin(perpRad);
  const perpY = Math.cos(perpRad);

  const waveAmpM = lengthMeters * 0.065;
  const coords = [];

  for (let i = 0; i <= segments; i++) {
    const t = i / segments;
    const alongM = (t - 0.5) * lengthMeters;
    const waveM = Math.sin(t * Math.PI * 1.6 + wavePhase) * waveAmpM;
    const totalPerpM = perpOffsetMeters + waveM;

    coords.push(
      offsetMetersToLngLat(
        lng,
        lat,
        dirX * alongM + perpX * totalPerpM,
        dirY * alongM + perpY * totalPerpM
      )
    );
  }

  return coords;
}

// Sabit metre yarıçaplı gerçek dairesel poligon üretir
export function createCirclePolygonCoords(lng, lat, radiusMeters = 110, steps = 36) {
  const ring = [];
  for (let i = 0; i <= steps; i++) {
    const angle = (i / steps) * 2 * Math.PI;
    const eastM = Math.cos(angle) * radiusMeters;
    const northM = Math.sin(angle) * radiusMeters;
    ring.push(offsetMetersToLngLat(lng, lat, eastM, northM));
  }
  return [ring];
}

// Windy tarzı akan rüzgâr izlerini hesaplar
export function computeAnimatedWindParticles(windCorridorsGeoJson, phase = 0) {
  const features = windCorridorsGeoJson?.features;
  if (!Array.isArray(features) || features.length === 0) {
    return { type: 'FeatureCollection', features: [] };
  }

  const particleFeatures = [];
  const streakLength = 0.34;

  features.forEach((stream, idx) => {
    const pts = stream?.geometry?.coordinates;
    if (!Array.isArray(pts) || pts.length < 4) return;

    const staggeredPhase = (phase + idx * 0.21) % 1;
    const headPos = staggeredPhase * (1 + streakLength);
    const tailPos = headPos - streakLength;

    const clampedStart = Math.max(0, tailPos);
    const clampedEnd = Math.min(1, headPos);
    if (clampedEnd - clampedStart <= 0.03) return;

    const maxIdx = pts.length - 1;
    const startIndex = Math.floor(clampedStart * maxIdx);
    const endIndex = Math.ceil(clampedEnd * maxIdx);
    const slice = pts.slice(startIndex, endIndex + 1);

    if (slice.length >= 2) {
      particleFeatures.push({
        type: 'Feature',
        properties: { id: `wind-particle-${idx}` },
        geometry: { type: 'LineString', coordinates: slice },
      });
    }
  });

  return { type: 'FeatureCollection', features: particleFeatures };
}

// Zemin kılavuz çizgisi üzerindeki ince ışık süzmesi parıltısını hesaplar
export function computeAnimatedSolarParticles(solarRaysGeoJson, phase = 0) {
  const features = solarRaysGeoJson?.features;
  if (!Array.isArray(features) || features.length === 0) {
    return { type: 'FeatureCollection', features: [] };
  }

  const particleFeatures = [];
  const pulseLen = 0.38;

  features.forEach((ray, idx) => {
    const coords = ray?.geometry?.coordinates;
    if (!Array.isArray(coords) || coords.length < 2) return;

    const p0 = coords[0];
    const p1 = coords[coords.length - 1];

    const staggeredPhase = (phase + idx * 0.16) % 1;
    const head = staggeredPhase * (1 + pulseLen);
    const tail = head - pulseLen;

    const t0 = Math.max(0, Math.min(1, tail));
    const t1 = Math.max(0, Math.min(1, head));
    if (t1 - t0 <= 0.03) return;

    const startPt = [
      p0[0] + (p1[0] - p0[0]) * t0,
      p0[1] + (p1[1] - p0[1]) * t0,
    ];
    const endPt = [
      p0[0] + (p1[0] - p0[0]) * t1,
      p0[1] + (p1[1] - p0[1]) * t1,
    ];

    particleFeatures.push({
      type: 'Feature',
      properties: { id: `solar-pulse-${idx}` },
      geometry: {
        type: 'LineString',
        coordinates: [startPt, endPt],
      },
    });
  });

  return {
    type: 'FeatureCollection',
    features: particleFeatures,
  };
}

// ---------------------------------------------------------------------------------------------
// CityCo backend bağlantısı: gerçek veri dönüşümü. Eksik veri null kalır; hiçbir değer uydurulmaz.
// ---------------------------------------------------------------------------------------------

const NO_DATA = null;

function num(value) {
  if (value === null || value === undefined || value === '') return NO_DATA;
  const n = Number(value);
  return Number.isFinite(n) ? n : NO_DATA; // 0 gerçek bir değerdir (ör. gece ışınımı)
}

function pick(obj, path) {
  return path.split('.').reduce((acc, key) => (acc == null ? undefined : acc[key]), obj);
}

function firstNum(obj, ...paths) {
  for (const p of paths) {
    const v = num(pick(obj, p));
    if (v !== NO_DATA) return v;
  }
  return NO_DATA;
}

/** Meteorolojik rüzgâr yönü (rüzgârın GELDİĞİ yön) -> akış animasyonunun GİTTİĞİ yön. */
export function windFlowBearingDeg(windDirectionDeg) {
  const d = num(windDirectionDeg);
  return d === NO_DATA ? NO_DATA : (d + 180) % 360;
}

function blockOk(profile, name) {
  const status = pick(profile, `details.blocks.${name}.status`);
  return status === undefined || status === 'ok' || status === 'partial';
}

export function isLocationProfile(payload) {
  return Boolean(payload && typeof payload === 'object' && payload.details?.blocks && 'environment' in payload);
}

function buildingId(b) {
  return `${b.osm_type || 'way'}/${b.osm_id}`;
}

/** /api/location-profile (include_geometry=true) binaları -> MapLibre GeoJSON (düz özellikler). */
export function buildingsFromProfile(profile) {
  const block = profile?.buildings;
  const list = [...(block?.nearby_buildings || [])];
  const selected = block?.selected_building;
  if (selected && !list.some((b) => b.osm_id === selected.osm_id)) list.unshift(selected);
  const features = list
    .filter((b) => b?.geometry && b.osm_id != null)
    .map((b) => {
      const h = b.height || {};
      const recorded = num(h.height_m);
      const estimated = num(h.estimated_height_m);
      const isEstimated = h.is_estimated === true || (recorded === NO_DATA && estimated !== NO_DATA);
      const renderHeight = recorded ?? estimated; // ikisi de yoksa düz taban (yükseklik uydurulmaz)
      return {
        type: 'Feature',
        id: undefined,
        properties: {
          id: buildingId(b),
          osm_id: b.osm_id,
          osm_type: b.osm_type || null,
          osm_url: b.osm_url || null,
          name: b.name ?? null,
          building_type: b.building_type ?? null,
          height_m: recorded,
          estimated_height_m: estimated,
          render_height_m: renderHeight ?? 0,
          height_known: renderHeight !== NO_DATA,
          is_estimated: isEstimated,
          height_source: h.height_source ?? null,
          levels: num(b.levels),
          estimated_levels: num(h.estimated_levels),
          min_height_m: num(b.min_height_m),
          footprint_area_m2: num(b.footprint_area_m2),
          is_selected_point_building: Boolean(selected && selected.osm_id === b.osm_id),
          source: 'OpenStreetMap (CityCo backend)',
        },
        geometry: b.geometry,
      };
    });
  return {
    meta: { source: 'CityCo backend /api/location-profile (OpenStreetMap)', is_mock: false, is_simulated: false,
      timestamp: profile?.meta?.timestamp ?? null },
    type: 'FeatureCollection',
    features,
    truncated: Boolean(block?.summary?.nearby_truncated),
  };
}

/** Backend yeşil alan geometrileri (OSM kayıtlı, analiz dairesine kırpılmış). */
export function greenAreasFromProfile(profile) {
  const features = (profile?.green_spaces?.features || [])
    .filter((f) => f?.geometry)
    .map((f) => ({
      type: 'Feature',
      properties: {
        id: `${f.osm_type}/${f.osm_id}`,
        name: f.name ?? null,
        categories: (f.categories || []).join(', '),
        area_in_circle_m2: num(f.area_in_circle_m2),
        source: 'OpenStreetMap (kayıtlı yeşil alan)',
      },
      geometry: f.geometry,
    }));
  return { meta: { source: 'CityCo backend /api/location-profile (OSM)', is_mock: false, is_simulated: false },
    type: 'FeatureCollection', features };
}

/** Tüm panel değerleri: yalnızca backend alanları, eksikse null. */
export function telemetryFromProfile(profile) {
  const lat = num(profile?.location?.latitude);
  const lng = num(profile?.location?.longitude);
  const env = blockOk(profile, 'environment') ? profile.environment || {} : {};
  const air = blockOk(profile, 'air_quality') ? profile.air_quality || {} : {};
  const sr = blockOk(profile, 'solar_radiation') ? profile.solar_radiation || {} : {};
  const sh = blockOk(profile, 'shadow') ? profile.shadow || {} : {};
  const green = blockOk(profile, 'green_spaces') ? profile.green_spaces || {} : {};
  const dens = blockOk(profile, 'urban_density') ? profile.urban_density || {} : {};
  const elevation = num(sr.sun?.elevation_deg);
  const windDir = num(env.wind_direction_deg);
  return {
    latitude: lat,
    longitude: lng,
    // hava kalitesi (CAMS model, Avrupa AQI)
    aqi: firstNum({ air, env }, 'air.aqi', 'env.aqi'),
    aqi_category: air.aqi_category ?? null,
    pm25: firstNum({ air, env }, 'air.pm25', 'env.pm25'),
    pm10: firstNum({ air, env }, 'air.pm10', 'env.pm10'),
    no2: firstNum({ air, env }, 'air.no2', 'env.no2'),
    o3: num(air.o3),
    so2: num(air.so2),
    co_ugm3: num(air.co),
    dust_ugm3: num(air.dust),
    // hava
    temperature_c: num(env.temperature_c),
    humidity_pct: num(env.humidity_pct),
    wind_speed_ms: num(env.wind_speed_ms),
    wind_direction_deg: windDir,
    wind_flow_bearing_deg: windFlowBearingDeg(windDir),
    // güneş
    solar_radiation_wm2: firstNum({ sr, env }, 'sr.now.ghi_wm2', 'env.solar_radiation_wm2'),
    sun_azimuth_deg: num(sr.sun?.azimuth_deg),
    sun_elevation_deg: elevation,
    sun_above_horizon: elevation === NO_DATA ? null : (sr.sun?.is_above_horizon ?? elevation > 0),
    sunrise_local: sr.sun?.sunrise_local ?? null,
    sunset_local: sr.sun?.sunset_local ?? null,
    daily_ghi_kwh_m2: num(sr.today?.ghi_total_kwh_m2),
    sunshine_duration_h: num(sr.today?.sunshine_duration_h),
    daylight_duration_h: num(sr.today?.daylight_duration_h ?? sr.sun?.daylight_duration_h),
    annual_ghi_kwh_m2: num(sr.long_term?.annual_ghi_kwh_m2),
    long_term_period: sr.long_term?.period ?? null,
    // gölge (geometrik simülasyon)
    sun_access_h: num(sh.daily?.sun_access_h),
    building_shade_h: num(sh.daily?.building_shade_h),
    shade_ratio: num(sh.daily?.shade_ratio),
    shade_h_only_estimated_heights: num(sh.daily?.shade_h_only_estimated_heights),
    is_shaded_now: sh.instant?.is_shaded ?? null,
    shadow_status: sh.data_quality?.result_status ?? null,
    // yeşil alan ve yapılaşma
    green_ratio_pct: num(green.green_ratio_percent),
    green_area_m2: num(green.green_area_m2),
    nearest_park_m: num(green.nearest_park_distance_m),
    nearest_green_m: num(green.nearest_green_distance_m),
    building_count: num(dens.building_count),
    buildings_per_ha: num(dens.buildings_per_ha),
    built_up_ratio_pct: num(dens.built_up_ratio_percent),
    average_height_m: num(dens.average_height_m),
    urban_classification: dens.classification ?? null,
    analysis_radius_m: num(green.analysis_radius_m ?? dens.analysis_radius_m),
    // etiketler
    source: profile?.meta?.source ?? null,
    is_mock: Boolean(profile?.meta?.is_mock),
    is_simulated: false, // gösterilen değerler senaryo değildir (gölge geometrik simülasyondur: shadow_kind)
    shadow_kind: 'geometric_simulation',
    air_quality_kind: 'CAMS model (istasyon ölçümü değil)',
    timestamp: profile?.meta?.timestamp ?? null,
    profile_status: profile?.details?.status ?? null,
    sun_scenario_time: profile?.meta?.sun_scenario?.time_local ?? null,
  };
}

/**
 * Görsel test için açıkça etiketli SENARYO zamanı: güneş konumu backend'in bugünkü gölge zaman
 * çizelgesinden (NOAA hesabı), ışınım saatlik model değerinden alınır. Canlı veri değildir;
 * meta.sun_scenario ile işaretlenir. Saat bulunamazsa profil değişmeden döner.
 */
export function withSunScenario(profile, hour = 12) {
  if (!isLocationProfile(profile)) return profile;
  const hh = String(hour).padStart(2, '0');
  const step = (profile.shadow?.timeline || []).find((t) => String(t.time_local || '').slice(11, 16) === `${hh}:00`);
  if (!step || num(step.sun_elevation_deg) === NO_DATA) return profile;
  const hourly = profile.solar_radiation?.hourly_today || {};
  const idx = (hourly.time_local || []).findIndex((t) => String(t).slice(11, 13) === hh);
  const sr = profile.solar_radiation || {};
  return {
    ...profile,
    meta: { ...profile.meta, sun_scenario: { time_local: step.time_local, note: 'Senaryo zamanı — canlı değil' } },
    solar_radiation: {
      ...sr,
      sun: { ...sr.sun, elevation_deg: step.sun_elevation_deg, azimuth_deg: step.sun_azimuth_deg,
        is_above_horizon: step.sun_elevation_deg > 0 },
      now: { ...sr.now, ghi_wm2: idx >= 0 ? num(hourly.ghi_wm2?.[idx]) : NO_DATA },
    },
  };
}

/** Birleşik profil -> DigitalTwin'in kullandığı normalize yapı. */
export function normalizeLocationProfile(profile) {
  if (!isLocationProfile(profile)) return null;
  const telemetry = telemetryFromProfile(profile);
  return {
    kind: 'location_profile',
    meta: {
      source: profile.meta?.source || 'CityCo backend',
      is_mock: Boolean(profile.meta?.is_mock),
      is_simulated: false,
      timestamp: profile.meta?.timestamp ?? null,
    },
    point: telemetry.latitude == null ? null : { latitude: telemetry.latitude, longitude: telemetry.longitude },
    telemetry,
    buildingsGeoJson: buildingsFromProfile(profile),
    greenAreasGeoJson: greenAreasFromProfile(profile),
    selectedBuildingId: profile.buildings?.selected_building ? buildingId(profile.buildings.selected_building) : null,
    analysisRadiusM: telemetry.analysis_radius_m,
  };
}

/**
 * Harici veri normalizasyonu. /api/location-profile yanıtı doğrudan tanınır. Diğer biçimlerde
 * (GeoJSON / dizi) eksik alanlar null kalır; varsayılan değer uydurulmaz.
 */
export function normalizeExternalEnvironmentData(rawPayload) {
  if (!rawPayload || typeof rawPayload !== 'object') return null;
  if (isLocationProfile(rawPayload)) return normalizeLocationProfile(rawPayload);

  const meta = {
    source: rawPayload.source || rawPayload.meta?.source || null,
    is_mock: Boolean(rawPayload.is_mock ?? rawPayload.meta?.is_mock),
    is_simulated: Boolean(rawPayload.is_simulated ?? rawPayload.meta?.is_simulated),
    timestamp: rawPayload.timestamp || rawPayload.updated_at || rawPayload.meta?.timestamp || null,
  };
  const result = { kind: 'generic', meta, telemetry: null };

  const first = (list) => (Array.isArray(list) && list.length ? list[0] : null);
  const p = first(rawPayload.air_pollution || rawPayload.pollution || rawPayload.stations || rawPayload.aqi_data) || {};
  const w = first(rawPayload.wind_flow || rawPayload.wind || rawPayload.wind_corridors) || {};
  const s = first(rawPayload.solar_radiation || rawPayload.solar || rawPayload.solar_rays) || {};
  const lat = num(p.latitude ?? p.lat ?? w.latitude ?? w.lat ?? s.latitude ?? s.lat);
  const lng = num(p.longitude ?? p.lon ?? p.lng ?? w.longitude ?? w.lon ?? s.longitude ?? s.lon);
  const windDir = num(w.wind_direction_deg ?? w.wind_direction_10m ?? w.direction);
  const elevation = num(s.sun_elevation_deg ?? s.elevation);
  result.point = lat == null || lng == null ? null : { latitude: lat, longitude: lng };
  result.telemetry = {
    latitude: lat,
    longitude: lng,
    aqi: num(p.aqi ?? p.european_aqi),
    pm25: num(p.pm25 ?? p.pm2_5),
    pm10: num(p.pm10),
    no2: num(p.no2 ?? p.nitrogen_dioxide),
    wind_speed_ms: num(w.wind_speed_ms ?? w.wind_speed_10m ?? w.speed),
    wind_direction_deg: windDir,
    wind_flow_bearing_deg: windFlowBearingDeg(windDir),
    solar_radiation_wm2: num(s.solar_radiation_wm2 ?? s.shortwave_radiation ?? s.ghi),
    sun_azimuth_deg: num(s.sun_azimuth_deg ?? s.azimuth),
    sun_elevation_deg: elevation,
    sun_above_horizon: elevation == null ? null : elevation > 0,
    source: meta.source,
    is_mock: meta.is_mock,
    is_simulated: meta.is_simulated,
    timestamp: meta.timestamp,
  };
  return result;
}

const EMPTY_TELEMETRY_KEYS = [
  'aqi', 'pm25', 'pm10', 'no2', 'wind_speed_ms', 'wind_direction_deg', 'wind_flow_bearing_deg',
  'solar_radiation_wm2', 'sun_azimuth_deg', 'sun_elevation_deg', 'sun_above_horizon',
];

function emptyCollection(meta) {
  return { meta, type: 'FeatureCollection', features: [] };
}

/**
 * Seçili koordinat için görsel katmanlar. Yalnızca normalize edilmiş gerçek veriden üretilir;
 * veri yoksa ilgili katman boş kalır. isSimulated değerleri DEĞİŞTİRMEZ (senaryolar /api/simulate ile).
 */
export function buildVisualLayersForCoordinate(lng, lat, externalNormalized = null, isSimulated = false) {
  const t = externalNormalized?.telemetry || {};
  const value = (key) => (t[key] === undefined ? null : t[key]);
  const meta = {
    source: externalNormalized?.meta?.source ?? null,
    is_mock: Boolean(externalNormalized?.meta?.is_mock),
    is_simulated: false,
    timestamp: externalNormalized?.meta?.timestamp ?? null,
  };

  const aqi = value('aqi');
  const pm25 = value('pm25');
  const windSpeed = value('wind_speed_ms');
  const windDir = value('wind_direction_deg');
  const flowBearing = windFlowBearingDeg(windDir);
  const sunAz = value('sun_azimuth_deg');
  const sunEl = value('sun_elevation_deg');
  const sunUp = sunEl != null && sunEl > 0 && t.sun_above_horizon !== false;

  // Hava kalitesi: tek temsili işaretçi (CAMS model ızgara değeri; yerel ölçüm dairesi çizilmez)
  const pollutionPointsGeoJson = aqi == null && pm25 == null ? emptyCollection(meta) : {
    meta,
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: {
        id: 'air-quality-model-marker',
        aqi, pm25, pm10: value('pm10'), no2: value('no2'),
        label: 'CAMS model (temsili)', latitude: lat, longitude: lng,
      },
      geometry: { type: 'Point', coordinates: [lng, lat] },
    }],
  };

  // Rüzgâr: model hız/yönü; akış, rüzgârın gittiği yöne çizilir. Bina çevresi akış simülasyonu DEĞİLDİR.
  const windOffsetsMeters = [-80, -48, -16, 16, 48, 80];
  const windCorridorsGeoJson = windSpeed == null || flowBearing == null ? emptyCollection(meta) : {
    meta,
    type: 'FeatureCollection',
    features: windOffsetsMeters.map((offsetM, idx) => ({
      type: 'Feature',
      properties: {
        id: `wind-stream-${idx}`,
        wind_speed_ms: windSpeed,
        wind_direction_deg: windDir,
        wind_flow_bearing_deg: flowBearing,
        is_primary: idx === 2,
        latitude: lat,
        longitude: lng,
      },
      geometry: {
        type: 'LineString',
        coordinates: createWindyStreamlineCoords(lng, lat, flowBearing, 340, offsetM,
          idx * 0.45, 18),
      },
    })),
  };

  // Güneş: gerçek azimut/yükseklik; güneş ufkun altındaysa ışın çizilmez.
  const solarOffsetsMeters = [-60, -30, 0, 30, 60];
  const solarRaysGeoJson = !sunUp || sunAz == null ? emptyCollection(meta) : {
    meta,
    type: 'FeatureCollection',
    features: solarOffsetsMeters.map((offsetM, idx) => ({
      type: 'Feature',
      properties: {
        id: `solar-ray-${idx}`,
        solar_radiation_wm2: value('solar_radiation_wm2'),
        sun_azimuth_deg: sunAz,
        sun_elevation_deg: sunEl,
        is_primary: idx === 2,
        latitude: lat,
        longitude: lng,
      },
      geometry: {
        type: 'LineString',
        coordinates: createSlantedSolarRayCoords(lng, lat, sunAz, sunEl, offsetM),
      },
    })),
  };

  const volumetric3D = buildSolar3DVolumetricFeatures(solarRaysGeoJson, 0);
  const telemetry = { ...Object.fromEntries(EMPTY_TELEMETRY_KEYS.map((k) => [k, null])), ...t };

  return {
    telemetry: {
      ...telemetry,
      latitude: lat,
      longitude: lng,
      wind_flow_bearing_deg: flowBearing,
      sun_rays_visible: sunUp && sunAz != null,
      source: meta.source,
      is_mock: meta.is_mock,
      is_simulated: false,
      simulation_mode_ui: Boolean(isSimulated),
      has_data: Boolean(externalNormalized?.telemetry),
    },
    // Orijinal 110 m'lik görsel alan: CAMS model değerinin TEMSİLİ gösterimi (yerel ölçüm değildir).
    zonesGeoJson: aqi == null ? emptyCollection(meta) : {
      meta,
      type: 'FeatureCollection',
      features: [{
        type: 'Feature',
        properties: { id: 'air-quality-representative-area', aqi, pm25, radius_m: 110, representative: true,
          label: 'CAMS model (temsili alan)', latitude: lat, longitude: lng },
        geometry: { type: 'Polygon', coordinates: createCirclePolygonCoords(lng, lat, 110, 36) },
      }],
    },
    pollutionPointsGeoJson,
    windCorridorsGeoJson,
    solarRaysGeoJson,
    solar3DHaloGeoJson: volumetric3D.haloGeoJson,
    solar3DBeamsGeoJson: volumetric3D.beamsGeoJson,
    solarGroundSpotsGeoJson: volumetric3D.groundSpotsGeoJson,
  };
}
