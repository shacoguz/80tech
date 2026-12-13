// CityCo backend istemcisi (DigitalTwin). Backend adresi yapılandırılabilir; varsayılan yerel sunucu.
export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';
export const SIMULATION_VARIABLES = [
  { id: 'pm25', label: 'PM2.5', unit: 'µg/m³', affectsEcoRisk: true },
  { id: 'aqi', label: 'Avrupa AQI', unit: '', affectsEcoRisk: true },
  { id: 'no2', label: 'NO2', unit: 'µg/m³', affectsEcoRisk: true },
  { id: 'temperature_c', label: 'Sıcaklık', unit: '°C', affectsEcoRisk: true },
  { id: 'wind_speed_ms', label: 'Rüzgâr hızı', unit: 'm/s', affectsEcoRisk: true },
  { id: 'pm10', label: 'PM10', unit: 'µg/m³', affectsEcoRisk: false },
  { id: 'green_area_ratio_pct', label: 'Yeşil alan oranı', unit: '%', affectsEcoRisk: false },
];

export class CityCoApiError extends Error {
  constructor(message, { code = 'error', status = null, details = null } = {}) {
    super(message);
    this.name = 'CityCoApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

function joinUrl(baseUrl, path, params) {
  const url = new URL(path, (baseUrl || DEFAULT_API_BASE_URL).replace(/\/+$/, '') + '/');
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
  });
  return url.toString();
}

export async function requestJson(url, { method = 'GET', body, signal, fetchImpl = globalThis.fetch } = {}) {
  let res;
  try {
    res = await fetchImpl(url, {
      method,
      signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    throw new CityCoApiError('Backend bağlantısı kurulamadı. Sunucunun çalıştığını ve adresi kontrol edin.',
      { code: 'network' });
  }
  let payload = null;
  try {
    payload = await res.json();
  } catch (_) {
    payload = null;
  }
  if (!res.ok) {
    const message = payload?.error?.message || payload?.detail?.[0]?.msg || `HTTP ${res.status}`;
    throw new CityCoApiError(`Backend hatası: ${message}`,
      { code: payload?.error?.code || 'http_error', status: res.status, details: payload });
  }
  return payload;
}

export function getLocationProfile(baseUrl, latitude, longitude, { signal, fetchImpl } = {}) {
  return requestJson(joinUrl(baseUrl, 'api/location-profile', { latitude, longitude, include_geometry: true }),
    { signal, fetchImpl });
}

export function getRecommendations(baseUrl, latitude, longitude, mode = 'konut', { signal, fetchImpl } = {}) {
  return requestJson(joinUrl(baseUrl, 'api/recommendations', { latitude, longitude, mode }), { signal, fetchImpl });
}

export function postSimulation(baseUrl, { latitude, longitude, mode = 'konut', changes }, { signal, fetchImpl } = {}) {
  return requestJson(joinUrl(baseUrl, 'api/simulate'),
    { method: 'POST', body: { latitude, longitude, mode, changes }, signal, fetchImpl });
}

/**
 * Yalnızca son isteğin sonucunu kabul eder: yeni bir istek öncekini iptal eder ve eski yanıtlar
 * (iptal edilemese bile) yok sayılır. Hızlı konum değişikliklerinde eski veri yeni konumun üstüne yazılmaz.
 */
export function createLatestRequest() {
  let seq = 0;
  let controller = null;
  return function run(task) {
    seq += 1;
    const mySeq = seq;
    if (controller) controller.abort();
    controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const signal = controller?.signal;
    return Promise.resolve()
      .then(() => task(signal))
      .then(
        (value) => ({ stale: mySeq !== seq, value }),
        (error) => {
          if (mySeq !== seq || error?.name === 'AbortError') return { stale: true, value: null };
          throw error;
        },
      );
  };
}
