import React from "react";
import { ArrowDown, MapPin } from "lucide-react";

// Alternatif: görseli src/assets/earth-hero.jpg içine koyarsan alttaki satırı açıp backgroundImage'da kullanabilirsin:
// import earthHeroImg from "../assets/earth-hero.jpg";

export default function HeroSection({ onScrollToMap, locationName, scrollProgress = 0 }) {
  const clamped = Math.max(0, Math.min(1, scrollProgress));
  const translateYPct = -(clamped * 42);
  const scaleValue = 1 + clamped * 0.08;
  const opacityValue = 1 - clamped * 0.88;
  const blurPx = clamped * 5;

  return (
    <header
      className="cityco-hero-layer px-6 py-8 text-white md:px-12"
      style={{
        backgroundImage: "url('/images/earth-hero.jpg')",
        transform: `translate3d(0, ${translateYPct}%, 0) scale(${scaleValue})`,
        opacity: opacityValue,
        filter: `blur(${blurPx}px)`,
        pointerEvents: clamped > 0.78 ? "none" : "auto"
      }}
    >
      <div className="cityco-hero-scrim" aria-hidden="true" />

      <nav className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between">
        <a
          href="#top"
          className="text-2xl font-extrabold tracking-tight text-white drop-shadow-sm transition hover:text-emerald-300"
        >
          cityco
        </a>

        <div className="inline-flex items-center gap-2 rounded-full border border-emerald-300/40 bg-slate-950/45 px-4 py-1.5 text-sm font-medium text-emerald-100 backdrop-blur-md">
          <MapPin className="h-4 w-4 text-sky-300" />
          <span>{locationName}</span>
        </div>
      </nav>

      <div className="relative z-10 mx-auto my-auto flex max-w-3xl flex-col items-center py-16 text-center">
        <span className="mb-4 inline-flex items-center rounded-full border border-sky-300/40 bg-slate-950/45 px-4 py-1 text-xs font-semibold uppercase tracking-wider text-sky-200 backdrop-blur-md">
          Sürdürülebilir Şehir Dijital İkizi
        </span>

        <h1 className="bg-gradient-to-r from-white via-emerald-100 to-sky-200 bg-clip-text text-5xl font-black tracking-tight text-transparent drop-shadow-md sm:text-6xl md:text-7xl">
          Sizin için en iyisi
        </h1>

        <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-100/95 drop-shadow-xs sm:text-lg">
          Hava kalitesi, güneş enerjisi potansiyeli ve kentsel müdahale
          senaryolarını tek ekranda inceleyin. Harita ekranına geçmek için
          scroll tekerleğiyle aşağı kaydırın.
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-4">
          <button
            type="button"
            onClick={onScrollToMap}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-blue-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg transition duration-300 hover:-translate-y-0.5 hover:from-emerald-400 hover:to-blue-500 active:translate-y-0"
          >
            <span>Haritaya Geç</span>
            <ArrowDown className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-center text-xs font-medium text-sky-100/90">
        <span>Scroll ile adım adım kaydırın — ana ekran yukarı kayarken harita açılır</span>
      </div>
    </header>
  );
}