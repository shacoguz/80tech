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

export function createDirectionalRayCoords(
  lng,
  lat,
  bearingDeg,
  lengthDeg = 0.0028,
  perpOffsetDeg = 0
) {
  const rad = (Number(bearingDeg || 45) * Math.PI) / 180;
  const perpRad = rad + Math.PI / 2;
  const half = lengthDeg / 2;

  const shiftLng = Math.sin(perpRad) * perpOffsetDeg;
  const shiftLat = Math.cos(perpRad) * perpOffsetDeg;

  const dx = Math.sin(rad) * half;
  const dy = Math.cos(rad) * half;

  return [
    [
      Number((lng + shiftLng - dx).toFixed(6)),
      Number((lat + shiftLat - dy).toFixed(6)),
    ],
    [
      Number((lng + shiftLng + dx).toFixed(6)),
      Number((lat + shiftLat + dy).toFixed(6)),
    ],
  ];
}

// Gökyüzündeki güneşin konumundan (sunAzimuth + sunElevation) zemine doğru eğimli inen 3D ışın koordinatı üretir
export function createSlantedSolarRayCoords(
  lng,
  lat,
  sunAzimuthDeg = 215,
  sunElevationDeg = 38,
  scale = 1,
  perpOffsetDeg = 0
) {
  const azRad = (Number(sunAzimuthDeg || 215) * Math.PI) / 180;
  const perpRad = azRad + Math.PI / 2;
  const elevClamped = Math.max(18, Math.min(72, Number(sunElevationDeg || 38)));
  const elevFactor = Math.cos((elevClamped * Math.PI) / 180);

  // Güneşin gökyüzündeki yön vektörü (yerden güneşe doğru)
  const toSunX = Math.sin(azRad);
  const toSunY = Math.cos(azRad);

  const perpX = Math.sin(perpRad);
  const perpY = Math.cos(perpRad);

  // Gökyüzü (üst) ve zemin (alt) uçları: üst uç güneşe doğru yukarıda, alt uç zeminde odaklanır
  const skyReach = 0.0031 * scale * (0.72 + elevFactor * 0.65);
  const groundReach = 0.00055 * scale;

  // Perspektif: gökyüzünde daha geniş, zemine inerken hafifçe toplanan ışın demeti
  const skyPerp = perpOffsetDeg * 1.45;
  const groundPerp = perpOffsetDeg * 0.72;

  const skyLng = lng + toSunX * skyReach + perpX * skyPerp;
  const skyLat = lat + toSunY * skyReach + perpY * skyPerp;

  const groundLng = lng - toSunX * groundReach + perpX * groundPerp;
  const groundLat = lat - toSunY * groundReach + perpY * groundPerp;

  return [
    [Number(skyLng.toFixed(6)), Number(skyLat.toFixed(6))],
    [Number(groundLng.toFixed(6)), Number(groundLat.toFixed(6))],
  ];
}

// Windy.com tarzı kavisli akış çizgisi üretir
export function createWindyStreamlineCoords(
  lng,
  lat,
  bearingDeg,
  lengthDeg = 0.0036,
  perpOffsetDeg = 0,
  wavePhase = 0,
  segments = 18
) {
  const rad = (Number(bearingDeg || 45) * Math.PI) / 180;
  const perpRad = rad + Math.PI / 2;

  const dirX = Math.sin(rad);
  const dirY = Math.cos(rad);
  const perpX = Math.sin(perpRad);
  const perpY = Math.cos(perpRad);

  const waveAmp = lengthDeg * 0.065;
  const coords = [];

  for (let i = 0; i <= segments; i++) {
    const t = i / segments;
    const along = (t - 0.5) * lengthDeg;
    const wave = Math.sin(t * Math.PI * 1.6 + wavePhase) * waveAmp;
    const totalPerp = perpOffsetDeg + wave;

    const pLng = lng + dirX * along + perpX * totalPerp;
    const pLat = lat + dirY * along + perpY * totalPerp;
    coords.push([Number(pLng.toFixed(6)), Number(pLat.toFixed(6))]);
  }

  return coords;
}

