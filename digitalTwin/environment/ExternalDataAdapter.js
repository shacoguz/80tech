// Data ekibinin harici sitelerden (Open-Meteo, WAQI/AQICN, NASA POWER, MGM vb.)
// çektiği hava kirliliği, rüzgâr akışı ve güneş ışığı verilerini harita katmanlarına çevirir.

export const FALLBACK_POLLUTION_POINTS_GEOJSON = {
  meta: {
    source: 'SampleData (Harici Veri Bekleniyor)',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T21:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'aqi-station-kbu',
        name: 'KBÜ Kampüs Hava İstasyonu',
        aqi: 74,
        pm25: 22.4,
        pm10: 38.1,
        no2: 19.5,
        source: 'SampleData',
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'Point',
        coordinates: [32.6542, 41.2138],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'aqi-station-merkez',
        name: 'Yenişehir Merkez İstasyonu',
        aqi: 118,
        pm25: 43.2,
        pm10: 69.0,
        no2: 34.8,
        source: 'SampleData',
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'Point',
        coordinates: [32.6335, 41.2062],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'aqi-station-sanayi',
        name: 'Kardemir Sanayi Hattı İstasyonu',
        aqi: 156,
        pm25: 64.5,
        pm10: 98.4,
        no2: 48.2,
        source: 'SampleData',
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'Point',
        coordinates: [32.6218, 41.1932],
      },
    },
  ],
};

export const FALLBACK_SOLAR_RAYS_GEOJSON = {
  meta: {
    source: 'SampleData (Harici Veri Bekleniyor)',
    is_mock: true,
    is_simulated: false,
    timestamp: '2026-12-12T21:45:00Z',
  },
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: {
        id: 'solar-ray-kbu',
        name: 'KBÜ Kampüs Güneş Işınımı',
        solar_radiation_wm2: 815,
        uv_index: 6.4,
        sun_azimuth_deg: 215,
        source: 'SampleData',
        latitude: 41.2138,
        longitude: 32.6542,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6485, 41.2185],
          [32.6555, 41.2122],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'solar-ray-merkez',
        name: 'Yenişehir Merkez Güneş Işınımı',
        solar_radiation_wm2: 785,
        uv_index: 6.1,
        sun_azimuth_deg: 215,
        source: 'SampleData',
        latitude: 41.2062,
        longitude: 32.6335,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6275, 41.2110],
          [32.6350, 41.2045],
        ],
      },
    },
    {
      type: 'Feature',
      properties: {
        id: 'solar-ray-sanayi',
        name: 'Kardemir Bölgesi Güneş Işınımı',
        solar_radiation_wm2: 760,
        uv_index: 5.9,
        sun_azimuth_deg: 215,
        source: 'SampleData',
        latitude: 41.1932,
        longitude: 32.6218,
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [32.6160, 41.1982],
          [32.6235, 41.1916],
        ],
      },
    },
  ],
};

// Nokta koordinatı + açıdan harita üzerinde yönlü vektör çizgisi üretir (Rüzgâr veya Güneş Işını için)
export function createDirectionalRayCoords(lng, lat, bearingDeg, lengthDeg = 0.0085) {
  const rad = (Number(bearingDeg || 45) * Math.PI) / 180;
  const half = lengthDeg / 2;
  const dx = Math.sin(rad) * half;
  const dy = Math.cos(rad) * half;
  return [
    [Number((lng - dx).toFixed(6)), Number((lat - dy).toFixed(6))],
    [Number((lng + dx).toFixed(6)), Number((lat + dy).toFixed(6))],
  ];
}

// Data arkadaşının dış sitelerden çektiği farklı JSON/GeoJSON formatlarını normalize eder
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

  // 1. Eğer doğrudan GeoJSON FeatureCollection gönderildiyse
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

  // 2. Hava Kirliliği verileri (air_pollution / pollution / stations / aqi_points)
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
              name: item.name || item.station_name || `Hava İstasyonu #${idx + 1}`,
              aqi,
              pm25,
              pm10,
              no2,
              source: item.source || sourceName,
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

  // 3. Rüzgâr Akışı verileri (wind_flow / wind / wind_corridors)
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
            : createDirectionalRayCoords(lng, lat, dir, 0.0095);

          return {
            type: 'Feature',
            properties: {
              id: item.id || `ext-wind-${idx}`,
              name: item.name || `Rüzgâr Akışı (${speed} m/s)`,
              wind_speed_ms: speed,
              wind_direction_deg: dir,
              source: item.source || sourceName,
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

  // 4. Güneş Işıkları / Radyasyon verileri (solar_radiation / solar / solar_rays)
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
          const lng = Number(item.longitude ?? item.lon ?? item.lng ?? 32.638);
          const lat = Number(item.latitude ?? item.lat ?? 41.206);
          const coords = Array.isArray(item.coordinates)
            ? item.coordinates
            : createDirectionalRayCoords(lng, lat, azimuth, 0.0085);

          return {
            type: 'Feature',
            properties: {
              id: item.id || `ext-solar-${idx}`,
              name: item.name || `Güneş Radyasyonu (${wm2} W/m²)`,
              solar_radiation_wm2: wm2,
              uv_index: uv,
              sun_azimuth_deg: azimuth,
              source: item.source || sourceName,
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