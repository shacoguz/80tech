import React, { useEffect, useRef, useState } from "react";
import { Loader2, MapPin, Search, X } from "lucide-react";
import { createLatestRequest, parseCoordinateQuery, searchPlaces, userFacingError } from "../services/citycoApi";

// Konum arama: şehir, ilçe, mahalle, adres veya "enlem, boylam". Arama YALNIZCA kullanıcı gönderdiğinde yapılır
// (Nominatim kullanım politikası yazarken otomatik tamamlamayı yasaklar). Koordinat girişi ağ isteği gerektirmez.

const AREA_TYPES = new Set(["country", "state", "province", "region", "city", "town", "county", "municipality", "district"]);
const resultCache = new Map(); // normalize edilmiş sorgu -> sonuçlar (oturum içi)

function resultTitle(r) {
  return r.name || r.display_name?.split(",")[0] || `${r.latitude.toFixed(4)}, ${r.longitude.toFixed(4)}`;
}

function resultSubtitle(r) {
  const a = r.address || {};
  const parts = [a.neighbourhood, a.district, a.province, a.country].filter(Boolean);
  const unique = parts.filter((p, i) => parts.indexOf(p) === i && p !== r.name);
  return unique.join(", ") || r.display_name || "";
}

export default function LocationSearch({ onSelect }) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState({ status: "idle", results: [], error: null, query: "" });
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const latest = useRef(createLatestRequest());
  const boxRef = useRef(null);

  useEffect(() => {
    const onDown = (e) => {
      if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, []);

  const choose = (r) => {
    setOpen(false);
    setActive(-1);
    setQuery(resultTitle(r));
    onSelect({
      latitude: r.latitude,
      longitude: r.longitude,
      label: [resultTitle(r), r.address?.province !== r.name ? r.address?.province : null].filter(Boolean).join(", "),
      isArea: AREA_TYPES.has(r.addresstype) || r.category === "boundary"
    });
  };

  const submit = (e) => {
    e?.preventDefault();
    const text = query.trim();
    if (text.length < 2) return;
    const coord = parseCoordinateQuery(text);
    if (coord) {
      setOpen(false);
      onSelect({ ...coord, label: null, isArea: false });
      return;
    }
    const norm = text.toLocaleLowerCase("tr-TR").replace(/\s+/g, " ");
    setOpen(true);
    setActive(-1);
    if (resultCache.has(norm)) {
      setState({ status: "ready", results: resultCache.get(norm), error: null, query: text });
      return;
    }
    setState({ status: "loading", results: [], error: null, query: text });
    latest.current((signal) => searchPlaces(text, { signal }))
      .then(({ stale, value }) => {
        if (stale) return;
        const results = value?.results || [];
        resultCache.set(norm, results);
        setState({ status: "ready", results, error: null, query: text });
      })
      .catch((err) => setState({ status: "error", results: [], error: userFacingError(err), query: text }));
  };

  const onKeyDown = (e) => {
    if (!open || state.status !== "ready" || !state.results.length) {
      if (e.key === "Escape") setOpen(false);
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % state.results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i <= 0 ? state.results.length - 1 : i - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      choose(state.results[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div ref={boxRef} className="relative w-full min-w-0 sm:w-[24rem]">
      <form onSubmit={submit} role="search" className="flex items-center gap-1.5 rounded-xl border border-blue-200 bg-white px-2.5 py-1.5 shadow-2xs focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-500/20">
        <Search className="h-4 w-4 shrink-0 text-blue-600" aria-hidden="true" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => state.status !== "idle" && setOpen(true)}
          maxLength={200}
          aria-label="Konum ara"
          aria-expanded={open}
          aria-controls="cityco-search-results"
          placeholder="Şehir, ilçe, mahalle veya enlem, boylam"
          className="min-w-0 flex-1 bg-transparent py-1 text-sm text-slate-800 placeholder-slate-400 outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button type="button" onClick={() => { setQuery(""); setOpen(false); }} aria-label="Aramayı temizle"
            className="cursor-pointer rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <X className="h-3.5 w-3.5" />
          </button>
        )}
        <button type="submit" disabled={query.trim().length < 2 || state.status === "loading"}
          className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">
          {state.status === "loading" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Ara"}
        </button>
      </form>

      {open && state.status !== "idle" && (
        <div id="cityco-search-results" role="listbox" aria-label="Arama sonuçları"
          className="absolute left-0 right-0 top-full z-40 mt-1.5 max-h-72 overflow-y-auto rounded-xl border border-blue-100 bg-white p-1 shadow-xl">
          {state.status === "loading" && (
            <p className="flex items-center gap-2 px-3 py-2.5 text-xs text-slate-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> “{state.query}” aranıyor…
            </p>
          )}
          {state.status === "error" && (
            <p className="px-3 py-2.5 text-xs text-red-600">Arama yapılamadı: {state.error}</p>
          )}
          {state.status === "ready" && !state.results.length && (
            <p className="px-3 py-2.5 text-xs text-slate-500">“{state.query}” için sonuç bulunamadı. Daha genel bir ad veya koordinat deneyin.</p>
          )}
          {state.status === "ready" && state.results.map((r, i) => (
            <button key={`${r.latitude},${r.longitude},${i}`} type="button" role="option" aria-selected={i === active}
              onClick={() => choose(r)} onMouseEnter={() => setActive(i)}
              className={`flex w-full cursor-pointer items-start gap-2 rounded-lg px-2.5 py-2 text-left transition ${i === active ? "bg-blue-50" : "hover:bg-slate-50"}`}>
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold text-slate-800">{resultTitle(r)}</span>
                <span className="block truncate text-[11px] text-slate-500">{resultSubtitle(r)}</span>
              </span>
            </button>
          ))}
          {state.status === "ready" && state.results.length > 0 && (
            <p className="px-2.5 pb-1 pt-1.5 text-[10px] text-slate-400">© OpenStreetMap katkıcıları · Nominatim</p>
          )}
        </div>
      )}
    </div>
  );
}
