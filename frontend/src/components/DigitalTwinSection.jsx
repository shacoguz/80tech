import React, { useEffect, useMemo, useState } from "react";
import { BarChart3, Building2, Layers, Loader2, MapPin, MessageSquare, Sun, TriangleAlert, Wind } from "lucide-react";
import { CityMap3D } from "@digitalTwin/map/CityMap3D";
import { normalizeLocationProfile } from "@digitalTwin/environment/ExternalDataAdapter";
import { coordKey, formatPercent, locationLabel } from "../services/citycoApi";
import ScenarioDrawer from "./ScenarioDrawer";

const fmt = (v, digits = 0) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) : null);

export default function DigitalTwinSection({ sectionRef, coord, onCoordChange, profileState, scrollProgress = 1 }) {
  const clamped = Math.max(0, Math.min(1, scrollProgress));
  const revealRatio = Math.max(0, Math.min(1, (clamped - 0.12) / 0.88));
  const mapTranslateYPct = (1 - revealRatio) * 38;
  const mapOpacity = 0.08 + revealRatio * 0.92;
  const isRevealed = revealRatio > 0.985;

  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [selectedBuilding, setSelectedBuilding] = useState(null);
  const [flyToTarget, setFlyToTarget] = useState(null);

  const { profile, loading, error } = profileState;
  const normalized = useMemo(() => (profile ? normalizeLocationProfile(profile) : null), [profile]);
  const t = normalized?.telemetry;
  const locationName = profile ? locationLabel(profile, coord) : null;

  // Harita ekranı ilk kez tamamen açıldığında kamera dünya görünümünden seçili konuma uçar.
  useEffect(() => {
    if (isRevealed && !flyToTarget) setFlyToTarget({ ...coord, key: Date.now() });
  }, [isRevealed]); // eslint-disable-line react-hooks/exhaustive-deps

  // Konum değişince eski konumun bina seçimi temizlenir.
  useEffect(() => setSelectedBuilding(null), [coord]);

  const handleSelectLocation = (out) => {
    if (out?.latitude == null || out?.longitude == null) return;
    onCoordChange({ latitude: out.latitude, longitude: out.longitude });
    setIsDrawerOpen(true);
  };

  const chip = (value, unit, missing = "veri yok") => (loading ? "…" : value == null ? missing : `${value}${unit}`);
  const buildingHeight = selectedBuilding
    ? selectedBuilding.height_m != null
      ? `${fmt(selectedBuilding.height_m, 1)} m (OSM kayıtlı)`
      : selectedBuilding.estimated_height_m != null
        ? `${fmt(selectedBuilding.estimated_height_m, 1)} m (tahmini)`
        : "yükseklik bilinmiyor"
    : null;

  return (
    <section
      ref={sectionRef}
      id="digital-twin-map"
      aria-label="CityCo Dijital İkiz Harita Ekranı"
      className="cityco-map-layer px-6 py-10 md:px-12"
      style={{
        transform: `translate3d(0, ${mapTranslateYPct}%, 0)`,
        opacity: mapOpacity
      }}
    >
      <div className="mx-auto flex max-w-6xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-blue-100 bg-white p-5 shadow-xs">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-blue-950">
                Dijital İkiz Harita Alanı
              </h2>
              <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                {profile?.meta?.is_mock ? "Örnek veri (test modu)" : "Gerçek veri · CAMS model · Open-Meteo · OSM · PVGIS"}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Aktif Konum:{" "}
              <strong className="text-slate-800">
                {loading ? "Konum verisi yükleniyor…" : locationName || `${coord.latitude.toFixed(4)}, ${coord.longitude.toFixed(4)}`}
              </strong>
              {buildingHeight && (
                <span className="ml-2 inline-flex items-center gap-1 text-xs text-slate-500">
                  <Building2 className="h-3.5 w-3.5" />
                  Seçili bina: {buildingHeight}
                </span>
              )}
            </p>
            {error && <p className="mt-1 text-xs font-medium text-red-600">{error}</p>}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
            <div className="flex items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-3.5 py-2 text-blue-800"
              title="Avrupa AQI — CAMS model (istasyon ölçümü değil)">
              <Wind className="h-4 w-4 text-blue-600" />
              <span>AQI: {chip(fmt(t?.aqi), "")} <span className="font-normal text-blue-700/80">(model)</span></span>
            </div>
            <div className="flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-emerald-800"
              title="Anlık yatay güneş ışınımı (Open-Meteo model)">
              <Sun className="h-4 w-4 text-emerald-600" />
              <span>Güneş: {chip(fmt(t?.solar_radiation_wm2), " W/m²")}</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2 text-sky-900"
              title="OSM kayıtlı yeşil alan oranı (300 m)">
              <Layers className="h-4 w-4 text-sky-700" />
              <span>Yeşil alan: {chip(formatPercent(t?.green_ratio_pct), "")}</span>
            </div>
            <a
              href="#cevresel-analiz"
              className="inline-flex items-center gap-1.5 rounded-xl border border-blue-200 bg-white px-3.5 py-2 text-blue-800 shadow-xs transition hover:bg-blue-50"
            >
              <BarChart3 className="h-3.5 w-3.5" />
              <span>Çevresel Analiz</span>
            </a>
            <button
              type="button"
              onClick={() => setIsDrawerOpen((v) => !v)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-white shadow-xs transition hover:bg-blue-700"
            >
              <MessageSquare className="h-3.5 w-3.5" />
              <span>{isDrawerOpen ? "Asistanı Gizle" : "CityCo AI Asistanı"}</span>
            </button>
          </div>
        </div>

        <div className="cityco-map-frame relative h-[calc(100svh-15.5rem)] min-h-[340px] overflow-hidden rounded-2xl border border-blue-200 bg-slate-950 shadow-sm">
          <div className="cityco-map-host absolute inset-0">
            <CityMap3D
              externalEnvData={profile}
              flyToTarget={flyToTarget}
              onSelectLocation={handleSelectLocation}
              onSelectBuilding={setSelectedBuilding}
            />
          </div>
          {!isRevealed && (
            // Geçiş animasyonu sırasında fare tekerleği haritayı değil sayfayı kaydırsın.
            <div className="absolute inset-0 z-30" aria-hidden="true" />
          )}
          {loading && (
            <div className="pointer-events-none absolute left-1/2 top-16 z-20 inline-flex -translate-x-1/2 items-center gap-2 rounded-full bg-slate-950/75 px-4 py-1.5 text-xs font-medium text-sky-100 backdrop-blur-xs">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Konum verileri yükleniyor…
            </div>
          )}
          {!loading && error && (
            <div className="absolute left-1/2 top-16 z-20 inline-flex max-w-[80%] -translate-x-1/2 items-center gap-2 rounded-xl border border-red-300 bg-red-50/95 px-4 py-2 text-xs font-medium text-red-700 shadow-sm">
              <TriangleAlert className="h-4 w-4 shrink-0" /> Konum verileri yüklenemedi: {error}
            </div>
          )}
          {isRevealed && !isDrawerOpen && (
            <div className="pointer-events-none absolute bottom-10 left-4 z-20 max-w-[60%] rounded-full bg-slate-950/70 px-4 py-1.5 text-xs font-medium text-sky-100 backdrop-blur-xs">
              <MapPin className="mr-1 inline h-3.5 w-3.5" />
              Haritada bir konuma tıklayın; CityCo AI o konumun gerçek verileriyle konuşur.
            </div>
          )}
        </div>
      </div>

      <ScenarioDrawer
        key={coordKey(coord)}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        coord={coord}
        locationName={locationName}
        profileReady={Boolean(profile) && !loading}
        profileError={error}
      />
    </section>
  );
}
