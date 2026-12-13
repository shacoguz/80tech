import React, { useEffect, useRef, useState } from "react";
import HeroSection from "./components/HeroSection";
import DigitalTwinSection from "./components/DigitalTwinSection";
import EnvironmentalAnalysis from "./components/EnvironmentalAnalysis";
import {
  coordKey,
  createLatestRequest,
  DEFAULT_LOCATION,
  fetchLocationProfile,
  locationLabel,
  userFacingError
} from "./services/citycoApi";
import "./styles/cityco.css";

export default function App() {
  const stageTrackRef = useRef(null);
  const mapSectionRef = useRef(null);
  const [scrollProgress, setScrollProgress] = useState(0);
  const [coord, setCoord] = useState({ latitude: DEFAULT_LOCATION.latitude, longitude: DEFAULT_LOCATION.longitude });
  // Konum profili yalnızca ait olduğu koordinatın anahtarıyla saklanır: eski konumun verisi yenisine karışmaz.
  const [profileState, setProfileState] = useState({ key: null, loading: true, error: null, profile: null });
  const profileRequest = useRef(createLatestRequest());

  useEffect(() => {
    const key = coordKey(coord);
    setProfileState({ key, loading: true, error: null, profile: null });
    profileRequest.current((signal) => fetchLocationProfile(coord, { signal }))
      .then(({ stale, value }) => {
        if (!stale) setProfileState({ key, loading: false, error: null, profile: value });
      })
      .catch((err) => setProfileState({ key, loading: false, error: userFacingError(err), profile: null }));
  }, [coord]);

  useEffect(() => {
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
  }, []);

  const isCurrentProfile = profileState.key === coordKey(coord);
  const currentProfileState = isCurrentProfile ? profileState : { key: null, loading: true, error: null, profile: null };
  const heroLocation = isCurrentProfile && profileState.profile
    ? locationLabel(profileState.profile, coord)
    : DEFAULT_LOCATION.name;

  return (
    <main id="top">
      <div ref={stageTrackRef} className="cityco-stage-track">
        <div className="cityco-sticky-viewport">
          <HeroSection
            locationName={heroLocation}
            scrollProgress={scrollProgress}
          />
          <DigitalTwinSection
            sectionRef={mapSectionRef}
            coord={coord}
            onCoordChange={setCoord}
            profileState={currentProfileState}
            scrollProgress={scrollProgress}
          />
        </div>
      </div>
      <EnvironmentalAnalysis
        coord={coord}
        profileState={currentProfileState}
        locationName={currentProfileState.profile ? locationLabel(currentProfileState.profile, coord) : null}
      />
    </main>
  );
}
