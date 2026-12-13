import React, { useEffect, useRef, useState } from "react";
import HeroSection from "./components/HeroSection";
import DigitalTwinSection from "./components/DigitalTwinSection";
import { fetchEnvironmentSummary } from "./services/citycoApi";
import "./styles/cityco.css";

export default function App() {
  const stageTrackRef = useRef(null);
  const mapSectionRef = useRef(null);
  const [scrollProgress, setScrollProgress] = useState(0);
  const [envData, setEnvData] = useState(null);

  useEffect(() => {
    let active = true;
    fetchEnvironmentSummary().then((result) => {
      if (active) setEnvData(result);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!envData) return;

    let rafId = null;

    const updateProgress = () => {
      rafId = null;
      const track = stageTrackRef.current;
      if (!track) return;

      const scrollableDistance = Math.max(1, track.offsetHeight - window.innerHeight);
      const currentScroll = Math.max(0, -track.getBoundingClientRect().top);
      const nextProgress = Math.max(0, Math.min(1, currentScroll / scrollableDistance));

      setScrollProgress((prev) => (Math.abs(prev - nextProgress) > 0.002 ? nextProgress : prev));
    };

    const onScroll = () => {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(updateProgress);
      }
    };

    updateProgress();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [envData]);

  const handleScrollToMap = () => {
    const track = stageTrackRef.current;
    if (!track) return;
    const targetTop = track.offsetTop + Math.max(0, track.offsetHeight - window.innerHeight);
    window.scrollTo({ top: targetTop, behavior: "smooth" });
  };

  if (!envData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white text-sm font-medium text-slate-600">
        CityCo yükleniyor...
      </div>
    );
  }

  return (
    <main id="top">
      <div ref={stageTrackRef} className="cityco-stage-track">
        <div className="cityco-sticky-viewport">
          <HeroSection
            onScrollToMap={handleScrollToMap}
            locationName={envData.location.name}
            scrollProgress={scrollProgress}
          />
          <DigitalTwinSection
            sectionRef={mapSectionRef}
            data={envData}
            scrollProgress={scrollProgress}
          />
        </div>
      </div>
    </main>
  );
}