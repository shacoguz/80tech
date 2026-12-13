import React, { memo } from "react";
import { ChevronDown } from "lucide-react";

// Açılış ekranı: haritanın ÜSTÜNDE, opak ve bağımsız bir katmandır (harita, bilgi paneli ve harita düğmeleri
// arkasından görünmez). Kaydırma animasyonu yalnızca CSS değişkeni --stage-p ile transform/opacity üzerinden
// yapılır; bileşen kaydırma sırasında yeniden render edilmez.
function HeroSection({ hidden = false }) {
  const scrollToMap = () => {
    const track = document.querySelector(".cityco-stage-track");
    if (!track) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    window.scrollTo({ top: track.offsetTop + track.offsetHeight - window.innerHeight, behavior: reduce ? "auto" : "smooth" });
  };

  return (
    <header className="cityco-hero-layer" aria-hidden={hidden || undefined} style={hidden ? { visibility: "hidden" } : undefined}>
      <div className="cityco-hero-media" aria-hidden="true">
        <img src="/images/earth-hero.jpg" alt="" className="cityco-hero-image" decoding="async" fetchPriority="high" />
        <div className="cityco-hero-scrim" />
      </div>

      <nav className="cityco-hero-content relative z-10 mx-auto flex w-full max-w-6xl items-center px-6 pt-7 md:px-12">
        <a href="#top" className="text-4xl font-black tracking-tight text-white sm:text-5xl" style={{ textShadow: "0 2px 18px rgba(2,6,23,0.55)" }}>
          cityco
        </a>
      </nav>

      <div className="cityco-hero-content relative z-10 mx-auto flex w-full max-w-4xl flex-1 flex-col items-center justify-center px-6 text-center">
        <span className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.06] px-3.5 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-200/90">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          Kentsel dijital ikiz
        </span>
        <h1 className="cityco-hero-title text-5xl font-black tracking-tight sm:text-6xl md:text-7xl">Sizin için en iyisi</h1>
        <p className="mt-6 max-w-2xl text-base leading-relaxed text-slate-200 sm:text-lg" style={{ textShadow: "0 1px 12px rgba(2,6,23,0.7)" }}>
          Hava kalitesi, güneş potansiyeli ve yeşil alan verilerini gerçek kaynaklardan okuyun;{" "}
          <span className="font-semibold text-white">ağaçlandırma ve güneş paneli senaryolarını</span> tek haritada test edin.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-xs font-medium text-slate-300/90">
          <span>Open-Meteo</span><span className="text-slate-500">·</span>
          <span>CAMS</span><span className="text-slate-500">·</span>
          <span>OpenStreetMap</span><span className="text-slate-500">·</span>
          <span>PVGIS</span>
        </div>
      </div>

      <button
        type="button"
        onClick={scrollToMap}
        className="cityco-hero-content cityco-hero-cue relative z-10 mx-auto mb-8 flex flex-col items-center gap-1.5 text-sm font-medium text-slate-200 transition hover:text-white focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-emerald-300"
      >
        Keşfetmeye başlayın
        <ChevronDown className="cityco-hero-arrow h-5 w-5" aria-hidden="true" />
      </button>
    </header>
  );
}

export default memo(HeroSection);
