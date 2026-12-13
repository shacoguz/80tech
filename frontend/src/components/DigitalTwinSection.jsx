import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Building2, FlaskConical, Loader2, TriangleAlert, X } from "lucide-react";
import { CityMap3D } from "@digitalTwin/map/CityMap3D";
import { buildScenarioOverlay } from "@digitalTwin/map/ScenarioOverlayLayer";
import { TURKEY_OVERVIEW } from "../services/citycoApi";
import LocationSearch from "./LocationSearch";
import LocationInfoPanel, { LocationEmptyHint } from "./LocationInfoPanel";
import { CHAT_EDGE_GAP, CHAT_PANEL_WIDTH } from "./ChatWidget";

const fmt = (v, digits = 0) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) : null);
const PANEL_WIDTH = 320; // px
const PANEL_GAP = 12;
const DETAIL_ZOOM = 16.2;

/**
 * Sohbet penceresi açıkken sağdaki bilgi paneli, pencerenin altında kalmayacak kadar sola kaydırılır.
 * Yer yoksa (dar ekran) panel geçici olarak küçültülür. Harita alanı daraltılmaz; panel harita üstünde yüzer.
 */
function usePanelPlacement(frameRef, chatView) {
  const [placement, setPlacement] = useState({ right: PANEL_GAP, forceMinimize: false });
  useLayoutEffect(() => {
    const compute = () => {
      const frame = frameRef.current;
      if (!frame || chatView !== "open" || window.innerWidth < 640) {
        setPlacement((p) => (p.right === PANEL_GAP && !p.forceMinimize ? p : { right: PANEL_GAP, forceMinimize: false }));
        return;
      }
      const rect = frame.getBoundingClientRect();
      const chatLeft = window.innerWidth - CHAT_EDGE_GAP - Math.min(CHAT_PANEL_WIDTH, window.innerWidth - 40);
      const right = Math.max(PANEL_GAP, Math.ceil(rect.right - chatLeft + PANEL_GAP));
      const fits = rect.width - right - PANEL_WIDTH >= 220; // haritanın solunda kullanılabilir alan kalsın
      setPlacement((p) => (p.right === right && p.forceMinimize === !fits ? p : { right, forceMinimize: !fits }));
    };
    compute();
    window.addEventListener("resize", compute);
    return () => window.removeEventListener("resize", compute);
  }, [frameRef, chatView]);
  return placement;
}

// Haritadaki temsili senaryo katmanının açıklaması: işaretler gerçek dikim/kurulum yeri değildir.
function ScenarioLegend({ hints }) {
  const legend = buildScenarioOverlay(hints).legend;
  if (!legend) return null;
  return (
    <div className="mt-1 space-y-0.5 leading-snug">
      {legend.trees > 0 && (
        <p className="flex items-center gap-1.5">
          <i className="inline-block h-2.5 w-2.5 rounded-full border border-emerald-50 bg-green-600" />
          {legend.trees} ağaç · 1 işaret ≈ {legend.treesPerMarker} ağaç
        </p>
      )}
      {legend.solar > 0 && (
        <p className="flex items-center gap-1.5">
          <i className="inline-block h-2.5 w-2.5 rounded-full border-2 border-blue-900 bg-amber-500" />
          {legend.solar} binada GES · 1 işaret ≈ {legend.solarPerMarker} bina
        </p>
      )}
      {legend.greenAreaM2 > 0 && <p>Eklenen yeşil alan ≈ {Math.round(legend.greenAreaM2).toLocaleString("tr-TR")} m²</p>}
      <p className="text-slate-500">
        Kesikli çizgi: {legend.radius} m analiz alanı. Yerleşim temsilidir; gerçek dikim yeri veya çatı tespiti değildir.
      </p>
    </div>
  );
}

