// CityCo backend istemcisi. Tüm istekler aynı kökene (/api) gider; Vite proxy'si backend'e iletir.
// Örnek / rastgele veri YOKTUR: backend erişilemezse hata gösterilir. LLM (Gemini) yalnızca backend'de çağrılır.
import {
  CityCoApiError,
  createLatestRequest,
  getLocationProfile,
  requestJson
} from "@digitalTwin/services/CityCoApi";

export { CityCoApiError, createLatestRequest };

// Backend adresi derleme zamanında VITE_CITYCO_API_BASE ile verilir (ör. https://api.ornek.com veya
// https://ornek.com/cityco). Verilmezse sayfanın kendi kökeni kullanılır (geliştirmede Vite proxy, üretimde aynı
// alan adında ters vekil). Gemini anahtarı yalnızca backend'dedir; buraya hiçbir gizli değer konmaz.
const ENV_API_BASE = (import.meta.env?.VITE_CITYCO_API_BASE || "").trim();
export const API_BASE = (ENV_API_BASE || (typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1")).replace(/\/+$/, "");

// Başlangıçta seçili konum YOKTUR. Harita Türkiye'yi genel olarak gösterir; bu bir analiz konumu değildir.
export const TURKEY_OVERVIEW = { latitude: 39.0, longitude: 35.2, zoom: 5.2, pitch: 0, bearing: 0, duration: 2400 };

const MAX_HISTORY_TURNS = 20; // backend sözleşmesi: en fazla 20 tur, her biri en fazla 4000 karakter
const MAX_TURN_CHARS = 4000;

export const coordKey = (c) => (c ? `${c.latitude.toFixed(5)},${c.longitude.toFixed(5)}` : "");

export function fetchLocationProfile({ latitude, longitude }, { signal } = {}) {
  return getLocationProfile(API_BASE, latitude, longitude, { signal });
}

const apiUrl = (path, params) => {
  const url = new URL(`${API_BASE}${path.startsWith("/") ? path : `/${path}`}`);
  Object.entries(params || {}).forEach(([k, v]) => v != null && url.searchParams.set(k, String(v)));
  return url.toString();
};

/** Hızlı blok: Open-Meteo anlık hava + CAMS hava kalitesi (tek backend isteği, Overpass/PVGIS beklenmez). */
export function fetchEnvironmentNow({ latitude, longitude }, { signal } = {}) {
  return requestJson(apiUrl("/api/environment", { latitude, longitude }), { signal });
}

/** Ters coğrafi kodlama (Nominatim, backend önbellekli) + arazi yüksekliği. */
export function fetchPlace({ latitude, longitude }, { signal } = {}) {
  return requestJson(apiUrl("/api/location", { latitude, longitude }), { signal });
}

/** İleri arama (Nominatim /search, backend üzerinden). Yalnızca kullanıcı aramayı gönderdiğinde çağrılır. */
export function searchPlaces(query, { signal, limit = 6 } = {}) {
  return requestJson(apiUrl("/api/geocode", { q: query, limit }), { signal });
}

/** "41.2049, 32.6277" / "41.2049 32.6277" / "41,2049; 32,6277" biçimindeki koordinat sorgusu; değilse null. */
export function parseCoordinateQuery(text) {
  const t = String(text || "").trim();
  const m = t.match(/^(-?\d{1,2}(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:[.,]\d+)?)$/);
  if (!m) return null;
  const latitude = Number(m[1].replace(",", "."));
  const longitude = Number(m[2].replace(",", "."));
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return { latitude, longitude };
}

/** POST /api/assistant/chat — mode gönderilmez: backend amacı (konut/tarım/belediye) konuşmadan çıkarır. */
export function postAssistantChat({ latitude, longitude, message, history }, { signal } = {}) {
  const trimmed = (history || [])
    .filter((t) => (t.role === "user" || t.role === "assistant") && t.content)
    .slice(-MAX_HISTORY_TURNS)
    .map((t) => ({ role: t.role, content: String(t.content).slice(0, MAX_TURN_CHARS) }));
  return requestJson(`${API_BASE}/api/assistant/chat`, {
    method: "POST",
    body: { latitude, longitude, message: message || "", history: trimmed },
    signal
  });
}

export function userFacingError(err) {
  if (err?.code === "network") return "CityCo sunucusuna ulaşılamadı. Lütfen biraz sonra tekrar deneyin.";
  if (err?.status === 429) return "Çok fazla istek gönderildi. Lütfen biraz bekleyip tekrar deneyin.";
  if (err?.status >= 500) return "Sunucu şu anda yanıt veremiyor. Lütfen tekrar deneyin.";
  return err?.message || "Beklenmeyen bir hata oluştu.";
}

/** Adres bloğundan (profil veya /api/location yanıtı) okunabilir konum adı; adres yoksa null. */
export function addressLabel(address) {
  const a = address || {};
  const parts = [a.neighbourhood, a.district, a.province].filter(Boolean);
  // Aynı ad tekrar ediyorsa (ör. "Karabük Merkez, Karabük") tekrarları atla.
  const unique = parts.filter((p, i) => parts.indexOf(p) === i);
  if (unique.length) return unique.join(", ");
  return a.country || null;
}

export const coordLabel = (coord) => (coord ? `${coord.latitude.toFixed(4)}, ${coord.longitude.toFixed(4)}` : "");

/** Profilden okunabilir konum adı (adres yoksa koordinat). */
export function locationLabel(profile, coord) {
  return addressLabel(profile?.address) || coordLabel(coord);
}

/** EcoRisk (sezgisel puan): /api/recommendations?llm=false — LLM çağrılmaz; profil backend önbelleğinden gelir. */
export function fetchEcoRisk({ latitude, longitude }, { signal } = {}) {
  const url = new URL(`${API_BASE}/api/recommendations`);
  url.searchParams.set("latitude", latitude);
  url.searchParams.set("longitude", longitude);
  url.searchParams.set("llm", "false");
  url.searchParams.set("max_items", "1");
  return requestJson(url.toString(), { signal }).then((b) => ({ ...b.eco_risk, note: b.details?.score_type }));
}

/** Yüzde biçimi: küçük oranlar sıfıra yuvarlanmaz (%0.01 → "%0.01", %8.23 → "%8.2"). */
export function formatPercent(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  if (value === 0) return "%0";
  if (Math.abs(value) < 1) return `%${Number(value.toPrecision(2))}`;
  return `%${value.toFixed(1)}`;
}
