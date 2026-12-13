import React from "react";
import { Layers, Sun, Wind } from "lucide-react";

// Harita modülü hazır olduğunda @digitalTwin alias'ı üzerinden buradan içe alınabilir:
// import CityMap3D from "@digitalTwin/map/CityMap3D";

export default function DigitalTwinSection({ sectionRef, data, scrollProgress = 1 }) {
  const { location, environment, solar, meta } = data;
  const clamped = Math.max(0, Math.min(1, scrollProgress));
  const revealRatio = Math.max(0, Math.min(1, (clamped - 0.12) / 0.88));
  const mapTranslateYPct = (1 - revealRatio) * 38;
  const mapOpacity = 0.08 + revealRatio * 0.92;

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
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold text-blue-950">
                Dijital İkiz Harita Alanı
              </h2>
              <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                {meta.is_mock ? "Yedek Veri (Mock)" : meta.source}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Bölge: <strong className="text-slate-800">{location.name}</strong>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
            <div className="flex items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-3.5 py-2 text-blue-800">
              <Wind className="h-4 w-4 text-blue-600" />
              <span>AQI: {environment.aqi}</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-emerald-800">
              <Sun className="h-4 w-4 text-emerald-600" />
              <span>Güneş: {environment.solar_radiation_wm2} W/m²</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2 text-sky-900">
              <Layers className="h-4 w-4 text-sky-700" />
              <span>CO₂ Azaltım: {solar.annual_co2_offset_tons} ton/yıl</span>
            </div>
          </div>
        </div>

        <div className="flex min-h-[68vh] flex-col items-center justify-center rounded-2xl border-2 border-dashed border-blue-300 bg-white/95 p-8 text-center shadow-sm">
          <span className="rounded-full bg-blue-100 px-3.5 py-1 text-xs font-semibold text-blue-800">
            @digitalTwin Bağlantı Noktası
          </span>
          <h3 className="mt-4 text-lg font-bold text-slate-800">
            3D Harita Bileşeni Entegrasyona Hazır
          </h3>
          <p className="mt-2 max-w-md text-sm text-slate-600">
            Scroll ilerledikçe ana ekran yukarı kayarken harita katmanı
            kademeli açılır.{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-blue-700">
              @digitalTwin
            </code>{" "}
            bileşeni eklendiğinde bu alanda doğrudan render edilecek.
          </p>
        </div>
      </div>
    </section>
  );
}