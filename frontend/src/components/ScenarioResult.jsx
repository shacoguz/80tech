import React from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertCircle, BookOpen, ChevronDown, Database, FlaskConical, Gauge, Map as MapIcon } from "lucide-react";

// AI senaryo sonucu. Mevcut durum = gerçek veri (mavi), senaryo = hesap motoru tahmini (yeşil).
// Farklı birimlerdeki büyüklükler aynı eksende çizilmez; her karşılaştırma kendi ölçeğindedir.
// Hesaplanamayan değerler çizilmez (sıfır gösterilmez), ayrı katlanır bölümde listelenir.

export const NOT_COMPUTED = "hesaplanmadı";
const REAL = "#4f7fd9";
const SCEN = "#0f9f6e";

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
export const fmtNum = (v, maxFrac) => {
  const n = num(v);
  if (n === null) return null;
  const frac = maxFrac ?? (Math.abs(n) >= 100 ? 0 : Math.abs(n) >= 10 ? 1 : 2);
  return n.toLocaleString("tr-TR", { maximumFractionDigits: frac });
};
const fmtTime = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
};
const tooltipStyle = { borderRadius: "10px", borderColor: "#cbd5e1", fontSize: "11px", padding: "6px 8px" };

function SectionTitle({ icon: Icon, children, aside }) {
  return (
    <div className="mb-1.5 flex items-center justify-between gap-2">
      <h4 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide text-slate-600">
        {Icon && <Icon className="h-3.5 w-3.5 text-slate-400" />}
        {children}
      </h4>
      {aside}
    </div>
  );
}

function Legend() {
  return (
    <div className="flex items-center gap-3 text-[10px] font-medium text-slate-500">
      <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm" style={{ background: REAL }} />Gerçek veri</span>
      <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm" style={{ background: SCEN }} />Senaryo tahmini</span>
    </div>
  );
}