export default function DigitalTwinSection({
  sectionRef,
  location,
  onLocationChange,
  data,
  revealed = true,
  chatView,
  onOpenChat,
  onOpenAnalysis,
  scenarioOverlay = null,
  onClearScenario
}) {
  // Kaydırma animasyonu CSS'tedir (--stage-p); bu bileşen yalnızca seyrek eşik değişimlerinde render edilir.
  const isRevealed = revealed;

  const frameRef = useRef(null);
  const [selectedBuilding, setSelectedBuilding] = useState(null);
  const [flyToTarget, setFlyToTarget] = useState(null);
  const [panelMinimized, setPanelMinimized] = useState(false);
  const placement = usePanelPlacement(frameRef, chatView);

  const profile = data.profile.status === "ready" ? data.profile.data : null;
  const selectedPoint = useMemo(
    () => (location ? { latitude: location.latitude, longitude: location.longitude } : null),
    [location?.latitude, location?.longitude] // eslint-disable-line react-hooks/exhaustive-deps
  );

  // Harita ekranı ilk kez tamamen açıldığında: konum seçiliyse oraya, değilse Türkiye genel görünümüne uçulur.
  // Genel görünüm bir analiz konumu DEĞİLDİR; hiçbir veri isteği başlatmaz.
  useEffect(() => {
    if (!isRevealed || flyToTarget) return;
    setFlyToTarget(location
      ? { latitude: location.latitude, longitude: location.longitude, zoom: DETAIL_ZOOM, key: Date.now() }
      : { ...TURKEY_OVERVIEW, key: Date.now() });
  }, [isRevealed]); // eslint-disable-line react-hooks/exhaustive-deps

  // Konum değişince eski konumun bina seçimi temizlenir ve panel yeniden açılır.
  useEffect(() => {
    setSelectedBuilding(null);
    if (location) setPanelMinimized(false);
  }, [location?.latitude, location?.longitude]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleMapSelect = (out) => {
    if (out?.coordinates == null) return;
    const [longitude, latitude] = out.coordinates;
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return;
    onLocationChange({ latitude, longitude, label: null, source: "map" });
    // Genel ölçekte (ör. Türkiye görünümü) tıklanınca seçilen noktaya yakınlaşılır.
    if (typeof out.map_zoom === "number" && out.map_zoom < 11) {
      setFlyToTarget({ latitude, longitude, zoom: 15.5, key: Date.now() });
    }
  };

  const handleSearchSelect = (r) => {
    onLocationChange({ latitude: r.latitude, longitude: r.longitude, label: r.label || null, source: "search" });
    setFlyToTarget({
      latitude: r.latitude,
      longitude: r.longitude,
      zoom: r.isArea ? 13 : DETAIL_ZOOM,
      key: Date.now()
    });
  };

  const buildingHeight = selectedBuilding
    ? selectedBuilding.height_m != null
      ? `${fmt(selectedBuilding.height_m, 1)} m (OSM kayıtlı)`
      : selectedBuilding.estimated_height_m != null
        ? `${fmt(selectedBuilding.estimated_height_m, 1)} m (tahmini)`
        : "yükseklik bilinmiyor"
    : null;

  const panelMin = panelMinimized || placement.forceMinimize;

  return (
    <section
      ref={sectionRef}
      id="digital-twin-map"
      aria-label="CityCo Dijital İkiz Harita Ekranı"
      className="cityco-map-layer px-4 py-6 md:px-10 md:py-8"
    >
      <div className="mx-auto flex max-w-7xl flex-col gap-4">
        <div className="relative z-30 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-100 bg-white px-4 py-3 shadow-xs">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-blue-950">Dijital İkiz Harita Alanı</h2>
              <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                {profile?.meta?.is_mock ? "Örnek veri (test modu)" : "Gerçek veri · Open-Meteo · CAMS · OSM · PVGIS"}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {location ? "Haritada başka bir noktaya tıklayarak veya arayarak konumu değiştirebilirsiniz." : "Analiz etmek istediğiniz konumu haritadan seçin veya arayın."}
              {buildingHeight && (
                <span className="ml-2 inline-flex items-center gap-1 text-slate-600">
                  <Building2 className="h-3.5 w-3.5" /> Seçili bina: {buildingHeight}
                </span>
              )}
            </p>
          </div>
          <LocationSearch onSelect={handleSearchSelect} />
        </div>

        <div ref={frameRef}
          className={`cityco-map-frame relative h-[calc(100svh-10.5rem)] min-h-[380px] overflow-hidden rounded-2xl border border-blue-200 bg-slate-950 shadow-sm ${location && !panelMin ? "has-info-panel" : ""}`}
          style={{ "--cityco-panel-offset": `${placement.right + PANEL_WIDTH + 8}px` }}>
          <div className="cityco-map-host absolute inset-0">
            <CityMap3D
              externalEnvData={profile}
              flyToTarget={flyToTarget}
              selectedPoint={selectedPoint}
              onSelectLocation={handleMapSelect}
              onSelectBuilding={setSelectedBuilding}
              isSimulated={false}
              showSimulationToggle={false}
              showCoordinatePopup={false}
              scenarioOverlay={scenarioOverlay}
              animationsPaused={!isRevealed}
            />
          </div>
          {!isRevealed && (
            // Geçiş animasyonu sırasında fare tekerleği haritayı değil sayfayı kaydırsın.
            <div className="absolute inset-0 z-30" aria-hidden="true" />
          )}

          {/* Sağ: konum bilgi paneli (veya konum seçilmediyse yönlendirme). Alt kısımda sohbet balonuna yer bırakılır. */}
          <div className="cityco-info-panel-slot pointer-events-none absolute top-3 z-20 flex flex-col items-end"
            style={{ right: `${placement.right}px`, width: `min(${PANEL_WIDTH}px, calc(100% - 24px))` }}>
            {location && (
              <LocationInfoPanel
                key={`${location.latitude},${location.longitude}`}
                location={location}
                data={data}
                minimized={panelMin}
                onMinimize={() => setPanelMinimized(true)}
                onRestore={() => setPanelMinimized(false)}
                onOpenAnalysis={onOpenAnalysis}
                onAskAi={onOpenChat}
              />
            )}
          </div>
          {scenarioOverlay && (
            <div className="absolute bottom-9 left-3 z-20 max-w-[min(320px,calc(100%-24px))] rounded-xl border border-emerald-300/70 bg-white/95 px-3 py-2 text-[11px] text-slate-700 shadow-md">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-bold uppercase tracking-wide text-emerald-800">
                  <FlaskConical className="h-3.5 w-3.5" /> Simülasyon görselleştirmesi
                </span>
                <button type="button" onClick={onClearScenario} aria-label="Senaryo katmanını gizle"
                  className="rounded-md p-0.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <ScenarioLegend hints={scenarioOverlay} />
            </div>
          )}

          {!location && isRevealed && (
            <div className="pointer-events-none absolute inset-x-0 bottom-14 z-20 flex justify-center px-4">
              <LocationEmptyHint />
            </div>
          )}

          {location && data.profile.status === "loading" && (
            <div className="pointer-events-none absolute bottom-12 left-1/2 z-20 inline-flex -translate-x-1/2 items-center gap-2 rounded-full bg-slate-950/75 px-3.5 py-1.5 text-[11px] font-medium text-sky-100 backdrop-blur-xs">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Binalar ve yeşil alanlar yükleniyor…
            </div>
          )}
          {location && data.profile.status === "error" && (
            <div className="absolute bottom-12 left-1/2 z-20 inline-flex max-w-[70%] -translate-x-1/2 items-center gap-2 rounded-xl border border-amber-300 bg-amber-50/95 px-3 py-1.5 text-[11px] font-medium text-amber-800 shadow-sm">
              <TriangleAlert className="h-3.5 w-3.5 shrink-0" /> Bina/yeşil alan katmanları yüklenemedi: {data.profile.error}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
