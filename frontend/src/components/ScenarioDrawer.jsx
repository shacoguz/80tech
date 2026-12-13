import React, { useEffect, useState } from "react";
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
  MessageSquarePlus,
  Play,
  Sparkles,
  Trees,
  X
} from "lucide-react";

export default function ScenarioDrawer({
  isOpen,
  onClose,
  selectedZone,
  assistantSession,
  isSessionLoading,
  isDecisionBoxOpen,
  onReopenDecisionBox,
  scenarioResult,
  isLoading,
  onRunScenario
}) {
  const [promptText, setPromptText] = useState("");

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  const payload = scenarioResult?.chart_payload;
  const missingFields = scenarioResult?.missing_fields || [];
  const highlightedZone = scenarioResult?.highlighted_zone;
  const visualHints = scenarioResult?.twin_visual_hints;
  const suggestedIntents = assistantSession?.suggested_intents || [];

  const barData =
    payload?.bar_chart?.labels?.map((label, idx) => ({
      name: label,
      Önce: payload.bar_chart.before?.[idx] ?? 0,
      Sonra: payload.bar_chart.after?.[idx] ?? 0
    })) || [];

  const forecastData =
    payload?.forecast_comparison?.days?.map((day, idx) => ({
      day,
      Müdahalesiz: payload.forecast_comparison.baseline?.[idx] ?? 0,
      "Müdahale Sonrası": payload.forecast_comparison.with_intervention?.[idx] ?? 0
    })) || [];

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!promptText.trim() || isLoading) return;
    onRunScenario(promptText.trim());
  };

  const handleIntentClick = (intentLabel) => {
    if (isLoading) return;
    setPromptText(intentLabel);
    onRunScenario(intentLabel);
  };

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/30 backdrop-blur-[1px] transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Bölge Çevresel Analiz ve AI Karar Paneli"
        className={`fixed top-0 right-0 z-50 flex h-full w-full max-w-2xl flex-col border-l border-blue-200 bg-white shadow-2xl transition-transform duration-500 ease-out ${
          isOpen ? "translate-x-0" : "translate-x-full pointer-events-none"
        }`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-blue-100 bg-gradient-to-r from-emerald-50 via-white to-blue-50 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-blue-600 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">
                Seçili Konum
              </span>
              {highlightedZone && (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                  Bölge Durumu: {highlightedZone.before_color} → {highlightedZone.color_code}
                </span>
              )}
              {scenarioResult?.meta?.is_mock && (
                <span className="rounded-md border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  Simülasyon Yedeği
                </span>
              )}
            </div>
            <h3 className="mt-1.5 text-lg font-extrabold text-slate-900">
              {selectedZone?.name || "Bölge Seçilmedi"}
            </h3>
            <p className="text-xs text-slate-500">
              Hedef ID: <code>{selectedZone?.id || "-"}</code>
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Paneli Kapat"
            className="cursor-pointer rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {isDecisionBoxOpen ? (
            <div className="space-y-3 rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50/80 via-white to-blue-50/70 p-4 shadow-2xs">
              <div className="rounded-xl border border-blue-100 bg-white p-3.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-blue-900">
                  <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                  <span>AI Bölge Özeti</span>
                </div>
                {isSessionLoading ? (
                  <p className="text-xs text-slate-500">Bölge analizi hazırlanıyor...</p>
                ) : (
                  <>
                    <p className="text-xs leading-relaxed text-slate-700 sm:text-sm">
                      {assistantSession?.brief_analysis}
                    </p>
                    <p className="mt-2.5 border-t border-slate-100 pt-2 text-xs font-bold text-emerald-800 sm:text-sm">
                      {assistantSession?.question || "Siz ise bu alanda ne yapmayı düşünüyorsunuz?"}
                    </p>
                  </>
                )}
              </div>

              {suggestedIntents.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {suggestedIntents.map((intent) => (
                    <button
                      key={intent}
                      type="button"
                      disabled={isLoading}
                      onClick={() => handleIntentClick(intent)}
                      className="cursor-pointer rounded-full border border-emerald-300 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-900 shadow-2xs transition hover:border-blue-500 hover:bg-blue-50 hover:text-blue-900 disabled:opacity-60"
                    >
                      {intent}
                    </button>
                  ))}
                </div>
              )}

              <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
                <input
                  id="scenario-prompt-input"
                  type="text"
                  value={promptText}
                  onChange={(e) => setPromptText(e.target.value)}
                  placeholder='Örn: "bahçeye ne ekeyim" veya "400 ağaç dikip baca filtresi takalım"'
                  className="flex-1 rounded-xl border border-blue-200 bg-white px-3.5 py-2.5 text-sm text-slate-800 placeholder-slate-400 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
                />
                <button
                  type="submit"
                  disabled={isLoading || !promptText.trim()}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-600 to-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-emerald-700 hover:to-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <Play className="h-4 w-4" />
                  <span>{isLoading ? "Uygulanıyor..." : "Uygula / Simüle Et"}</span>
                </button>
              </form>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/70 px-4 py-3">
              <div className="flex min-w-0 flex-1 items-start gap-2">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <p className="text-xs font-medium leading-relaxed text-slate-800 sm:text-sm">
                  {payload?.short_caption || "Senaryo uygulandı, metrikler güncellendi."}
                </p>
              </div>
              <button
                type="button"
                onClick={onReopenDecisionBox}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-lg border border-blue-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-blue-800 transition hover:bg-blue-50"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" />
                <span>Senaryo Kutusu</span>
              </button>
            </div>
          )}

          {payload?.kpi_cards && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {payload.kpi_cards.map((card) => (
                <div
                  key={card.id}
                  className="rounded-2xl border border-blue-100 bg-gradient-to-b from-white to-slate-50/70 p-4 shadow-2xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-600">
                      {card.label}
                    </span>
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-extrabold text-emerald-700">
                      {card.delta}
                    </span>
                  </div>

                  <div className="mt-3 flex items-center gap-2 text-sm font-bold">
                    <span className="text-slate-400 line-through">
                      {card.before}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-blue-600" />
                    <span className="text-lg font-black text-blue-950">
                      {card.after}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {barData.length > 0 && (
            <div className="rounded-2xl border border-blue-100 bg-white p-4 shadow-2xs">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-bold text-blue-950">
                  Önce / Sonra Çevresel Karşılaştırma
                </h4>
                <span className="text-[11px] font-medium text-slate-500">
                  Müdahale Etkisi
                </span>
              </div>

              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={barData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "12px",
                        borderColor: "#bfdbfe",
                        fontSize: "12px"
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Bar dataKey="Önce" fill="#94a3b8" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Sonra" fill="#10b981" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {forecastData.length > 0 && (
            <div className="rounded-2xl border border-blue-100 bg-white p-4 shadow-2xs">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-bold text-blue-950">
                  5 Günlük Hava Kalitesi (AQI) Tahmin Eğrisi
                </h4>
                <span className="text-[11px] font-medium text-emerald-700">
                  Düşük değer daha temiz hava
                </span>
              </div>

              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={forecastData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#475569" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "12px",
                        borderColor: "#bfdbfe",
                        fontSize: "12px"
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Line
                      type="monotone"
                      dataKey="Müdahalesiz"
                      stroke="#2563eb"
                      strokeWidth={2.5}
                      dot={{ r: 3 }}
                    />
                    <Line
                      type="monotone"
                      dataKey="Müdahale Sonrası"
                      stroke="#059669"
                      strokeWidth={3}
                      dot={{ r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            {visualHints && (
              <div className="inline-flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-1.5 text-xs font-medium text-emerald-900">
                <Trees className="h-3.5 w-3.5 text-emerald-600" />
                <span>+{visualHints.added_trees} Ağaç</span>
                <span>•</span>
                <span>{visualHints.solar_buildings} Bina GES</span>
              </div>
            )}

            {missingFields.length > 0 && (
              <div className="inline-flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-[11px] font-medium text-amber-800">
                <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
                <span>Eksik sensör verileri referans değerlerle tamamlandı</span>
              </div>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}