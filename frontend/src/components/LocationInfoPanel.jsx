import React, { useEffect, useState } from "react";
import {
  BarChart3,
  ChevronDown,
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudHail,
  CloudLightning,
  CloudMoon,
  CloudRain,
  CloudSnow,
  CloudSun,
  Droplets,
  Gauge,
  Leaf,
  Loader2,
  MapPin,
  Minimize2,
  Moon,
  MousePointerClick,
  Navigation,
  RotateCcw,
  Sparkles,
  Sun,
  Wind
} from "lucide-react";
import { addressLabel, coordLabel, formatPercent } from "../services/citycoApi";

// Haritanın sağındaki kompakt konum bilgi paneli. Veriler aşamalı gelir (useLocationData):
// hızlı blok (hava + hava kalitesi) hemen gösterilir; yeşil alan oranı yavaş profil (Overpass) bitince dolar.
// Eksik değerler "Veri mevcut değil" olarak gösterilir; hiçbir değer tahminle doldurulmaz.

const NA = "Veri mevcut değil";
const COMPASS = ["K", "KKD", "KD", "DKD", "D", "DGD", "GD", "GGD", "G", "GGB", "GB", "BGB", "B", "BKB", "KB", "KKB"];
const COMPASS_LONG = {
  K: "kuzey", KKD: "kuzey-kuzeydoğu", KD: "kuzeydoğu", DKD: "doğu-kuzeydoğu", D: "doğu", DGD: "doğu-güneydoğu",
  GD: "güneydoğu", GGD: "güney-güneydoğu", G: "güney", GGB: "güney-güneybatı", GB: "güneybatı", BGB: "batı-güneybatı",
  B: "batı", BKB: "batı-kuzeybatı", KB: "kuzeybatı", KKB: "kuzey-kuzeybatı"
};

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const nf = (digits) => new Intl.NumberFormat("tr-TR", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
const NF0 = nf(0);
const NF1 = nf(1);
const fmt = (v, digits = 1) => (num(v) === null ? null : (digits === 0 ? NF0 : digits === 1 ? NF1 : nf(digits)).format(v));

/** WMO hava durumu kodu → Türkçe açıklama ve ikon (gece/gündüz). */
function weatherInfo(code, isDay) {
  const night = isDay === false;
  const table = [
    [[0], "Açık", night ? Moon : Sun],
    [[1], "Çoğunlukla açık", night ? CloudMoon : CloudSun],
    [[2], "Parçalı bulutlu", night ? CloudMoon : CloudSun],
    [[3], "Kapalı", Cloud],
    [[45, 48], "Sisli", CloudFog],
    [[51, 53, 55], "Çisenti", CloudDrizzle],
    [[56, 57], "Dondurucu çisenti", CloudDrizzle],
    [[61], "Hafif yağmurlu", CloudRain],
    [[63], "Yağmurlu", CloudRain],
    [[65], "Şiddetli yağmurlu", CloudRain],
    [[66, 67], "Dondurucu yağmur", CloudHail],
    [[71], "Hafif karlı", CloudSnow],
    [[73], "Karlı", CloudSnow],
    [[75], "Yoğun kar", CloudSnow],
    [[77], "Kar taneleri", CloudSnow],
    [[80], "Hafif sağanak", CloudRain],
    [[81], "Sağanak yağışlı", CloudRain],
    [[82], "Şiddetli sağanak", CloudRain],
    [[85, 86], "Kar sağanağı", CloudSnow],
    [[95], "Gök gürültülü fırtına", CloudLightning],
    [[96, 99], "Dolulu gök gürültülü fırtına", CloudLightning]
  ];
  const row = table.find(([codes]) => codes.includes(code));
  return row ? { text: row[1], Icon: row[2] } : null;
}

/** Avrupa AQI kategorisi (EEA eşikleri). */
function aqiInfo(aqi) {
  const v = num(aqi);
  if (v === null) return null;
  if (v <= 20) return { text: "İyi", cls: "bg-emerald-100 text-emerald-800" };
  if (v <= 40) return { text: "Makul", cls: "bg-lime-100 text-lime-800" };
  if (v <= 60) return { text: "Orta", cls: "bg-amber-100 text-amber-800" };
  if (v <= 80) return { text: "Kötü", cls: "bg-orange-100 text-orange-800" };
  if (v <= 100) return { text: "Çok kötü", cls: "bg-red-100 text-red-800" };
  return { text: "Son derece kötü", cls: "bg-purple-100 text-purple-800" };
}

function safeFormatter(timeZone, opts) {
  try {
    return new Intl.DateTimeFormat("tr-TR", { ...opts, timeZone: timeZone || undefined });
  } catch {
    return null;
  }
}

/** Yerel saat: yalnızca bu küçük bileşen saniyede bir yeniden çizilir; hiçbir API isteği yapılmaz. */
function LocalClock({ timeZone, offsetSeconds }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  if (!timeZone) return <span className="text-slate-400">Saat dilimi bekleniyor…</span>;
  const dateF = safeFormatter(timeZone, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const timeF = safeFormatter(timeZone, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  if (!dateF || !timeF) return <span className="text-slate-400">{NA}</span>;
  const off = num(offsetSeconds);
  const offText = off === null ? "" : `UTC${off >= 0 ? "+" : "−"}${Math.floor(Math.abs(off) / 3600)}${Math.abs(off) % 3600 ? `:${String((Math.abs(off) % 3600) / 60).padStart(2, "0")}` : ""}`;
  return (
    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2">
      <span className="font-mono text-base font-bold tabular-nums text-blue-950">{timeF.format(now)}</span>
      <span className="truncate text-[11px] text-slate-500">{dateF.format(now)}</span>
      <span className="text-[10px] text-slate-400" title={timeZone}>{offText || timeZone}</span>
    </span>
  );
}

function Tile({ icon: Icon, iconCls, label, value, unit, sub, loading, badge, title }) {
  return (
    <div className="min-w-0 rounded-xl border border-blue-100 bg-white/90 px-2.5 py-2" title={title || ""}>
      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-500">
        <Icon className={`h-3.5 w-3.5 shrink-0 ${iconCls}`} />
        <span className="truncate">{label}</span>
      </div>
      {loading ? (
        <div className="mt-1.5 h-5 w-16 animate-pulse rounded bg-slate-200" />
      ) : value == null ? (
        <p className="mt-1 text-[11px] font-medium text-slate-400">{NA}</p>
      ) : (
        <p className="mt-0.5 truncate text-base font-black text-blue-950">
          {value}
          {unit && <span className="ml-0.5 text-[11px] font-semibold text-slate-500">{unit}</span>}
          {badge && <span className={`ml-1.5 rounded-full px-1.5 py-0.5 align-middle text-[10px] font-bold ${badge.cls}`}>{badge.text}</span>}
        </p>
      )}
      {sub && !loading && <p className="truncate text-[10px] text-slate-500">{sub}</p>}
    </div>
  );
}

function Row({ label, value, hint }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1" title={hint || ""}>
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-semibold text-slate-800">{value ?? <span className="font-normal text-slate-400">{NA}</span>}</span>
    </div>
  );
}

export function LocationEmptyHint() {
  return (
    <div className="pointer-events-auto flex max-w-xs items-start gap-2.5 rounded-2xl border border-blue-100 bg-white/95 p-3.5 text-sm text-slate-700 shadow-lg backdrop-blur-sm">
      <span className="mt-0.5 rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 p-1.5 text-white">
        <MousePointerClick className="h-4 w-4" />
      </span>
      <p className="leading-snug">
        <strong className="block text-blue-950">Konum seçilmedi</strong>
        Analiz etmek istediğiniz konumu haritadan seçin veya arayın.
      </p>
    </div>
  );
}

export default function LocationInfoPanel({ location, data, minimized, onMinimize, onRestore, onOpenAnalysis, onAskAi }) {
  const { env, place, profile, retry } = data;
  const [detailsOpen, setDetailsOpen] = useState(false);

  const e = env.data?.environment || {};
  const d = env.data?.details || {};
  const w = d.weather || {};
  const today = d.today || {};
  const aqDetails = d.air_quality || {};
  const tz = d.timezone || null;
  const envLoading = env.status === "loading";

  const name = location.label || addressLabel(place.data?.address) || (place.status === "loading" ? null : coordLabel(location));
  const subName = location.label ? addressLabel(place.data?.address) : null;
  const wInfo = weatherInfo(num(w.weather_code), w.is_day);
  const WIcon = wInfo?.Icon || Cloud;
  const dir = num(e.wind_direction_deg);
  const dirCode = dir === null ? null : COMPASS[Math.round(dir / 22.5) % 16];
  const windKmh = num(e.wind_speed_ms) === null ? null : e.wind_speed_ms * 3.6;
  const aqi = aqiInfo(e.aqi);
  const timeF = safeFormatter(tz, { hour: "2-digit", minute: "2-digit", hour12: false });
  const atLocal = (iso) => {
    if (!iso || !timeF) return null;
    const t = new Date(iso);
    return Number.isNaN(t.getTime()) ? null : timeF.format(t);
  };
  const localClock = (s) => (typeof s === "string" && s.length >= 16 ? s.slice(11, 16) : null);
  const radiation = num(w.solar_radiation_instant_wm2) ?? null;

  const green = profile.data?.green_spaces;
  const greenPct = green && green.status !== "unavailable" ? formatPercent(num(green.green_ratio_percent)) : null;
  const greenLoading = profile.status === "loading";
  const greenError = profile.data?.details?.blocks?.green_spaces?.error;
  const greenFailure = profile.status === "ready" && !greenPct
    ? greenError?.code?.includes("timeout") ? "OSM sunucusu zaman aşımına uğradı" : greenError ? "OSM verisi alınamadı" : null
    : null;

  if (minimized) {
    return (
      <button type="button" onClick={onRestore} aria-label="Konum bilgi panelini aç"
        className="pointer-events-auto flex max-w-[16rem] cursor-pointer items-center gap-2 rounded-full border border-blue-100 bg-white/95 py-1.5 pl-2 pr-3 text-left shadow-lg backdrop-blur-sm transition hover:bg-blue-50">
        <span className="rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 p-1.5 text-white"><WIcon className="h-4 w-4" /></span>
        <span className="min-w-0">
          <span className="block truncate text-xs font-bold text-blue-950">{name || "Konum yükleniyor…"}</span>
          <span className="block text-[11px] text-slate-500">{fmt(e.temperature_c) != null ? `${fmt(e.temperature_c)} °C` : envLoading ? "Yükleniyor…" : NA}{aqi ? ` · AQI ${fmt(e.aqi, 0)}` : ""}</span>
        </span>
      </button>
    );
  }

  return (
    <aside aria-label="Konum bilgi paneli" aria-busy={envLoading}
      className="pointer-events-auto flex max-h-full w-full flex-col overflow-hidden rounded-2xl border border-blue-100 bg-white/95 shadow-xl backdrop-blur-sm">
      <div className="overflow-y-auto overscroll-contain p-3.5">
        {/* Başlık */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="flex items-start gap-1.5 text-sm font-extrabold leading-snug text-blue-950">
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              {name ? <span className="line-clamp-2">{name}</span> : <span className="h-4 w-36 animate-pulse rounded bg-slate-200" />}
            </p>
            {subName && subName !== name && <p className="ml-5.5 truncate text-[11px] text-slate-500">{subName}</p>}
            <p className="ml-5.5 font-mono text-[11px] text-slate-500">
              {location.latitude.toFixed(5)}°, {location.longitude.toFixed(5)}°
            </p>
          </div>
          <button type="button" onClick={onMinimize} aria-label="Paneli küçült" title="Küçült"
            className="cursor-pointer rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800">
            <Minimize2 className="h-4 w-4" />
          </button>
        </div>

        {/* Yerel tarih / saat */}
        <div className="mt-2 rounded-xl bg-slate-50 px-2.5 py-1.5">
          {envLoading ? <div className="h-5 w-40 animate-pulse rounded bg-slate-200" /> : <LocalClock timeZone={tz} offsetSeconds={d.utc_offset_seconds} />}
        </div>

        {env.status === "error" ? (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700">
            Anlık hava ve hava kalitesi verileri alınamadı: {env.error}
            <button type="button" onClick={() => retry("env")}
              className="mt-1.5 flex cursor-pointer items-center gap-1 rounded-lg border border-red-200 bg-white px-2 py-1 font-semibold hover:bg-red-100">
              <RotateCcw className="h-3 w-3" /> Tekrar dene
            </button>
          </div>
        ) : (
          <>
            {/* Ana hava durumu */}
            <div className="mt-3 flex items-center gap-3">
              <span className={`rounded-2xl p-2.5 ${w.is_day === false ? "bg-indigo-50 text-indigo-600" : "bg-amber-50 text-amber-500"}`}>
                {envLoading ? <Loader2 className="h-8 w-8 animate-spin text-blue-400" /> : <WIcon className="h-8 w-8" />}
              </span>
              <div className="min-w-0">
                {envLoading ? (
                  <div className="space-y-1.5"><div className="h-7 w-20 animate-pulse rounded bg-slate-200" /><div className="h-3 w-28 animate-pulse rounded bg-slate-200" /></div>
                ) : (
                  <>
                    <p className="text-3xl font-black leading-none text-blue-950">
                      {fmt(e.temperature_c) ?? "—"}<span className="ml-0.5 text-base font-bold text-slate-500">°C</span>
                    </p>
                    <p className="mt-1 truncate text-xs font-semibold text-slate-700">{wInfo?.text || "Hava durumu: " + NA}</p>
                    <p className="text-[11px] text-slate-500">
                      Hissedilen: {fmt(w.apparent_temperature_c) != null ? `${fmt(w.apparent_temperature_c)} °C` : NA}
                    </p>
                  </>
                )}
              </div>
            </div>

            {/* Öne çıkan değerler */}
            <div className="mt-3 grid grid-cols-2 gap-2">
              <Tile icon={Gauge} iconCls="text-blue-600" label="Hava kalitesi (AQI)" loading={envLoading}
                value={fmt(e.aqi, 0)} badge={aqi} title="Avrupa AQI · CAMS modeli (istasyon ölçümü değil)" />
              <Tile icon={Droplets} iconCls="text-violet-600" label="PM2.5" loading={envLoading}
                value={fmt(e.pm25)} unit="µg/m³" title="CAMS modeli" />
              <Tile icon={Wind} iconCls="text-cyan-600" label="Rüzgâr" loading={envLoading}
                value={fmt(e.wind_speed_ms)} unit="m/s" sub={windKmh != null ? `${fmt(windKmh)} km/sa${dirCode ? ` · ${dirCode}` : ""}` : null} />
              <Tile icon={Droplets} iconCls="text-sky-600" label="Nem" loading={envLoading}
                value={fmt(e.humidity_pct, 0)} unit="%" />
              <Tile icon={Sun} iconCls="text-amber-500" label="Güneş ışınımı" loading={envLoading}
                value={fmt(radiation, 0)} unit="W/m²" sub={w.is_day == null ? null : w.is_day ? "Güneş ufkun üzerinde" : "Güneş ufkun altında"}
                title="Anlık yatay toplam ışınım (GHI) · Open-Meteo modeli" />
              <Tile icon={Leaf} iconCls="text-emerald-600" label="Yeşil alan oranı" loading={greenLoading}
                value={greenPct}
                sub={greenPct ? `${fmt(green?.analysis_radius_m, 0) ?? 300} m yarıçap · OSM` : greenFailure}
                title="OSM kayıtlı yeşil alan poligonları (uydu/NDVI değildir)" />
            </div>
            {greenLoading && (
              <p className="mt-1.5 flex items-center gap-1.5 text-[10px] text-slate-500">
                <Loader2 className="h-3 w-3 animate-spin" /> Yeşil alan ve bina verileri (OSM) hesaplanıyor…
              </p>
            )}
            {profile.status === "error" && (
              <p className="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-amber-700">
                <span>Yeşil alan / bina verileri alınamadı.</span>
                <button type="button" onClick={() => retry("profile")} className="cursor-pointer font-semibold underline">Tekrar dene</button>
              </p>
            )}

            {/* Açılır ayrıntılar */}
            <button type="button" onClick={() => setDetailsOpen((v) => !v)} aria-expanded={detailsOpen}
              className="mt-3 flex w-full cursor-pointer items-center justify-between rounded-lg px-1 py-1 text-xs font-bold text-blue-900 hover:bg-blue-50">
              Diğer ayrıntılar
              <ChevronDown className={`h-4 w-4 transition-transform ${detailsOpen ? "rotate-180" : ""}`} />
            </button>
            {detailsOpen && (
              <div className="divide-y divide-slate-100 px-1 text-xs">
                <Row label="Rüzgâr yönü" value={dirCode ? (
                  <span className="inline-flex items-center gap-1">
                    <Navigation className="h-3 w-3 text-cyan-600" style={{ transform: `rotate(${(dir + 180) % 360}deg)` }} />
                    {COMPASS_LONG[dirCode]} ({fmt(dir, 0)}°)
                  </span>
                ) : null} hint="Rüzgârın geldiği yön (meteorolojik); ok, estiği yönü gösterir" />
                <Row label="Rüzgâr hamlesi" value={fmt(w.wind_gusts_ms) != null ? `${fmt(w.wind_gusts_ms)} m/s (${fmt(w.wind_gusts_ms * 3.6)} km/sa)` : null} hint="Son model aralığındaki en yüksek ani rüzgâr" />
                <Row label="Güneşin konumu" value={w.is_day == null ? null : w.is_day ? "Ufkun üzerinde" : "Ufkun altında"} />
                <Row label="Bugünkü güneşlenme" value={fmt(today.sunshine_duration_h) != null ? `${fmt(today.sunshine_duration_h)} saat` : null}
                  hint="Bulutluluğa bağlı güneşlenme süresi (model tahmini; bina gölgesi dahil değil)" />
                <Row label="Gün uzunluğu" value={fmt(today.daylight_duration_h) != null ? `${fmt(today.daylight_duration_h)} saat` : null} />
                <Row label="Gün doğumu / batımı" value={localClock(today.sunrise_local) && localClock(today.sunset_local)
                  ? `${localClock(today.sunrise_local)} / ${localClock(today.sunset_local)}` : null} />
                <Row label="Bulutluluk" value={fmt(w.cloud_cover_pct, 0) != null ? `%${fmt(w.cloud_cover_pct, 0)}` : null} />
                <Row label="PM10 · NO₂" value={fmt(e.pm10) != null || fmt(e.no2) != null ? `${fmt(e.pm10) ?? "—"} · ${fmt(e.no2) ?? "—"} µg/m³` : null} />
                <div className="space-y-0.5 py-1.5 text-[10px] leading-snug text-slate-500">
                  <p>
                    <span className="rounded bg-blue-50 px-1 font-semibold text-blue-800">Model</span>{" "}
                    Hava: Open-Meteo, {atLocal(d.observation_time_utc) ? `${atLocal(d.observation_time_utc)} (yerel) model adımı` : "zaman bilgisi yok"}
                    {num(d.averaging_interval_s) ? ` · ${d.averaging_interval_s / 60} dk aralık` : ""}.
                  </p>
                  <p>
                    <span className="rounded bg-blue-50 px-1 font-semibold text-blue-800">Model</span>{" "}
                    Hava kalitesi: CAMS Avrupa, {atLocal(aqDetails.observation_time_utc) ? `${atLocal(aqDetails.observation_time_utc)} (yerel) saatlik değer` : "zaman bilgisi yok"}.
                  </p>
                  <p>Değerler ızgara hücresine ait model çıktısıdır; anlık sensör ölçümü değildir.</p>
                </div>
              </div>
            )}
          </>
        )}

        {!detailsOpen && env.status === "ready" && (
          <p className="mt-1 px-1 text-[10px] text-slate-400">
            Model verisi · {atLocal(d.observation_time_utc) ? `${atLocal(d.observation_time_utc)} itibarıyla` : "zaman bilgisi yok"} · Open-Meteo / CAMS
          </p>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2 border-t border-blue-100 bg-gradient-to-r from-emerald-50/70 to-blue-50/70 p-2.5">
        <button type="button" onClick={onOpenAnalysis}
          className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-blue-200 bg-white px-3 py-2 text-xs font-semibold text-blue-800 shadow-2xs transition hover:bg-blue-50">
          <BarChart3 className="h-3.5 w-3.5" /> Detaylı Analiz
        </button>
        <button type="button" onClick={onAskAi}
          className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-600 to-blue-600 px-3 py-2 text-xs font-semibold text-white shadow-xs transition hover:from-emerald-700 hover:to-blue-700">
          <Sparkles className="h-3.5 w-3.5" /> AI'a Sor
        </button>
      </div>
    </aside>
  );
}
