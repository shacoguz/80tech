import React, { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import {
  AlertCircle,
  ArrowRight,
  Info,
  MessageSquarePlus,
  RotateCcw,
  Send,
  Sparkles,
  Trees,
  X
} from "lucide-react";
import ChatMarkdown from "./ChatMarkdown";
import { postAssistantChat, userFacingError } from "../services/citycoApi";

// CityCo AI Asistanı: haritanın sağındaki sohbet paneli. Konum (latitude/longitude) haritadan otomatik gelir;
// kategori (konut/tarım/belediye) seçtirilmez, backend amacı konuşmadan çıkarır. Bileşen konum anahtarıyla
// yeniden oluşturulur (DigitalTwinSection: key={coordKey}); böylece eski konumun sohbeti yenisine karışmaz.

const NOT_COMPUTED = "hesaplanmadı";
const EFFECT_LABELS = {
  aqi: "AQI",
  pm25: "PM2.5",
  no2: "NO₂",
  temperature_c: "Sıcaklık",
  wind_speed_ms: "Rüzgâr",
  eco_risk_score: "EcoRisk"
};
const EFFECT_STATUS_TR = { computed: "hesaplandı", not_computed: NOT_COMPUTED, unchanged: "değişmedi" };

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const fmtNum = (v) => {
  const n = num(v);
  if (n === null) return null;
  return Math.abs(n) >= 100 ? n.toFixed(0) : n.toFixed(Math.abs(n) >= 10 ? 1 : 2).replace(/\.?0+$/, "");
};
const fmtTime = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
};

