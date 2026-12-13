import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { Building2, CloudSun, Info, Leaf, Loader2, RotateCcw, Sun, Wind, X } from "lucide-react";
import { coordKey, createLatestRequest, fetchEcoRisk, formatPercent, userFacingError } from "../services/citycoApi";

// Detaylı Analiz penceresi (eski "Çevresel Analiz" bölümü; ana akıştan kaldırıldı, sağ paneldeki "Detaylı Analiz"
// düğmesiyle açılır). Neden eski bölüm beklentiyi karşılamıyordu: tüm bölüm tek bir /api/location-profile
// yanıtını bekliyordu (Overpass binaları + gölge + PVGIS, 30-70 sn'ye kadar); bu sürede yalnızca dönen bir simge
// görünüyordu, tek bir yavaş blok bütün hava/hava kalitesi grafiklerini de bloke ediyordu ve bölüm sabit (sticky)
// harita sahnesinin altında kaldığı için çoğu kullanıcı onu hiç görmüyordu. Hızlı değerler artık sağ panelde.
// Çevresel Analiz: seçilen konumun GERÇEK verileri (location-profile yanıtı yeniden kullanılır, ek sorgu yok;
// yalnızca EcoRisk sekmesi açıldığında LLM'siz /api/recommendations?llm=false çağrılır).
// Ölçüm / model / tahmin / simülasyon / sezgisel puan etiketleri ayrı gösterilir. AI senaryo grafikleri burada YOK.

const TABS = [
  { id: "meteo", label: "Meteoroloji", icon: CloudSun },
  { id: "air", label: "Hava Kalitesi", icon: Wind },
  { id: "sun", label: "Güneş ve Gölge", icon: Sun },
  { id: "city", label: "Şehir ve Çevre", icon: Building2 }
];

const KIND_STYLES = {
  model: ["Model", "border-blue-200 bg-blue-50 text-blue-800"],
  forecast: ["Tahmin (gelecek)", "border-sky-200 bg-sky-50 text-sky-800"],
  history: ["Geçmiş saatler (model)", "border-slate-200 bg-slate-50 text-slate-700"],
  simulation: ["Geometrik simülasyon", "border-amber-200 bg-amber-50 text-amber-800"],
  osm: ["OSM kaydı", "border-emerald-200 bg-emerald-50 text-emerald-800"],
  longterm: ["Uzun dönem ortalaması", "border-indigo-200 bg-indigo-50 text-indigo-800"],
  heuristic: ["Sezgisel puan", "border-slate-300 bg-white text-slate-700"]
};

const MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const CLASS_TR = { urban: "kentsel", suburban: "yarı kentsel", rural: "kırsal" };
const RISK_TR = { low: "düşük", moderate: "orta", medium: "orta", high: "yüksek", very_high: "çok yüksek" };
const COMPONENT_TR = { aqi: "AQI", pm25: "PM2.5", no2: "NO₂", heat: "Isı", stagnation: "Durgun hava" };
const COMPASS = ["K", "KKD", "KD", "DKD", "D", "DGD", "GD", "GGD", "G", "GGB", "GB", "BGB", "B", "BKB", "KB", "KKB"];

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const fmt = (v, d = 1) => (num(v) === null ? null : Number(v.toFixed(d)).toString());
const get = (o, ...path) => path.reduce((a, k) => (a == null ? undefined : a[k]), o);

