import { useEffect, useState } from "react";
import {
  coordKey,
  fetchEnvironmentNow,
  fetchLocationProfile,
  fetchPlace,
  userFacingError
} from "../services/citycoApi";

// Seçili konumun verileri ÜÇ bağımsız aşamada yüklenir; hiçbiri diğerini beklemez:
//   env     → /api/environment      (Open-Meteo anlık hava + CAMS hava kalitesi; ~1 sn)
//   place   → /api/location         (Nominatim konum adı; backend önbellekli, 1 istek/sn sınırı)
//   profile → /api/location-profile (Overpass binaları, yeşil alan, gölge, PVGIS; yavaş olabilir)
// Konum yoksa (null) hiçbir istek atılmaz. Her sonuç ait olduğu koordinat anahtarıyla saklanır: eski konumun
// verisi yeni konumun verisiymiş gibi gösterilmez. Kısa süreli önbellek + uçuştaki isteklerin paylaşımı aynı
// koordinat için yinelenen istekleri önler; artık kimsenin beklemediği istekler iptal edilir.

const TTL_MS = { env: 5 * 60_000, place: 24 * 3600_000, profile: 10 * 60_000 };
const FETCHERS = { env: fetchEnvironmentNow, place: fetchPlace, profile: fetchLocationProfile };
const RESOURCES = Object.keys(FETCHERS);
const MAX_CACHE = 40;

const cache = new Map(); // `${kind}|${key}` -> { at, value }
const inflight = new Map(); // `${kind}|${key}` -> { promise, controller, users }

function readCache(id, kind) {
  const hit = cache.get(id);
  if (!hit) return null;
  if (Date.now() - hit.at > TTL_MS[kind]) {
    cache.delete(id);
    return null;
  }
  return hit.value;
}

function writeCache(id, value) {
  cache.set(id, { at: Date.now(), value });
  if (cache.size > MAX_CACHE) cache.delete(cache.keys().next().value);
}

function acquire(kind, coord, id) {
  let entry = inflight.get(id);
  if (!entry) {
    const controller = new AbortController();
    const promise = FETCHERS[kind](coord, { signal: controller.signal })
      .then((value) => {
        writeCache(id, value);
        return value;
      })
      .finally(() => {
        if (inflight.get(id) === entry) inflight.delete(id);
      });
    promise.catch(() => {}); // hata, aboneler tarafından ele alınır
    entry = { promise, controller, users: 0 };
    inflight.set(id, entry);
  }
  entry.users += 1;
  return entry;
}

function release(id, entry) {
  entry.users -= 1;
  // StrictMode yeniden bağlaması aynı isteği hemen geri alabilir; bu yüzden iptal bir sonraki tura ertelenir.
  setTimeout(() => {
    if (entry.users <= 0 && inflight.get(id) === entry) {
      inflight.delete(id);
      entry.controller.abort();
    }
  }, 0);
}

const IDLE = { status: "idle", data: null, error: null };
const emptyState = (key) => ({ key, env: IDLE, place: IDLE, profile: IDLE });

/** Kullanıcı "Tekrar dene" dediğinde bir bloğun önbelleğini temizler. */
export function invalidateLocationData(coord, kind) {
  const key = coordKey(coord);
  (kind ? [kind] : RESOURCES).forEach((k) => cache.delete(`${k}|${key}`));
}

export function useLocationData(location) {
  const key = location ? coordKey(location) : null;
  const [state, setState] = useState(() => emptyState(key));
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    if (!key) {
      setState(emptyState(null));
      return undefined;
    }
    const coord = { latitude: location.latitude, longitude: location.longitude };
    let active = true;
    const held = [];
    const initial = emptyState(key);

    RESOURCES.forEach((kind) => {
      const id = `${kind}|${key}`;
      const cached = readCache(id, kind);
      if (cached) {
        initial[kind] = { status: "ready", data: cached, error: null };
        return;
      }
      initial[kind] = { status: "loading", data: null, error: null };
      const entry = acquire(kind, coord, id);
      held.push([id, entry]);
      entry.promise.then(
        (value) => {
          if (active) setState((prev) => (prev.key === key ? { ...prev, [kind]: { status: "ready", data: value, error: null } } : prev));
        },
        (err) => {
          if (!active || err?.name === "AbortError") return;
          setState((prev) => (prev.key === key ? { ...prev, [kind]: { status: "error", data: null, error: userFacingError(err) } } : prev));
        }
      );
    });
    setState(initial);

    return () => {
      active = false;
      held.forEach(([id, entry]) => release(id, entry));
    };
  }, [key, reloadToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const current = state.key === key ? state : emptyState(key);
  const retry = (kind) => {
    if (!location) return;
    invalidateLocationData(location, kind);
    setReloadToken((n) => n + 1);
  };
  return { ...current, retry };
}