function CurrentTiles({ cards }) {
  const shown = (cards || []).filter((c) => num(c.value) !== null).slice(0, 6);
  if (!shown.length) return null;
  return (
    <section>
      <SectionTitle icon={Database}>Mevcut durum · gerçek veri</SectionTitle>
      <div className="grid grid-cols-3 gap-1.5">
        {shown.map((c) => (
          <div key={c.id} className="min-w-0 rounded-lg border border-slate-200 bg-white px-2 py-1.5" title={c.source}>
            <div className="truncate text-[10px] font-medium text-slate-500">{c.label}</div>
            <div className="mt-0.5 truncate text-[13px] font-bold text-slate-900">
              {fmtNum(c.value)} <span className="text-[10px] font-medium text-slate-500">{c.unit}</span>
            </div>
            <div className="truncate text-[9px] text-slate-400">{c.source}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

function ResultTiles({ cards }) {
  if (!cards?.length) return null;
  return (
    <section>
      <SectionTitle icon={FlaskConical}>Hesaplanan sonuçlar · tahmin</SectionTitle>
      <div className="grid grid-cols-2 gap-1.5">
        {cards.map((c) => (
          <div
            key={c.id}
            className="min-w-0 rounded-lg border border-emerald-200 bg-emerald-50/50 px-2.5 py-2"
            style={{ borderLeft: `3px solid ${SCEN}` }}
            title={c.basis}
          >
            <div className="text-[10px] font-medium leading-tight text-slate-600">{c.label}</div>
            <div className="mt-1 text-[15px] font-bold leading-none text-slate-900">
              {fmtNum(c.value)} <span className="text-[10px] font-medium text-slate-500">{c.unit}</span>
            </div>
            {c.detail && <div className="mt-1 text-[10px] leading-snug text-slate-500">{c.detail}</div>}
            <div className="mt-1 text-[9px] leading-snug text-slate-400">{c.basis}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

// Tek metrik, kendi ölçeği: iki yatay çubuk (mevcut / senaryo) + mutlak ve yüzde değişim.
function ComparisonRow({ c }) {
  const before = num(c.before);
  const range = Array.isArray(c.after_range) ? c.after_range.map(num) : null;
  const after = num(c.after);
  const top = Math.max(before ?? 0, after ?? 0, range?.[1] ?? 0) || 1;
  const w = (v) => `${Math.max(2, (v / top) * 100)}%`;
  const deltaText =
    c.delta != null
      ? `${c.delta > 0 ? "+" : ""}${fmtNum(c.delta)} ${c.unit}${c.delta_pct != null ? ` (${c.delta_pct > 0 ? "+" : ""}${fmtNum(c.delta_pct, 1)}%)` : ""}`
      : null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-2">
      <div className="mb-1.5 flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-semibold text-slate-800">{c.label}</span>
        {deltaText && <span className="text-[11px] font-bold text-slate-700">{deltaText}</span>}
      </div>
      <div className="space-y-1">
        <BarLine label="Mevcut" value={before} unit={c.unit} width={before != null ? w(before) : null} color={REAL} />
        {range ? (
          <div className="grid grid-cols-[52px_1fr_auto] items-center gap-1.5">
            <span className="text-[10px] text-slate-500">Senaryo</span>
            <div className="relative h-2.5 rounded bg-slate-100">
              <div
                className="absolute inset-y-0 rounded"
                style={{ left: w(range[0]), right: `calc(100% - ${w(range[1])})`, background: SCEN, opacity: 0.35 }}
              />
              <div className="absolute inset-y-0 left-0 rounded" style={{ width: w(range[0]), background: SCEN }} />
            </div>
            <span className="text-[10px] font-semibold text-slate-700">
              {fmtNum(range[0])}–{fmtNum(range[1])} {c.unit}
            </span>
          </div>
        ) : (
          <BarLine label="Senaryo" value={after} unit={c.unit} width={after != null ? w(after) : null} color={SCEN} />
        )}
      </div>
      <p className="mt-1.5 text-[10px] leading-snug text-slate-500">{c.note || c.basis}</p>
    </div>
  );
}

function BarLine({ label, value, unit, width, color }) {
  return (
    <div className="grid grid-cols-[52px_1fr_auto] items-center gap-1.5" title={`${label}: ${value ?? "veri yok"} ${unit}`}>
      <span className="text-[10px] text-slate-500">{label}</span>
      <div className="h-2.5 rounded bg-slate-100">
        {width && <div className="h-full rounded" style={{ width, background: color }} />}
      </div>
      <span className="text-[10px] font-semibold text-slate-700">{value != null ? `${fmtNum(value)} ${unit}` : "veri yok"}</span>
    </div>
  );
}

function TimelineCharts({ timeline }) {
  if (!timeline?.years?.length) return null;
  const pick = (key) => timeline.series.find((s) => s.key === key);
  const charts = [pick("annual_co2_t"), pick("canopy_m2")].filter(Boolean);
  const survivors = pick("surviving_trees");
  return (
    <section>
      <SectionTitle icon={Gauge}>{timeline.title}</SectionTitle>
      <div className="grid grid-cols-1 gap-1.5">
        {charts.map((s) => {
          const data = timeline.years.map((y, i) => ({ y, v: s.values[i], n: survivors?.values[i] }));
          return (
            <div key={s.key} className="rounded-lg border border-slate-200 bg-white p-2">
              <div className="mb-1 flex items-baseline justify-between text-[11px]">
                <span className="font-semibold text-slate-800">{s.label}</span>
                <span className="text-[10px] text-slate-500">{s.unit}</span>
              </div>
              <div className="h-28 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data} margin={{ top: 6, right: 10, left: -14, bottom: 0 }}>
                    <CartesianGrid stroke="#eef2f7" vertical={false} />
                    <XAxis dataKey="y" tick={{ fontSize: 9, fill: "#64748b" }} tickFormatter={(v) => `${v}. yıl`} />
                    <YAxis tick={{ fontSize: 9, fill: "#64748b" }} tickFormatter={(v) => fmtNum(v, 1)} width={44} />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      labelFormatter={(y) => `${y}. yıl`}
                      formatter={(v, _k, item) => [
                        `${fmtNum(v)} ${s.unit}${item?.payload?.n != null ? ` · ${fmtNum(item.payload.n, 0)} ağaç yaşıyor` : ""}`,
                        s.label
                      ]}
                    />
                    <Line type="monotone" dataKey="v" stroke={SCEN} strokeWidth={2} dot={{ r: 3, fill: SCEN }} activeDot={{ r: 5 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        })}
      </div>
      {timeline.model && <p className="mt-1 text-[10px] leading-snug text-slate-500">Model: {timeline.model}</p>}
    </section>
  );
}

function ForecastChart({ fc }) {
  const data = fc?.timestamps?.map((ts, i) => ({ t: fmtTime(ts), v: num(fc.baseline?.[i]) })) || [];
  if (!data.length) return null;
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-2">
      <div className="mb-1 flex items-baseline justify-between gap-2 text-[11px]">
        <span className="font-semibold text-slate-800">{fc.series_label || "CAMS tahmini (müdahalesiz)"} · {fc.metric}</span>
        <span className="text-[10px] text-slate-500">{fc.unit}</span>
      </div>
      <div className="h-28 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 10, left: -14, bottom: 0 }}>
            <CartesianGrid stroke="#eef2f7" vertical={false} />
            <XAxis dataKey="t" tick={{ fontSize: 9, fill: "#64748b" }} minTickGap={36} />
            <YAxis tick={{ fontSize: 9, fill: "#64748b" }} width={44} />
            <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${fmtNum(v)} ${fc.unit || ""}`, "Müdahalesiz tahmin"]} />
            <Line type="monotone" dataKey="v" stroke={REAL} strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-[10px] leading-snug text-slate-500">{fc.source}. {fc.note}</p>
    </section>
  );
}

function Meter({ label, value, hint }) {
  const v = num(value);
  return (
    <div className="min-w-0" title={hint}>
      <div className="flex items-baseline justify-between text-[10px]">
        <span className="font-medium text-slate-600">{label}</span>
        <span className="font-bold text-slate-800">{v == null ? "—" : `%${fmtNum(v, 0)}`}</span>
      </div>
      <div className="mt-1 h-1.5 rounded bg-slate-100">
        {v != null && <div className="h-full rounded bg-slate-500" style={{ width: `${Math.max(2, v)}%` }} />}
      </div>
    </div>
  );
}

function Collapsible({ title, count, children, tone = "slate" }) {
  return (
    <details className={`group rounded-lg border px-2.5 py-1.5 text-[11px] ${tone === "amber" ? "border-amber-200 bg-amber-50/60" : "border-slate-200 bg-white"}`}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 font-semibold text-slate-700">
        <span>
          {title}
          {count != null && <span className="ml-1 font-normal text-slate-500">({count})</span>}
        </span>
        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-1.5 text-slate-600">{children}</div>
    </details>
  );
}

export function ScenarioResult({ data, onShowOnMap, mapLayerActive }) {
  const payload = data.chart_payload;
  const ds = data.decision_support || {};
  const optimization = ds.optimization;
  const report = ds.what_if?.report;
  if (!payload && !optimization) return null;

  const hints = payload?.twin_visual_hints;
  const rel = payload?.reliability;
  const comparisons = payload?.comparisons || [];
  const notComputed = payload?.not_computed || [];
  const qualitative = report?.qualitative || {};
  const canShowOnMap =
    hints?.is_scenario && (hints.added_trees > 0 || hints.solar_buildings > 0 || hints.green_area_added_m2 > 0) && onShowOnMap;

  return (
    <div className="mt-3 space-y-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="rounded-md bg-slate-900 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
          Senaryo · Simülasyon
        </span>
        {payload && <Legend />}
      </div>

      <CurrentTiles cards={payload?.current_cards} />
      <ResultTiles cards={payload?.result_cards} />

      {comparisons.length > 0 && (
        <section>
          <SectionTitle>Önce / sonra (her biri kendi ölçeğinde)</SectionTitle>
          <div className="space-y-1.5">
            {comparisons.map((c) => <ComparisonRow key={c.id} c={c} />)}
          </div>
        </section>
      )}

      <TimelineCharts timeline={payload?.timeline} />
      <ForecastChart fc={payload?.forecast_comparison} />

      {canShowOnMap && (
        <button
          type="button"
          onClick={() => onShowOnMap(hints)}
          className={`flex w-full items-center justify-center gap-2 rounded-lg border px-3 py-2 text-[11px] font-semibold transition ${
            mapLayerActive ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
          }`}
        >
          <MapIcon className="h-3.5 w-3.5" />
          {mapLayerActive ? "Haritada gösteriliyor · gizle" : "Haritada temsili olarak göster"}
        </button>
      )}

      {rel && (
        <section className="rounded-lg border border-slate-200 bg-white px-2.5 py-2">
          <div className="grid grid-cols-2 gap-3">
            <Meter label="Mevcut veri tamlığı" value={rel.baseline_completeness_pct} hint="Senaryo girdisi olan gerçek verilerin ne kadarının alınabildiği" />
            <Meter label="Etki hesaplanabilirliği" value={rel.effect_computability_pct} hint="Senaryo etkilerinin ne kadarı sayısal olarak hesaplanabildi" />
          </div>
          {rel.baseline_missing_fields?.length > 0 && (
            <p className="mt-1.5 flex items-start gap-1 text-[10px] text-amber-800">
              <AlertCircle className="mt-px h-3 w-3 shrink-0" />
              Eksik veri (doldurulmadı): {rel.baseline_missing_fields.join(", ")}
            </p>
          )}
        </section>
      )}

      {notComputed.length > 0 && (
        <Collapsible title="Sayısal etkisi hesaplanamayan parametreler" count={notComputed.length} tone="amber">
          <ul className="space-y-1.5">
            {notComputed.map((c) => (
              <li key={c.id}>
                <span className="font-semibold text-slate-800">{c.label}</span>
                {num(c.before) != null && <span className="text-slate-500"> · mevcut {fmtNum(c.before)} {c.unit}</span>}
                <span className="text-slate-500"> → {NOT_COMPUTED}</span>
                <div className="text-[10px] leading-snug text-slate-500">{c.reason}</div>
              </li>
            ))}
          </ul>
          {Object.keys(qualitative).length > 0 && (
            <div className="mt-2 space-y-1 border-t border-amber-200 pt-1.5 text-[10px] leading-snug">
              {Object.entries(qualitative).map(([k, q]) => (
                <p key={k}><b>Kısa vade:</b> {q.short} <b>Uzun vade:</b> {q.long}</p>
              ))}
            </div>
          )}
          <p className="mt-1.5 text-[10px] italic text-slate-500">Hesaplanamayan etki, sıfır etki anlamına gelmez.</p>
        </Collapsible>
      )}

      {optimization && (
        <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-700">
          <p className="font-bold text-slate-900">Öncelik planı</p>
          {optimization.headline && <p className="mt-1 leading-relaxed">{optimization.headline}</p>}
          {optimization.budget_unit_label && (
            <p className="mt-1 text-[11px] text-slate-500">
              Bütçe: {fmtNum(optimization.budget_units) ?? "-"} {optimization.budget_unit_label}
              {optimization.total_cost_units != null && ` · Kullanılan: ${fmtNum(optimization.total_cost_units)}`}
            </p>
          )}
        </div>
      )}

      {(payload?.assumptions?.length > 0 || payload?.sources?.length > 0) && (
        <Collapsible title="Varsayımlar ve kaynaklar">
          {payload.assumptions?.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-4">{payload.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          )}
          {payload.sources?.length > 0 && (
            <div className="mt-1.5 border-t border-slate-100 pt-1.5">
              <p className="flex items-center gap-1 font-semibold text-slate-700"><BookOpen className="h-3 w-3" />Kaynaklar</p>
              <ul className="mt-0.5 space-y-0.5 text-[10px]">{payload.sources.map((s) => <li key={s.id}>{s.text}</li>)}</ul>
            </div>
          )}
        </Collapsible>
      )}
    </div>
  );
}

export function AssistantMeta({ data }) {
  const llm = data.generation_method === "llm";
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1.5 pl-1 text-[10px] text-slate-400">
      <span>{llm ? `CityCo AI · ${data.provider === "gemini" ? "Gemini" : data.provider}` : "CityCo AI · kural tabanlı yanıt"}</span>
      {data.llm_rejected && <span title="Gemini yanıtında hesap motorunda olmayan sayılar vardı">· Gemini yanıtı doğrulanamadı</span>}
      {data.meta?.is_mock && <span className="font-semibold text-amber-600">· örnek veri (test modu)</span>}
    </div>
  );
}
