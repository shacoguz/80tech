import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import HeroSection from "./components/HeroSection";
import DigitalTwinSection from "./components/DigitalTwinSection";
import EnvironmentalAnalysis from "./components/EnvironmentalAnalysis";
import ChatWidget from "./components/ChatWidget";
import { useLocationData } from "./hooks/useLocationData";
import { addressLabel, coordLabel } from "./services/citycoApi";
import "./styles/cityco.css";

export default function App() {
  const stageTrackRef = useRef(null);
  const mapSectionRef = useRef(null);
  const stageRef = useRef(null);
  // Kaydırma ilerlemesi React state'i DEĞİLDİR: her karede tüm uygulamayı (harita dahil) yeniden çizdirmemek için
  // yalnızca CSS değişkeni (--stage-p) güncellenir. React yalnızca seyrek değişen eşiklerde güncellenir.
  const [stage, setStage] = useState({ revealed: false, heroGone: false });
  // Başlangıçta seçili konum YOK: kullanıcı seçim yapana kadar hiçbir çevresel veri veya AI isteği yapılmaz.
  const [selectedLocation, setSelectedLocation] = useState(null); // { latitude, longitude, label, source }
  const [chatView, setChatView] = useState("closed"); // closed | open | minimized
  const [analysisOpen, setAnalysisOpen] = useState(false);

  const data = useLocationData(selectedLocation);
  const closeAnalysis = useCallback(() => setAnalysisOpen(false), []);
  // Haritadaki temsili senaryo katmanı (yalnızca bir sohbet mesajının senaryosu; konum değişince temizlenir).
  const [scenarioOverlay, setScenarioOverlay] = useState(null); // { id, hints }
  const toggleScenarioOverlay = useCallback((id, hints) => {
    setScenarioOverlay((prev) => (prev?.id === id ? null : { id, hints }));
  }, []);
  useEffect(() => {
    setScenarioOverlay(null);
  }, [selectedLocation?.latitude, selectedLocation?.longitude]);

  const handleLocationChange = useCallback((next) => {
    setSelectedLocation((prev) =>
      prev && prev.latitude === next.latitude && prev.longitude === next.longitude && prev.label === next.label ? prev : next
    );
  }, []);

  useEffect(() => {
    let rafId = null;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)");

    const updateProgress = () => {
      rafId = null;
      const track = stageTrackRef.current;
      const viewport = stageRef.current;
      if (!track || !viewport) return;
      if (reduceMotion?.matches) {
        // Hareket azaltma: açılış ve harita alt alta durur, kaydırmaya bağlı animasyon yok.
        viewport.style.setProperty("--stage-p", "1");
        setStage((prev) => (prev.revealed ? prev : { revealed: true, heroGone: false }));
        return;
      }
      const scrollableDistance = Math.max(1, track.offsetHeight - window.innerHeight);
      const currentScroll = Math.max(0, -track.getBoundingClientRect().top);
      const p = Math.max(0, Math.min(1, currentScroll / scrollableDistance));
      viewport.style.setProperty("--stage-p", p.toFixed(4));
      const next = { revealed: p > 0.9, heroGone: p > 0.995 };
      setStage((prev) =>
        prev.revealed === next.revealed && prev.heroGone === next.heroGone ? prev : next
      );
    };

    const onScroll = () => {
      if (rafId === null) rafId = window.requestAnimationFrame(updateProgress);
    };

    updateProgress();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    reduceMotion?.addEventListener?.("change", onScroll);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      reduceMotion?.removeEventListener?.("change", onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, []);

  // Konum adı: arama sonucu etiketi > ters coğrafi kodlama (Nominatim) > koordinat.
  const locationName = useMemo(() => {
    if (!selectedLocation) return null;
    return selectedLocation.label || addressLabel(data.place.data?.address) || coordLabel(selectedLocation);
  }, [selectedLocation, data.place.data]);

  const profileState = {
    profile: data.profile.status === "ready" ? data.profile.data : null,
    loading: data.profile.status === "loading",
    error: data.profile.status === "error" ? data.profile.error : null
  };

  return (
    <main id="top">
      <div ref={stageTrackRef} className="cityco-stage-track">
        <div ref={stageRef} className="cityco-sticky-viewport">
          <HeroSection hidden={stage.heroGone} />
          <DigitalTwinSection
            sectionRef={mapSectionRef}
            location={selectedLocation}
            onLocationChange={handleLocationChange}
            data={data}
            revealed={stage.revealed}
            scenarioOverlay={scenarioOverlay?.hints || null}
            onClearScenario={() => setScenarioOverlay(null)}
            chatView={chatView}
            onOpenChat={() => setChatView("open")}
            onOpenAnalysis={() => setAnalysisOpen(true)}
          />
        </div>
      </div>

      <EnvironmentalAnalysis
        open={analysisOpen && Boolean(selectedLocation)}
        onClose={closeAnalysis}
        coord={selectedLocation}
        profileState={profileState}
        locationName={locationName}
        onRetry={() => data.retry("profile")}
      />

      <ChatWidget
        location={selectedLocation}
        locationName={locationName}
        view={chatView}
        onViewChange={setChatView}
        scenarioOverlayId={scenarioOverlay?.id || null}
        onToggleScenarioOverlay={toggleScenarioOverlay}
      />
    </main>
  );
}