function makeTimeFormatter(timeZone) {
  const opts = { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" };
  let f;
  try {
    f = new Intl.DateTimeFormat("tr-TR", { ...opts, timeZone });
  } catch {
    f = new Intl.DateTimeFormat("tr-TR", opts);
  }
  return (iso) => {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? String(iso) : f.format(d);
  };
}

/** Paralel diziler → satırlar; geçerli değeri olmayan seri tamamen boşsa null döner (sahte grafik yok). */
function rowsFrom(times, series, fmtTime) {
  if (!Array.isArray(times) || !times.length) return null;
  const keys = Object.keys(series).filter((k) => Array.isArray(series[k]) && series[k].some((v) => num(v) !== null));
  if (!keys.length) return null;
  return times.map((t, i) => {
    const row = { t: fmtTime ? fmtTime(t) : t, iso: t };
    keys.forEach((k) => (row[k] = num(series[k][i])));
    return row;
  });
}

function KindBadge({ kind, text }) {
  const [label, cls] = KIND_STYLES[kind] || [kind, "border-slate-200 bg-white text-slate-600"];
  return <span className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold ${cls}`}>{text || label}</span>;
}

function ChartCard({ title, kinds = [], source, note, empty, children, className = "" }) {
  return (
    <div className={`rounded-2xl border border-blue-100 bg-white p-4 shadow-2xs ${className}`}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-bold text-blue-950">{title}</h4>
        <div className="flex flex-wrap gap-1.5">{kinds.map((k) => <KindBadge key={k} kind={k} />)}</div>
      </div>
      {empty ? (
        <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3 py-6 text-center text-xs text-slate-500">
          {empty}
        </p>
      ) : (
        children
      )}
      {(source || note) && (
        <p className="mt-2 text-[11px] leading-snug text-slate-500">
          {source && <span className="font-medium text-slate-600">Kaynak: {source}. </span>}
          {note}
        </p>
      )}
    </div>
  );
}

function Stat({ label, value, unit, kind, hint }) {
  return (
    <div className="rounded-2xl border border-blue-100 bg-gradient-to-b from-white to-slate-50/70 p-3.5 shadow-2xs" title={hint || ""}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold text-slate-600">{label}</span>
        {kind && <KindBadge kind={kind} />}
      </div>
      <p className="mt-1.5 text-lg font-black text-blue-950">
        {value ?? <span className="text-sm font-semibold text-slate-400">veri yok</span>}
        {value != null && unit && <span className="ml-1 text-xs font-medium text-slate-500">{unit}</span>}
      </p>
      {hint && <p className="mt-0.5 text-[11px] leading-snug text-slate-500">{hint}</p>}
    </div>
  );
}

const tooltipStyle = { borderRadius: "12px", borderColor: "#bfdbfe", fontSize: "12px" };
const axisTick = { fontSize: 11, fill: "#475569" };
const EMPTY = "Bu seri için veri yok; grafik oluşturulmadı.";

function useNowLabel(rows, fmtTime) {
  return useMemo(() => {
    if (!rows) return null;
    const now = Date.now();
    let best = null;
    rows.forEach((r) => {
      const d = Math.abs(new Date(r.iso).getTime() - now);
      if (best === null || d < best.d) best = { d, t: r.t };
    });
    return best && best.d < 2 * 3600 * 1000 ? best.t : null;
  }, [rows, fmtTime]); // eslint-disable-line react-hooks/exhaustive-deps
}

function MeteoTab({ profile, fmtTime }) {
  const hourly = get(profile, "forecast", "hourly") || {};
  const daily = get(profile, "forecast", "daily") || {};
  const env = profile.environment || {};
  const tempRows = rowsFrom(hourly.time_utc, { temperature_c: hourly.temperature_c, humidity_pct: hourly.humidity_pct }, fmtTime);
  const windRows = rowsFrom(hourly.time_utc, { wind_speed_ms: hourly.wind_speed_ms, wind_gusts_ms: hourly.wind_gusts_ms }, fmtTime);
  const rainRows = rowsFrom(daily.date_local, { precipitation_sum_mm: daily.precipitation_sum_mm },
    (d) => new Date(`${d}T12:00:00`).toLocaleDateString("tr-TR", { day: "2-digit", month: "2-digit", weekday: "short" }));
  const nowLabel = useNowLabel(tempRows, fmtTime);
  const dir = num(env.wind_direction_deg);
  const dirText = dir === null ? null : `${COMPASS[Math.round(dir / 22.5) % 16]} (${dir.toFixed(0)}°)`;
  const source = "Open-Meteo";
  const fnote = "Saatlik değerler model çıktısıdır; gelecek saatler tahmindir, ölçüm değildir.";

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-2">
        <Stat label="Sıcaklık (şimdi)" value={fmt(env.temperature_c)} unit="°C" kind="model" />
        <Stat label="Nem (şimdi)" value={fmt(env.humidity_pct, 0)} unit="%" kind="model" />
        <Stat label="Rüzgâr (şimdi)" value={fmt(env.wind_speed_ms)} unit="m/s" kind="model" />
        <Stat label="Rüzgâr yönü" value={dirText} kind="model" hint="Rüzgârın estiği yön (meteorolojik)" />
      </div>

      <ChartCard title="Sıcaklık ve nem tahmini (7 gün, saatlik)" kinds={["forecast"]} source={source} note={fnote} empty={!tempRows && EMPTY}>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={tempRows || []} margin={{ top: 6, right: 6, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} minTickGap={48} />
              <YAxis yAxisId="t" tick={axisTick} unit="°" />
              <YAxis yAxisId="h" orientation="right" tick={axisTick} domain={[0, 100]} unit="%" />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              {nowLabel && <ReferenceLine yAxisId="t" x={nowLabel} stroke="#0f172a" strokeDasharray="4 3" label={{ value: "Şimdi", fontSize: 10, position: "top" }} />}
              <Line yAxisId="t" type="monotone" dataKey="temperature_c" name="Sıcaklık (°C)" stroke="#ef4444" strokeWidth={2} dot={false} connectNulls={false} />
              <Line yAxisId="h" type="monotone" dataKey="humidity_pct" name="Nem (%)" stroke="#2563eb" strokeWidth={1.5} dot={false} connectNulls={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <ChartCard title="Rüzgâr hızı ve esinti tahmini" kinds={["forecast"]} source={source} note={fnote} empty={!windRows && EMPTY}>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={windRows || []} margin={{ top: 6, right: 6, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} minTickGap={48} />
              <YAxis tick={axisTick} unit=" m/s" width={64} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              {nowLabel && <ReferenceLine x={nowLabel} stroke="#0f172a" strokeDasharray="4 3" />}
              <Line type="monotone" dataKey="wind_speed_ms" name="Rüzgâr hızı" stroke="#0891b2" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="wind_gusts_ms" name="Esinti (ani)" stroke="#94a3b8" strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <ChartCard title="Günlük toplam yağış tahmini" kinds={["forecast"]} source={source} note="Günlük toplamlar model tahminidir." empty={!rainRows && EMPTY} className="lg:col-span-2">
        <div className="h-52">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rainRows || []} margin={{ top: 6, right: 6, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} />
              <YAxis tick={axisTick} unit=" mm" width={56} />
              <Tooltip contentStyle={tooltipStyle} />
              <Bar dataKey="precipitation_sum_mm" name="Yağış (mm)" fill="#3b82f6" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
    </div>
  );
}

function AirTab({ profile, fmtTime }) {
  const [metric, setMetric] = useState("aqi");
  const aq = get(profile, "details", "source_details", "air_quality") || {};
  const cur = profile.air_quality || {};
  const rows = useMemo(() => {
    const out = [];
    const add = (block, key) => {
      const times = block?.time_utc || [];
      times.forEach((t, i) => {
        const v = num(block?.[metric]?.[i]);
        if (v !== null) out.push({ iso: t, t: fmtTime(t), [key]: v });
      });
    };
    add(aq.history, "history");
    add(aq.forecast, "forecast");
    out.sort((a, b) => new Date(a.iso) - new Date(b.iso));
    return out.length ? out : null;
  }, [aq, metric, fmtTime]);
  const nowLabel = useNowLabel(rows, fmtTime);
  const label = metric === "aqi" ? "Avrupa AQI" : "PM2.5 (µg/m³)";

  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Stat label="AQI (şimdi)" value={fmt(cur.aqi, 0)} kind="model" />
        <Stat label="PM2.5" value={fmt(cur.pm25)} unit="µg/m³" kind="model" />
        <Stat label="PM10" value={fmt(cur.pm10)} unit="µg/m³" kind="model" />
        <Stat label="NO₂" value={fmt(cur.no2)} unit="µg/m³" kind="model" />
        <Stat label="O₃" value={fmt(cur.o3)} unit="µg/m³" kind="model" />
      </div>
      <ChartCard
        title={`${label}: geçmiş saatler ve tahmin`}
        kinds={["history", "forecast"]}
        source="Copernicus CAMS (Open-Meteo Air Quality)"
        note="Değerler istasyon ölçümü değil, CAMS model verisidir. Geçmiş saatler ile gelecek tahmini ayrı çizgilerle gösterilir."
        empty={!rows && EMPTY}
      >
        <div className="mb-2 inline-flex rounded-xl border border-blue-100 bg-blue-50/60 p-0.5 text-xs font-semibold">
          {[["aqi", "AQI"], ["pm25", "PM2.5"]].map(([id, l]) => (
            <button key={id} type="button" onClick={() => setMetric(id)}
              className={`cursor-pointer rounded-lg px-3 py-1 transition ${metric === id ? "bg-blue-600 text-white shadow-xs" : "text-blue-900 hover:bg-white"}`}>
              {l}
            </button>
          ))}
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows || []} margin={{ top: 6, right: 6, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} minTickGap={48} />
              <YAxis tick={axisTick} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              {nowLabel && <ReferenceLine x={nowLabel} stroke="#0f172a" strokeDasharray="4 3" label={{ value: "Şimdi", fontSize: 10, position: "top" }} />}
              <Line type="monotone" dataKey="history" name="Geçmiş saatler (model)" stroke="#64748b" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="forecast" name="Tahmin (model)" stroke="#2563eb" strokeWidth={2} strokeDasharray="5 4" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
    </div>
  );
}

function SunTab({ profile }) {
  const sr = profile.solar_radiation || {};
  const shadow = get(profile, "shadow", "daily") || {};
  const dq = get(profile, "shadow", "data_quality") || {};
  const today = sr.today || {};
  const hourRows = rowsFrom(get(sr, "hourly_today", "time_local"), {
    ghi_wm2: get(sr, "hourly_today", "ghi_wm2"),
    direct_horizontal_wm2: get(sr, "hourly_today", "direct_horizontal_wm2"),
    diffuse_horizontal_wm2: get(sr, "hourly_today", "diffuse_horizontal_wm2")
  }, (t) => String(t).slice(11, 16));
  const monthly = get(sr, "long_term", "monthly") || {};
  const monthRows = rowsFrom(monthly.month, { ghi_kwh_m2: monthly.ghi_kwh_m2 }, (m) => MONTHS[(m - 1) % 12]);
  const sunDays = rowsFrom(get(sr, "daily", "date_local"), {
    sunshine_duration_h: get(sr, "daily", "sunshine_duration_h"),
    daylight_duration_h: get(sr, "daily", "daylight_duration_h")
  }, (d) => new Date(`${d}T12:00:00`).toLocaleDateString("tr-TR", { day: "2-digit", month: "2-digit" }));
  const analysed = num(dq.buildings_analyzed);
  const assumed = (num(dq.heights_scenario_assumption) || 0) + (num(dq.heights_estimated_from_neighbours) || 0);
  const heightNote = analysed
    ? `${analysed} binanın ${assumed} tanesinin yüksekliği tahmini/varsayımdır.`
    : "Bina yüksekliği bilgisi yok.";

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-2">
        <Stat label="Gün ışığı (bugün)" value={fmt(shadow.astronomical_daylight_h ?? today.daylight_duration_h)} unit="saat" kind="model" hint="Astronomik gün uzunluğu" />
        <Stat label="Güneşlenme (bugün)" value={fmt(today.sunshine_duration_h)} unit="saat" kind="model" hint="Bulutluluğa bağlı (Open-Meteo)" />
        <Stat label="Güneş erişimi (bina)" value={fmt(shadow.sun_access_h, 2)} unit="saat" kind="simulation" hint="Binalara göre doğrudan güneş alan süre" />
        <Stat label="Bina gölgesi" value={fmt(shadow.building_shade_h, 2)} unit="saat" kind="simulation"
          hint={num(shadow.shade_ratio) !== null ? `Gün ışığının ${formatPercent(shadow.shade_ratio * 100)} kadarı` : undefined} />
      </div>

      <ChartCard title="Bugün saatlik güneş ışınımı" kinds={["model"]} source="Open-Meteo" note="Yatay düzleme gelen toplam (GHI), doğrudan ve yaygın ışınım; saatler yerel saattir." empty={!hourRows && EMPTY}>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={hourRows || []} margin={{ top: 6, right: 6, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} minTickGap={24} />
              <YAxis tick={axisTick} unit=" W/m²" width={70} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Line type="monotone" dataKey="ghi_wm2" name="Toplam (GHI)" stroke="#f59e0b" strokeWidth={2.5} dot={false} />
              <Line type="monotone" dataKey="direct_horizontal_wm2" name="Doğrudan" stroke="#ef4444" strokeWidth={1.5} dot={false} />
              <Line type="monotone" dataKey="diffuse_horizontal_wm2" name="Yaygın" stroke="#64748b" strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <ChartCard title="Aylık güneş enerjisi (yatay ışınım)" kinds={["longterm"]}
        source={`PVGIS ${get(sr, "long_term", "period") || ""}`.trim()}
        note={num(get(sr, "long_term", "annual_ghi_kwh_m2")) !== null ? `Yıllık toplam ≈ ${fmt(sr.long_term.annual_ghi_kwh_m2, 0)} kWh/m². Uzun dönem ortalamasıdır, bu yılın ölçümü değildir.` : "Uzun dönem ortalamasıdır."}
        empty={!monthRows && EMPTY}>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={monthRows || []} margin={{ top: 6, right: 6, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} />
              <YAxis tick={axisTick} unit=" kWh" width={64} />
              <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v} kWh/m²`, "Aylık ışınım"]} />
              <Bar dataKey="ghi_kwh_m2" name="kWh/m²" fill="#10b981" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <ChartCard title="Güneşlenme ve gün ışığı süresi (7 gün)" kinds={["forecast"]} source="Open-Meteo"
        note="Güneşlenme süresi bulutluluğa bağlıdır; binaların gölgesini içermez." empty={!sunDays && EMPTY}>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={sunDays || []} margin={{ top: 6, right: 6, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="t" tick={axisTick} />
              <YAxis tick={axisTick} unit=" sa" width={48} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Bar dataKey="daylight_duration_h" name="Gün ışığı (saat)" fill="#cbd5e1" radius={[6, 6, 0, 0]} />
              <Bar dataKey="sunshine_duration_h" name="Güneşlenme (saat)" fill="#f59e0b" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <ChartCard title="Bugün bina gölgesi (seçili nokta)" kinds={["simulation"]}
        note={`Düz arazi varsayımıyla geometrik simülasyondur; ağaçlar ve gerçek çatı biçimi hesaba katılmaz. ${heightNote}`}
        empty={num(shadow.sun_access_h) === null && num(shadow.building_shade_h) === null && "Gölge simülasyonu sonucu yok."}>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart layout="vertical" data={[
              { name: "Güneş erişimi", saat: num(shadow.sun_access_h) },
              { name: "Bina gölgesi", saat: num(shadow.building_shade_h) }
            ]} margin={{ top: 6, right: 16, left: 24, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" tick={axisTick} unit=" sa" />
              <YAxis type="category" dataKey="name" tick={axisTick} width={96} />
              <Tooltip contentStyle={tooltipStyle} formatter={(v) => (v == null ? "veri yok" : `${v} saat`)} />
              <Bar dataKey="saat" fill="#f59e0b" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
    </div>
  );
}

// EcoRisk sonucu koordinat başına bir kez alınır; sekme değiştirince yeniden sorgulanmaz.
const ecoCache = new Map();

function CityTab({ profile, coord }) {
  const green = profile.green_spaces || {};
  const urban = profile.urban_density || {};
  const dist = urban.height_distribution || {};
  const [eco, setEco] = useState({ key: null, loading: true, error: null, data: null });
  const latest = useRef(createLatestRequest());
  const key = coordKey(coord);

  useEffect(() => {
    if (ecoCache.has(key)) {
      setEco({ key, loading: false, error: null, data: ecoCache.get(key) });
      return;
    }
    setEco({ key, loading: true, error: null, data: null });
    latest.current((signal) => fetchEcoRisk(coord, { signal }))
      .then(({ stale, value }) => {
        if (stale) return;
        ecoCache.set(key, value);
        setEco({ key, loading: false, error: null, data: value });
      })
      .catch((err) => setEco({ key, loading: false, error: userFacingError(err), data: null }));
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const ecoData = eco.key === key ? eco.data : null;
  const compRows = ecoData?.components
    ? Object.entries(ecoData.components).filter(([, v]) => num(v) !== null).map(([k, v]) => ({ name: COMPONENT_TR[k] || k, puan: v }))
    : [];
  const heightRows = [
    { name: "OSM", adet: num(dist.recorded) },
    { name: "Kat sayısı", adet: num(dist.from_recorded_levels) },
    { name: "Komşu tahmini", adet: num(dist.estimated_from_neighbours) },
    { name: "Varsayım", adet: num(dist.scenario_assumption) },
    { name: "Bilinmiyor", adet: num(dist.unknown) }
  ].filter((r) => r.adet !== null);
  const parkDist = num(green.nearest_park_distance_m);
  const estimatedHeights = (num(dist.scenario_assumption) || 0) + (num(dist.estimated_from_neighbours) || 0);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-2">
        <Stat label="Yeşil alan oranı" value={formatPercent(num(green.green_ratio_percent))} kind="osm"
          hint={`${fmt(green.analysis_radius_m, 0) ?? "300"} m yarıçap; uydu/NDVI değildir`} />
        <Stat label="En yakın park" value={parkDist === null ? null : fmt(parkDist, 0)} unit="m" kind="osm"
          hint={parkDist === null && num(green.nearest_search_radius_m) ? `${fmt(green.nearest_search_radius_m, 0)} m içinde kayıtlı park yok` : undefined} />
        <Stat label="Yapılaşma oranı" value={formatPercent(num(urban.built_up_ratio_percent))} kind="osm"
          hint={urban.classification ? `Alan tipi: ${CLASS_TR[urban.classification] || urban.classification}` : undefined} />
        <Stat label="Bina yoğunluğu" value={fmt(urban.buildings_per_ha)} unit="bina/ha" kind="osm"
          hint={num(urban.building_count) !== null ? `${urban.building_count} bina (OSM)` : undefined} />
      </div>

      <ChartCard title="EcoRisk puanı" kinds={["heuristic"]}
        note={ecoData?.note || "Sezgisel değerlendirmedir; doğrulanmış sağlık veya risk modeli değildir."}
        empty={eco.key === key && !eco.loading && (eco.error || (!ecoData || num(ecoData.eco_risk_score) === null ? "EcoRisk hesaplanamadı (eksik veri)." : null))}>
        {eco.loading || eco.key !== key ? (
          <p className="flex items-center gap-2 py-8 text-xs text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> EcoRisk hesaplanıyor…</p>
        ) : (
          <>
            <p className="text-3xl font-black text-blue-950">
              {fmt(ecoData.eco_risk_score)}<span className="text-sm font-semibold text-slate-500">/100</span>
              {ecoData.risk_level && <span className="ml-2 rounded-full bg-emerald-50 px-2 py-0.5 align-middle text-xs font-bold text-emerald-800">{RISK_TR[ecoData.risk_level] || ecoData.risk_level}</span>}
            </p>
            {compRows.length > 0 && (
              <div className="mt-2 h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={compRows} margin={{ top: 6, right: 6, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={axisTick} />
                    <YAxis tick={axisTick} domain={[0, 100]} />
                    <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v}/100`, "Bileşen puanı"]} />
                    <Bar dataKey="puan" fill="#0f9d58" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            {ecoData.missing_components?.length > 0 && (
              <p className="mt-1 text-[11px] text-amber-700">Eksik bileşenler (hesaba katılmadı): {ecoData.missing_components.join(", ")}</p>
            )}
          </>
        )}
      </ChartCard>

      <ChartCard title="Bina yüksekliği verisinin kaynağı" kinds={["osm"]}
        note={num(urban.average_height_m) === null
          ? "Bu konum için bina yüksekliği verisi yok."
          : `Ortalama yükseklik ${fmt(urban.average_height_m)} m; ${estimatedHeights} bina için yükseklik tahmini/varsayımdır. Kesin kat sayısı veya yapı güvenliği için kullanılamaz.`}
        empty={!heightRows.length && EMPTY}>
        <div className="h-44">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={heightRows} margin={{ top: 6, right: 6, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#475569" }} interval={0} />
              <YAxis tick={axisTick} allowDecimals={false} />
              <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v} bina`, "Adet"]} />
              <Bar dataKey="adet" fill="#1a73e8" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
    </div>
  );
}

export default function EnvironmentalAnalysis({ open, onClose, coord, profileState, locationName, onRetry }) {
  const [tab, setTab] = useState("meteo");
  const { profile, loading, error } = profileState;
  const tz = get(profile, "shadow", "daily", "timezone");
  const fmtTime = useMemo(() => makeTimeFormatter(tz), [tz]);
  const closeRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [open, onClose]);

  if (!open || !coord) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-2 backdrop-blur-sm sm:p-6" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <section id="cevresel-analiz" role="dialog" aria-modal="true" aria-label="Detaylı Çevresel Analiz"
        className="flex max-h-full w-full max-w-6xl flex-col overflow-hidden rounded-3xl border border-blue-100 bg-gradient-to-b from-blue-50 to-white shadow-2xl">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-blue-100 bg-white/80 px-5 py-4">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-xl font-black text-blue-950">
              <Leaf className="h-5 w-5 text-emerald-600" /> Detaylı Çevresel Analiz
            </h2>
            <p className="mt-0.5 truncate text-sm text-slate-600">
              {locationName || `${coord.latitude.toFixed(4)}, ${coord.longitude.toFixed(4)}`} · Seçilen konumun gerçek verileri
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div role="tablist" aria-label="Analiz kategorileri" className="inline-flex flex-wrap gap-1 rounded-2xl border border-blue-100 bg-white p-1 shadow-2xs">
              {TABS.map(({ id, label, icon: Icon }) => (
                <button key={id} role="tab" aria-selected={tab === id} type="button" onClick={() => setTab(id)}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                    tab === id ? "bg-gradient-to-r from-emerald-600 to-blue-600 text-white shadow-xs" : "text-blue-900 hover:bg-blue-50"}`}>
                  <Icon className="h-4 w-4" /> {label}
                </button>
              ))}
            </div>
            <button ref={closeRef} type="button" onClick={onClose} aria-label="Detaylı analizi kapat"
              className="cursor-pointer rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">
          {loading ? (
            <div className="flex flex-col items-center justify-center gap-2 rounded-2xl border border-blue-100 bg-white py-16 text-center text-sm text-slate-500">
              <Loader2 className="h-6 w-6 animate-spin text-blue-600" />
              Detaylı veriler hazırlanıyor (bina geometrisi, gölge simülasyonu, PVGIS uzun dönem verisi)…
              <span className="text-xs text-slate-400">Bu işlem bazı konumlarda 30 saniyeyi aşabilir; anlık değerler sağ panelde zaten görünür.</span>
            </div>
          ) : error ? (
            <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-6 text-sm text-red-700">
              Detaylı konum verileri yüklenemedi: {error}
              {onRetry && (
                <button type="button" onClick={onRetry}
                  className="ml-2 inline-flex cursor-pointer items-center gap-1 rounded-lg border border-red-200 bg-white px-2 py-1 text-xs font-semibold hover:bg-red-100">
                  <RotateCcw className="h-3 w-3" /> Tekrar dene
                </button>
              )}
            </div>
          ) : profile ? (
            <div className="flex flex-col gap-4">
              {profile.details?.is_partial && (
                <p className="flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  <Info className="h-4 w-4" /> Bazı veri blokları alınamadı; eksik seriler boş gösterilir, tahminle doldurulmaz.
                </p>
              )}
              {tab === "meteo" && <MeteoTab profile={profile} fmtTime={fmtTime} />}
              {tab === "air" && <AirTab profile={profile} fmtTime={fmtTime} />}
              {tab === "sun" && <SunTab profile={profile} />}
              {tab === "city" && <CityTab profile={profile} coord={coord} />}
            </div>
          ) : null}
        </div>
      </section>
    </div>,
    document.body
  );
}