function ScenarioResult({ data }) {
  const payload = data.chart_payload;
  const ds = data.decision_support || {};
  const whatIf = ds.what_if || {};
  const optimization = ds.optimization;
  const effectStatus = whatIf.effect_status || {};
  const assumptions = whatIf.assumptions_text || [];
  const missingFields = data.missing_fields || ds.missing_fields || [];
  const completeness = num(data.data_completeness_pct ?? ds.data_completeness_pct);
  const hints = payload?.twin_visual_hints;
  const caption = data.short_caption || payload?.short_caption;

  // Önce = gerçek veri, Sonra = simülasyon; hesaplanamayan "Sonra" değeri boş kalır (sıfır çizilmez).
  const barData =
    payload?.bar_chart?.labels?.map((label, idx) => ({
      name: label,
      "Mevcut (gerçek)": num(payload.bar_chart.before?.[idx]),
      "Senaryo (simülasyon)": num(payload.bar_chart.after?.[idx])
    })) || [];
  const hasAnyAfter = barData.some((d) => d["Senaryo (simülasyon)"] !== null);

  const fc = payload?.forecast_comparison;
  const forecastData =
    fc?.timestamps?.map((ts, idx) => ({
      t: fmtTime(ts),
      "CAMS tahmini (müdahalesiz)": num(fc.baseline?.[idx]),
      ...(Array.isArray(fc.with_intervention) ? { "Müdahale sonrası (simülasyon)": num(fc.with_intervention[idx]) } : {})
    })) || [];

  if (!payload && !optimization) return null;

  return (
    <div className="mt-3 space-y-3 rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50/80 via-white to-blue-50/70 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md bg-blue-600 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">
          Senaryo · Simülasyon
        </span>
        <span className="text-[11px] text-slate-500">Gerçek veriler değiştirilmedi; sonuçlar varsayıma dayalıdır.</span>
      </div>

      {caption && (
        <div className="flex items-start gap-2">
          <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          <p className="text-xs font-medium leading-relaxed text-slate-800">{caption}</p>
        </div>
      )}

      {payload?.kpi_cards?.length > 0 && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {payload.kpi_cards.map((card) => {
            const after = fmtNum(card.after);
            const before = fmtNum(card.before);
            return (
              <div key={card.id} className="rounded-xl border border-blue-100 bg-white p-2.5" title={card.basis || ""}>
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-bold text-slate-600">{card.label}</span>
                  {card.delta != null && after !== null && (
                    <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-extrabold text-emerald-700">
                      {card.delta > 0 ? "+" : ""}{fmtNum(card.delta)}
                    </span>
                  )}
                </div>
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs font-bold">
                  <span className="text-slate-500">{before ?? "veri yok"}</span>
                  <ArrowRight className="h-3 w-3 text-blue-600" />
                  {after !== null ? (
                    <span className="text-sm font-black text-blue-950">{after} <span className="text-[10px] font-medium text-slate-500">{card.unit}</span></span>
                  ) : (
                    <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">{NOT_COMPUTED}</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {barData.length > 0 && (
        <div className="rounded-xl border border-blue-100 bg-white p-2.5">
          <div className="mb-2 flex items-center justify-between">
            <h4 className="text-xs font-bold text-blue-950">Mevcut / Senaryo Karşılaştırması</h4>
            {!hasAnyAfter && <span className="text-[10px] font-medium text-amber-700">Senaryo değerleri {NOT_COMPUTED}</span>}
          </div>
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 10, fill: "#475569" }} />
                <Tooltip
                  formatter={(v) => (v == null ? NOT_COMPUTED : v)}
                  contentStyle={{ borderRadius: "12px", borderColor: "#bfdbfe", fontSize: "11px" }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="Mevcut (gerçek)" fill="#94a3b8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Senaryo (simülasyon)" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {forecastData.length > 0 && (
        <div className="rounded-xl border border-blue-100 bg-white p-2.5">
          <div className="mb-1 flex items-center justify-between gap-2">
            <h4 className="text-xs font-bold text-blue-950">{fc.metric || "Hava kalitesi"} tahmini</h4>
            <span className="text-[10px] font-medium text-slate-500">{fc.source}</span>
          </div>
          <div className="h-40 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecastData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="t" tick={{ fontSize: 9, fill: "#475569" }} minTickGap={28} />
                <YAxis tick={{ fontSize: 10, fill: "#475569" }} />
                <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#bfdbfe", fontSize: "11px" }} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line type="monotone" dataKey="CAMS tahmini (müdahalesiz)" stroke="#2563eb" strokeWidth={2} dot={false} />
                {Array.isArray(fc.with_intervention) && (
                  <Line type="monotone" dataKey="Müdahale sonrası (simülasyon)" stroke="#059669" strokeWidth={2.5} dot={false} />
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>
          {fc.note && <p className="mt-1 text-[10px] leading-snug text-slate-500">{fc.note}</p>}
        </div>
      )}

      {Object.keys(effectStatus).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(effectStatus).map(([key, status]) => (
            <span
              key={key}
              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                status === "computed"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : status === "unchanged"
                    ? "border-slate-200 bg-slate-50 text-slate-600"
                    : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              {EFFECT_LABELS[key] || key}: {EFFECT_STATUS_TR[status] || status}
            </span>
          ))}
        </div>
      )}

      {optimization && (
        <div className="rounded-xl border border-blue-100 bg-white p-2.5 text-xs text-slate-700">
          <p className="font-bold text-blue-950">Öncelik planı</p>
          {optimization.headline && <p className="mt-1 leading-relaxed">{optimization.headline}</p>}
          {optimization.budget_unit_label && (
            <p className="mt-1 text-[11px] text-slate-500">
              Bütçe: {fmtNum(optimization.budget_units) ?? "-"} {optimization.budget_unit_label}
              {optimization.total_cost_units != null && ` · Kullanılan: ${fmtNum(optimization.total_cost_units)}`}
            </p>
          )}
        </div>
      )}

      {hints?.is_scenario && (hints.added_trees > 0 || hints.solar_buildings > 0 || hints.traffic_closed) && (
        <div className="inline-flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-2.5 py-1 text-[11px] font-medium text-emerald-900">
          <Trees className="h-3.5 w-3.5 text-emerald-600" />
          {hints.added_trees > 0 && <span>+{hints.added_trees} ağaç</span>}
          {hints.solar_buildings > 0 && <span>{hints.solar_buildings} binada GES</span>}
          {hints.traffic_closed && <span>Trafiğe kapatma</span>}
        </div>
      )}

      {assumptions.length > 0 && (
        <details className="rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] text-slate-600">
          <summary className="cursor-pointer font-semibold text-slate-700">Varsayımlar</summary>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {assumptions.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </details>
      )}

      {(missingFields.length > 0 || completeness !== null) && (
        <div className="inline-flex flex-wrap items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
          <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
          {completeness !== null && <span>Veri tamlığı: %{fmtNum(completeness)}</span>}
          {missingFields.length > 0 && <span>· Eksik alanlar (doldurulmadı): {missingFields.join(", ")}</span>}
        </div>
      )}
    </div>
  );
}

function AssistantMeta({ data }) {
  const llm = data.generation_method === "llm";
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1.5 pl-1 text-[10px] text-slate-400">
      <span>{llm ? `CityCo AI · ${data.provider === "gemini" ? "Gemini" : data.provider}` : "CityCo AI · kural tabanlı yanıt"}</span>
      {data.meta?.is_mock && <span className="font-semibold text-amber-600">· örnek veri (test modu)</span>}
    </div>
  );
}

// Açılış karşılaması yerel olarak gösterilir: backend/LLM çağrısı yok, kapsamlı analiz yok.
const welcomeText = (name) =>
  `Merhaba! Ben CityCo AI. ${name ? `${name} için` : "Seçtiğiniz konum için"} hava kalitesi, güneş, gölge, ` +
  "yeşil alan ve hava durumu verilerine bakarak sorularınızı yanıtlayabilirim. Ne öğrenmek istersiniz?";
const STARTER_QUESTIONS = ["Burada ev almak mantıklı mı?", "Güneşlenme nasıl?", "Hava kalitesi nasıl?", "300 ağaç dikersek ne olur?"];

export default function ScenarioDrawer({ isOpen, onClose, coord, locationName, profileReady, profileError }) {
  const [messages, setMessages] = useState([]); // {id, role, content, data?, error?}
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const abortRef = useRef(null);
  const scrollRef = useRef(null);
  const openedRef = useRef(false);
  const idRef = useRef(0);
  const nextId = () => ++idRef.current;

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Bileşen kapanırken (ör. konum değişti) bekleyen isteği iptal et: eski konumun cevabı yeni sohbete düşmez.
  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  const send = useCallback(
    async (text, baseMessages) => {
      const history = baseMessages
        .filter((m) => !m.error && (m.role === "user" || m.role === "assistant"))
        .map((m) => ({ role: m.role, content: m.welcome ? welcomeText(locationName) : m.content }));
      const withUser = text ? [...baseMessages, { id: nextId(), role: "user", content: text }] : baseMessages;
      setMessages(withUser);
      setIsLoading(true);
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const data = await postAssistantChat(
          { latitude: coord.latitude, longitude: coord.longitude, message: text, history },
          { signal: controller.signal }
        );
        if (controller.signal.aborted) return;
        setMessages([...withUser, { id: nextId(), role: "assistant", content: data.reply || "", data }]);
      } catch (err) {
        if (err?.name === "AbortError" || controller.signal.aborted) return;
        setMessages([...withUser, { id: nextId(), role: "assistant", content: userFacingError(err), error: true, retryText: text }]);
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
          setIsLoading(false);
        }
      }
    },
    [coord.latitude, coord.longitude, locationName]
  );

  const startChat = () => {
    setMessages([{ id: nextId(), role: "assistant", welcome: true, content: "" }]);
    setSuggestions(STARTER_QUESTIONS);
  };

  // Panel ilk açıldığında kısa karşılama gösterilir (istek yok).
  useEffect(() => {
    if (isOpen && !openedRef.current) {
      openedRef.current = true;
      startChat();
    }
  }, [isOpen]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSubmit = (e) => {
    e?.preventDefault();
    const text = input.trim();
    if (!text || isLoading) return;
    setInput("");
    setSuggestions([]);
    send(text, messages);
  };

  const handleRetry = (msg) => {
    const base = messages.filter((m) => m.id !== msg.id);
    // Başarısız kullanıcı mesajı zaten listede: onu çıkarıp yeniden gönder.
    const last = base[base.length - 1];
    const withoutUser = msg.retryText && last?.role === "user" && last.content === msg.retryText ? base.slice(0, -1) : base;
    send(msg.retryText || "", withoutUser);
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsLoading(false);
    setInput("");
    startChat();
  };

  // Harita bölümü transform ile kaydığı için panel body'ye taşınır; aksi halde position:fixed bölüme göre konumlanır.
  return createPortal(
    <aside
      aria-label="CityCo AI Asistanı"
      className={`fixed top-0 right-0 z-50 flex h-full w-full max-w-md flex-col border-l border-blue-200 bg-white shadow-2xl transition-transform duration-500 ease-out lg:max-w-lg ${
        isOpen ? "translate-x-0" : "translate-x-full pointer-events-none"
      }`}
    >
      <div className="flex items-start justify-between gap-4 border-b border-blue-100 bg-gradient-to-r from-emerald-50 via-white to-blue-50 px-5 py-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-blue-600 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">
              CityCo AI Asistanı
            </span>
          </div>
          <h3 className="mt-1.5 truncate text-base font-extrabold text-slate-900">
            {locationName || "Konum verisi yükleniyor…"}
          </h3>
          <p className="text-xs text-slate-500">
            {coord.latitude.toFixed(4)}, {coord.longitude.toFixed(4)} · Haritada başka bir noktaya tıklayarak konumu değiştirin
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            onClick={handleNewChat}
            title="Yeni sohbet"
            aria-label="Yeni sohbet başlat"
            className="cursor-pointer rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <MessageSquarePlus className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Paneli Kapat"
            className="cursor-pointer rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
        {profileError && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            Konum verileri yüklenemedi: {profileError}
          </p>
        )}

        {messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-gradient-to-r from-emerald-600 to-blue-600 px-3.5 py-2 text-sm text-white shadow-xs">
                {m.content}
              </div>
            </div>
          ) : (
            <div key={m.id} className="flex flex-col items-start">
              <div
                className={`w-full max-w-[96%] rounded-2xl rounded-bl-md border px-3.5 py-2.5 shadow-2xs ${
                  m.error ? "border-red-200 bg-red-50" : "border-blue-100 bg-white"
                }`}
              >
                {m.error ? (
                  <div className="flex items-start gap-2 text-sm text-red-700">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <div>
                      <p>{m.content}</p>
                      <button
                        type="button"
                        onClick={() => handleRetry(m)}
                        disabled={isLoading}
                        className="mt-1.5 inline-flex cursor-pointer items-center gap-1 rounded-lg border border-red-200 bg-white px-2 py-1 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60"
                      >
                        <RotateCcw className="h-3 w-3" /> Tekrar dene
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <ChatMarkdown text={m.welcome ? welcomeText(locationName) : m.content} />
                    {m.data && <ScenarioResult data={m.data} />}
                  </>
                )}
              </div>
              {m.data && <AssistantMeta data={m.data} />}
            </div>
          )
        )}

        {isLoading && (
          <div className="flex items-center gap-2 rounded-2xl rounded-bl-md border border-blue-100 bg-white px-3.5 py-2.5 text-xs text-slate-500 shadow-2xs w-fit">
            <span className="flex gap-1" aria-hidden="true">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.3s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.15s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-blue-500" />
            </span>
            <span>CityCo AI yanıt hazırlıyor…</span>
          </div>
        )}
      </div>

      <div className="border-t border-blue-100 bg-white px-4 pb-3 pt-2.5">
        {suggestions.length > 0 && !isLoading && (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => {
                  setSuggestions([]);
                  send(s, messages);
                }}
                className="cursor-pointer rounded-full border border-emerald-300 bg-white px-2.5 py-1 text-xs font-semibold text-emerald-900 shadow-2xs transition hover:border-blue-500 hover:bg-blue-50 hover:text-blue-900"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          <textarea
            id="cityco-chat-input"
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) handleSubmit(e);
            }}
            maxLength={2000}
            placeholder='Sorunuzu yazın… Örn: "Burada ev almak mantıklı mı?" veya "300 ağaç dikersek ne değişir?"'
            className="flex-1 resize-none rounded-xl border border-blue-200 bg-white px-3 py-2 text-sm text-slate-800 placeholder-slate-400 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
          />
          <button
            type="submit"
            disabled={isLoading || !input.trim()}
            aria-label="Gönder"
            className="inline-flex h-10 cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-600 to-blue-600 px-3.5 text-sm font-semibold text-white shadow-sm transition hover:from-emerald-700 hover:to-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
        <p className="mt-1.5 flex items-start gap-1 text-[10px] leading-snug text-slate-400">
          <Info className="mt-px h-3 w-3 shrink-0" />
          Hava kalitesi CAMS modelidir (istasyon ölçümü değil); yeşil alan OSM kayıtlarına dayanır. Senaryolar gerçek
          verileri değiştirmez, hesaplanamayan etkiler “{NOT_COMPUTED}” olarak gösterilir.
        </p>
      </div>
    </aside>,
    document.body
  );
}
