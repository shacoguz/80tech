export const FALLBACK_POLLUTION_POINTS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: true,
    is_simulated: false,
    timestamp: null,
  },
  type: 'FeatureCollection',
  features: [],
};

export const FALLBACK_SOLAR_RAYS_GEOJSON = {
  meta: {
    source: 'UserCoordinateSelection',
    is_mock: true,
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
  const rad = (Number(bearingDeg || 45) * Math.PI) / 180;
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
  sunAzimuthDeg = 215,
  sunElevationDeg = 38,
  perpOffsetMeters = 0
) {
  const azRad = (Number(sunAzimuthDeg || 215) * Math.PI) / 180;
  const perpRad = azRad + Math.PI / 2;
  const elevClamped = Math.max(18, Math.min(72, Number(sunElevationDeg || 38)));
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
  const rad = (Number(bearingDeg || 45) * Math.PI) / 180;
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

export function normalizeExternalEnvironmentData(rawPayload) {
  if (!rawPayload || typeof rawPayload !== 'object') return null;

  const sourceName =
    rawPayload.source ||
    rawPayload.meta?.source ||
    'DataModule Harici Veri Entegrasyonu';
  const timestamp =
    rawPayload.timestamp ||
    rawPayload.updated_at ||
    rawPayload.meta?.timestamp ||
    new Date().toISOString();

  const meta = {
    source: sourceName,
    is_mock: false,
    is_simulated: Boolean(rawPayload.is_simulated),
    timestamp,
  };

  const result = {
    meta,
    zonesGeoJson: null,
    pollutionPointsGeoJson: null,
    windCorridorsGeoJson: null,
    solarRaysGeoJson: null,
  };

  if (rawPayload.type === 'FeatureCollection' && Array.isArray(rawPayload.features)) {
    const polygons = rawPayload.features.filter((f) => f.geometry?.type === 'Polygon');
    const points = rawPayload.features.filter((f) => f.geometry?.type === 'Point');
    const lines = rawPayload.features.filter((f) => f.geometry?.type === 'LineString');

    if (polygons.length > 0) {
      result.zonesGeoJson = { meta, type: 'FeatureCollection', features: polygons };
    }
    if (points.length > 0) {
      result.pollutionPointsGeoJson = { meta, type: 'FeatureCollection', features: points };
    }
    if (lines.length > 0) {
      result.windCorridorsGeoJson = { meta, type: 'FeatureCollection', features: lines };
    }
    return result;
  }

  const rawPollution =
    rawPayload.air_pollution ||
    rawPayload.pollution ||
    rawPayload.stations ||
    rawPayload.aqi_data;

  if (Array.isArray(rawPollution) && rawPollution.length > 0) {
    result.pollutionPointsGeoJson = {
      meta,
      type: 'FeatureCollection',
      features: rawPollution
        .filter((item) => item && item.latitude != null && item.longitude != null)
        .map((item, idx) => {
          const lng = Number(item.longitude ?? item.lon ?? item.lng);
          const lat = Number(item.latitude ?? item.lat);
          const aqi = Number(item.aqi ?? item.european_aqi ?? item.us_aqi ?? 85);
          const pm25 = Number(item.pm25 ?? item.pm2_5 ?? Math.round(aqi * 0.35));
          const pm10 = Number(item.pm10 ?? Math.round(pm25 * 1.55));
          const no2 = Number(item.no2 ?? item.nitrogen_dioxide ?? 24);
          return {
            type: 'Feature',
            properties: {
              id: item.id || `ext-aqi-${idx}`,
              aqi,
              pm25,
              pm10,
              no2,
              latitude: lat,
              longitude: lng,
            },
            geometry: {
              type: 'Point',
              coordinates: [lng, lat],
            },
          };
        }),
    };
  }

  const rawWind =
    rawPayload.wind_flow ||
    rawPayload.wind ||
    rawPayload.wind_corridors;

  if (rawWind?.type === 'FeatureCollection') {
    result.windCorridorsGeoJson = { ...rawWind, meta };
  } else if (Array.isArray(rawWind) && rawWind.length > 0) {
    result.windCorridorsGeoJson = {
      meta,
      type: 'FeatureCollection',
      features: rawWind
        .filter((item) => item && (item.coordinates || (item.latitude != null && item.longitude != null)))
        .map((item, idx) => {
          const speed = Number(item.wind_speed_ms ?? item.wind_speed_10m ?? item.speed ?? 2.8);
          const dir = Number(item.wind_direction_deg ?? item.wind_direction_10m ?? item.direction ?? 45);
          const lng = Number(item.longitude ?? item.lon ?? item.lng ?? 32.638);
          const lat = Number(item.latitude ?? item.lat ?? 41.206);
          const coords = Array.isArray(item.coordinates)
            ? item.coordinates
            : createWindyStreamlineCoords(lng, lat, dir, 340);

          return {
            type: 'Feature',
            properties: {
              id: item.id || `ext-wind-${idx}`,
              wind_speed_ms: speed,
              wind_direction_deg: dir,
              is_primary: true,
              latitude: lat,
              longitude: lng,
            },
            geometry: {
              type: 'LineString',
              coordinates: coords,
            },
          };
        }),
    };
  }

  const rawSolar =
    rawPayload.solar_radiation ||
    rawPayload.solar ||
    rawPayload.solar_rays;

  if (rawSolar?.type === 'FeatureCollection') {
    result.solarRaysGeoJson = { ...rawSolar, meta };
  } else if (Array.isArray(rawSolar) && rawSolar.length > 0) {
    result.solarRaysGeoJson = {
      meta,
      type: 'FeatureCollection',
      features: rawSolar
        .filter((item) => item && (item.coordinates || (item.latitude != null && item.longitude != null)))
        .map((item, idx) => {
          const wm2 = Number(
            item.solar_radiation_wm2 ??
              item.shortwave_radiation ??
              item.direct_radiation ??
              item.ghi ??
              780
          );
          const uv = Number(item.uv_index ?? Number((wm2 / 130).toFixed(1)));
          const azimuth = Number(item.sun_azimuth_deg ?? item.azimuth ?? 215);
          const elevation = Number(item.sun_elevation_deg ?? item.elevation ?? 38);
          const lng = Number(item.longitude ?? item.lon ?? item.lng ?? 32.638);
          const lat = Number(item.latitude ?? item.lat ?? 41.206);
          const coords = Array.isArray(item.coordinates)
            ? item.coordinates
            : createSlantedSolarRayCoords(lng, lat, azimuth, elevation, 0);

          return {
            type: 'Feature',
            properties: {
              id: item.id || `ext-solar-${idx}`,
              solar_radiation_wm2: wm2,
              uv_index: uv,
              sun_azimuth_deg: azimuth,
              sun_elevation_deg: elevation,
              is_primary: true,
              latitude: lat,
              longitude: lng,
            },
            geometry: {
              type: 'LineString',
              coordinates: coords,
            },
          };
        }),
    };
  }

  return result;
}

export function buildVisualLayersForCoordinate(
  lng,
  lat,
  externalNormalized = null,
  isSimulated = false
) {
  const seed = Math.abs(Math.round((lat * 10000 + lng * 10000) % 100));

  const extPollution = externalNormalized?.pollutionPointsGeoJson?.features?.[0]?.properties;
  const extWind = externalNormalized?.windCorridorsGeoJson?.features?.[0]?.properties;
  const extSolar = externalNormalized?.solarRaysGeoJson?.features?.[0]?.properties;

  const baseAqi = extPollution?.aqi ?? 78 + (seed % 56);
  const aqi = isSimulated ? Math.max(40, Math.round(baseAqi * 0.74)) : baseAqi;
  const pm25 = extPollution?.pm25 ?? Number((aqi * 0.34).toFixed(1));
  const pm10 = extPollution?.pm10 ?? Number((pm25 * 1.55).toFixed(1));
  const no2 = extPollution?.no2 ?? Number((18 + (seed % 22)).toFixed(1));

  const windSpeed = extWind?.wind_speed_ms ?? Number((2.4 + (seed % 24) / 10).toFixed(1));
  const windDir = extWind?.wind_direction_deg ?? (42 + (seed % 35));

  const solarWm2 = extSolar?.solar_radiation_wm2 ?? (755 + (seed % 90));
  const uvIndex = extSolar?.uv_index ?? Number((solarWm2 / 130).toFixed(1));
  const sunAzimuth = extSolar?.sun_azimuth_deg ?? (195 + (seed % 35));
  const sunElevation = extSolar?.sun_elevation_deg ?? 38;

  const hasExternal = Boolean(externalNormalized && !externalNormalized.meta?.is_mock);
  const meta = {
    source: hasExternal ? externalNormalized.meta.source : 'SelectedCoordinateVisuals',
    is_mock: !hasExternal,
    is_simulated: Boolean(isSimulated),
    timestamp: new Date().toISOString(),
  };

  // 1. Sabit 110m Yarıçaplı Hava Kirliliği Alanı (Harita uzaklaşınca büyümez)
  const zonesGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: {
          id: 'pollution-compact-area',
          aqi,
          pm25,
          radius_m: 110,
          latitude: lat,
          longitude: lng,
        },
        geometry: {
          type: 'Polygon',
          coordinates: createCirclePolygonCoords(lng, lat, 110, 36),
        },
      },
    ],
  };

  const pollutionPointsGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: {
          id: 'pollution-center-point',
          aqi,
          pm25,
          pm10,
          no2,
          latitude: lat,
          longitude: lng,
        },
        geometry: {
          type: 'Point',
          coordinates: [lng, lat],
        },
      },
    ],
  };

  // 2. Sabit 340m x 160m Rüzgâr Akış Koridoru (Harita uzaklaşınca büyümez)
  const windOffsetsMeters = [-80, -48, -16, 16, 48, 80];
  const windCorridorsGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: windOffsetsMeters.map((offsetM, idx) => ({
      type: 'Feature',
      properties: {
        id: `wind-stream-${idx}`,
        wind_speed_ms: windSpeed,
        wind_direction_deg: windDir,
        is_primary: idx === 2,
        latitude: lat,
        longitude: lng,
      },
      geometry: {
        type: 'LineString',
        coordinates: createWindyStreamlineCoords(
          lng,
          lat,
          windDir,
          340,
          offsetM,
          idx * 0.45,
          18
        ),
      },
    })),
  };

  // 3. Sabit 310m Menzilli, 115m Yükseklikten İnen 5 Hacimsel Güneş Işık Süzmesi
  const solarOffsetsMeters = [-60, -30, 0, 30, 60];
  const solarRaysGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: solarOffsetsMeters.map((offsetM, idx) => ({
      type: 'Feature',
      properties: {
        id: `solar-ray-${idx}`,
        solar_radiation_wm2: solarWm2,
        uv_index: uvIndex,
        sun_azimuth_deg: sunAzimuth,
        sun_elevation_deg: sunElevation,
        is_primary: idx === 2,
        latitude: lat,
        longitude: lng,
      },
      geometry: {
        type: 'LineString',
        coordinates: createSlantedSolarRayCoords(
          lng,
          lat,
          sunAzimuth,
          sunElevation,
          offsetM
        ),
      },
    })),
  };

  const volumetric3D = buildSolar3DVolumetricFeatures(solarRaysGeoJson, 0);

  return {
    telemetry: {
      latitude: lat,
      longitude: lng,
      coverage_radius_m: 110,
      aqi,
      pm25,
      pm10,
      no2,
      wind_speed_ms: windSpeed,
      wind_direction_deg: windDir,
      solar_radiation_wm2: solarWm2,
      uv_index: uvIndex,
      sun_azimuth_deg: sunAzimuth,
      sun_elevation_deg: sunElevation,
      source: meta.source,
      is_mock: meta.is_mock,
      is_simulated: meta.is_simulated,
    },
    zonesGeoJson,
    pollutionPointsGeoJson,
    windCorridorsGeoJson,
    solarRaysGeoJson,
    solar3DHaloGeoJson: volumetric3D.haloGeoJson,
    solar3DBeamsGeoJson: volumetric3D.beamsGeoJson,
    solarGroundSpotsGeoJson: volumetric3D.groundSpotsGeoJson,
  };
}