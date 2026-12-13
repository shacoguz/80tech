import React from "react";
import { MapPin } from "lucide-react";

export default function HeroSection({ locationName, scrollProgress = 0 }) {
  const clamped = Math.max(0, Math.min(1, scrollProgress));
  const translateYPct = -(clamped * 38);
  const scaleValue = 1 + clamped * 0.06;
  const opacityValue = 1 - clamped * 0.22;
  const blurPx = clamped * 2.5;

  return (
    <header
      className="cityco-hero-layer px-6 py-8 text-white md:px-12"
      style={{
        backgroundImage: "url('/images/earth-hero.jpg')",
        transform: `translate3d(0, ${translateYPct}%, 0) scale(${scaleValue})`,
        opacity: opacityValue,
        filter: `blur(${blurPx}px)`,
        pointerEvents: clamped > 0.92 ? "none" : "auto"
      }}
    >
      <div className="cityco-hero-scrim" aria-hidden="true" />

      <nav className="relative z-20 mx-auto flex w-full max-w-6xl items-center justify-between">
        <a
          href="#top"
          className="text-4xl font-black tracking-tight text-white drop-shadow-lg transition hover:text-emerald-300 sm:text-5xl"
        >
          cityco
        </a>

        <div className="inline-flex items-center gap-2 rounded-full border border-emerald-300/45 bg-slate-950/65 px-4 py-1.5 text-sm font-medium text-emerald-100 backdrop-blur-md">
          <MapPin className="h-4 w-4 text-sky-300" />
          <span>{locationName}</span>
        </div>
      </nav>

      <div className="relative z-20 mx-auto my-auto flex max-w-3xl flex-col items-center py-16 text-center">
        <h1 className="bg-gradient-to-r from-white via-emerald-100 to-sky-200 bg-clip-text text-5xl font-black tracking-tight text-transparent drop-shadow-md sm:text-6xl md:text-7xl">
          Sizin için en iyisi
        </h1>

        <p className="mt-5 max-w-xl rounded-2xl bg-slate-950/50 px-5 py-3 text-base leading-relaxed text-slate-100 backdrop-blur-xs sm:text-lg">
          Hava kalitesi, güneş enerjisi potansiyeli ve kentsel müdahale
          senaryolarını tek ekranda inceleyin. Harita ekranına geçmek için
          scroll tekerleğiyle aşağı kaydırın.
        </p>
      </div>

      <div className="relative z-20 mx-auto flex w-full max-w-6xl items-center justify-center text-xs font-medium text-sky-100/95">
        <span className="rounded-full bg-slate-950/55 px-4 py-1.5 backdrop-blur-xs">
          Scroll ile adım adım kaydırın — ana ekran yukarı kayarken harita açılır
        </span>
      </div>
    </header>
  );
}