export function createCirclePolygonCoords(lng, lat, radiusDeg = 0.00095, steps = 32) {
  const ring = [];
  const latCorrection = Math.cos((lat * Math.PI) / 180) || 1;
  for (let i = 0; i <= steps; i++) {
    const angle = (i / steps) * 2 * Math.PI;
    const pLng = lng + (Math.cos(angle) * radiusDeg) / latCorrection;
    const pLat = lat + Math.sin(angle) * radiusDeg;
    ring.push([Number(pLng.toFixed(6)), Number(pLat.toFixed(6))]);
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

// Gökyüzünden zemine doğru eğimli akan parlak güneş fotonlarını hesaplar
export function computeAnimatedSolarParticles(solarRaysGeoJson, phase = 0) {
  const features = solarRaysGeoJson?.features;
  if (!Array.isArray(features) || features.length === 0) {
    return { type: 'FeatureCollection', features: [] };
  }

  const particleFeatures = [];
  const pulseLen = 0.32;

  features.forEach((ray, idx) => {
    const coords = ray?.geometry?.coordinates;
    if (!Array.isArray(coords) || coords.length < 2) return;

    const p0 = coords[0];
    const p1 = coords[coords.length - 1];

    const staggeredPhase = (phase + idx * 0.17) % 1;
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
            : createWindyStreamlineCoords(lng, lat, dir, 0.0036);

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
            : createSlantedSolarRayCoords(lng, lat, azimuth, elevation, 1, 0);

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
  isSimulated = false,
  zoomLevel = 15.6
) {
  const seed = Math.abs(Math.round((lat * 10000 + lng * 10000) % 100));
  const rawScale = Math.pow(2, 15.6 - Number(zoomLevel || 15.6));
  const scale = Math.min(4.2, Math.max(0.65, rawScale));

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
  // Güneşin gökyüzündeki eğimli geliş açısı (güneybatı-güneydoğu yayından yukarıdan eğimli iniş)
  const sunAzimuth = extSolar?.sun_azimuth_deg ?? (195 + (seed % 35));
  const sunElevation = extSolar?.sun_elevation_deg ?? 38;

  const hasExternal = Boolean(externalNormalized && !externalNormalized.meta?.is_mock);
  const meta = {
    source: hasExternal ? externalNormalized.meta.source : 'SelectedCoordinateVisuals',
    is_mock: !hasExternal,
    is_simulated: Boolean(isSimulated),
    timestamp: new Date().toISOString(),
  };

  // 1. Kompakt Hava Kirliliği Alanı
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
          latitude: lat,
          longitude: lng,
        },
        geometry: {
          type: 'Polygon',
          coordinates: createCirclePolygonCoords(lng, lat, 0.00095 * scale, 32),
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

  // 2. Windy Tarzı 6 Kavisli Rüzgâr Akış Hattı
  const windOffsets = [-0.00075, -0.00045, -0.00015, 0.00015, 0.00045, 0.00075].map(
    (o) => o * scale
  );
  const windCorridorsGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: windOffsets.map((offset, idx) => ({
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
          0.0036 * scale,
          offset,
          idx * 0.45,
          18
        ),
      },
    })),
  };

  // 3. Güneşin Açısından Yukarıdan Eğimli Vuran 5 Işın Demeti
  const solarOffsets = [-0.00056, -0.00028, 0, 0.00028, 0.00056].map((o) => o * scale);
  const solarRaysGeoJson = {
    meta,
    type: 'FeatureCollection',
    features: solarOffsets.map((offset, idx) => ({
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
          scale,
          offset
        ),
      },
    })),
  };

  return {
    telemetry: {
      latitude: lat,
      longitude: lng,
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
  };
}