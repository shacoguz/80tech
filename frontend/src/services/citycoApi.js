// CityCo backend istemcisi. Tüm istekler aynı kökene (/api) gider; Vite proxy'si backend'e iletir.
// Örnek / rastgele veri YOKTUR: backend erişilemezse hata gösterilir. LLM (Gemini) yalnızca backend'de çağrılır.
import {
  CityCoApiError,
  createLatestRequest,
  getLocationProfile,
  requestJson
} from "@digitalTwin/services/CityCoApi";

export { CityCoApiError, createLatestRequest };

export const API_BASE = typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1";

// Pilot konum (açılış görünümü). Kullanıcı haritadan istediği koordinatı seçebilir.
export const DEFAULT_LOCATION = { latitude: 41.2049, longitude: 32.6277, name: "Karabük" };

const MAX_HISTORY_TURNS = 20; // backend sözleşmesi: en fazla 20 tur, her biri en fazla 4000 karakter
const MAX_TURN_CHARS = 4000;

export const coordKey = (c) => (c ? `${c.latitude.toFixed(5)},${c.longitude.toFixed(5)}` : "");

export function fetchLocationProfile({ latitude, longitude }, { signal } = {}) {
  return getLocationProfile(API_BASE, latitude, longitude, { signal });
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

/** Profilden okunabilir konum adı (adres yoksa koordinat). */
export function locationLabel(profile, coord) {
  const a = profile?.address || {};
  const parts = [a.neighbourhood, a.district, a.province].filter(Boolean);
  if (parts.length) return parts.join(", ");
  return coord ? `${coord.latitude.toFixed(4)}, ${coord.longitude.toFixed(4)}` : "";
}

/** EcoRisk (sezgisel puan): /api/recommendations?llm=false — LLM çağrılmaz; profil backend önbelleğinden gelir. */
export function fetchEcoRisk({ latitude, longitude }, { signal } = {}) {
  const url = new URL("/api/recommendations", API_BASE);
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
