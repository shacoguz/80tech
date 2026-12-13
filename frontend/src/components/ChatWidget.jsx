import React, { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, Info, MapPin, MessageCircle, MessageSquarePlus, Minus, RotateCcw, Send, Sparkles, X } from "lucide-react";
import ChatMarkdown from "./ChatMarkdown";
import { AssistantMeta, NOT_COMPUTED, ScenarioResult } from "./ScenarioResult";
import { coordKey, coordLabel, postAssistantChat, userFacingError } from "../services/citycoApi";

// CityCo AI Asistanı: ekranın sağ altında sabit (position: fixed) sohbet balonu / penceresi.
// document.body'ye portal ile çizilir: dönüşüm (transform) uygulanan harita ve scroll kapsayıcılarına hapsolmaz.
// Bileşen her zaman bağlı kalır; kapatıp açınca sohbet geçmişi korunur. Açma/kapama hiçbir API isteği yapmaz.
// Konum değiştiğinde sohbete bir ayraç eklenir ve yalnızca ayraçtan SONRAKİ mesajlar backend'e geçmiş olarak
// gönderilir: önceki konumun konuşması yeni konuma uygulanmaz. Konum yoksa Gemini çağrılmaz.

export const CHAT_PANEL_WIDTH = 400; // px (geniş ekran); sağ bilgi paneli bu genişliğe göre kaydırılır
export const CHAT_EDGE_GAP = 20;

const STARTER_QUESTIONS = ["Burada ev almak mantıklı mı?", "Güneşlenme nasıl?", "Hava kalitesi nasıl?", "300 ağaç dikersek ne olur?"];
const NO_LOCATION_TEXT =
  "Merhaba! Ben **CityCo AI**. Hava kalitesi, güneş, gölge, yeşil alan ve hava durumu verilerine bakarak " +
  "sorularınızı yanıtlayabilirim.\n\nBaşlamak için analiz etmek istediğiniz konumu **haritadan seçin** veya " +
  "**arama kutusuyla arayın**.";
const welcomeText = (name) =>
  `Merhaba! Ben CityCo AI. ${name ? `**${name}** için` : "Seçtiğiniz konum için"} hava kalitesi, güneş, gölge, ` +
  "yeşil alan ve hava durumu verilerine bakarak sorularınızı yanıtlayabilirim. Ne öğrenmek istersiniz?";
const NEED_LOCATION_REPLY =
  "Bu soruyu gerçek verilerle yanıtlayabilmem için önce bir konum seçmeniz gerekiyor. Haritada bir noktaya " +
  "tıklayın veya üstteki arama kutusundan şehir, ilçe ya da mahalle arayın.";

// Senaryo yalnızca hesaplandığı konum hâlâ seçiliyse haritada gösterilebilir (eski konuşma yeni konuma uygulanmaz).
const sameSpot = (hints, loc) =>
  Boolean(hints && loc) &&
  Math.abs(Number(hints.latitude) - loc.latitude) < 1e-4 &&
  Math.abs(Number(hints.longitude) - loc.longitude) < 1e-4;

export default function ChatWidget({
  location,
  locationName,
  view,
  onViewChange,
  scenarioOverlayId = null,
  onToggleScenarioOverlay
}) {
  const locKey = location ? coordKey(location) : null;
  const idRef = useRef(0);
  const nextId = () => ++idRef.current;
  const makeWelcome = (key) => ({ id: nextId(), role: "assistant", welcome: true, locKey: key, content: "" });

  const [messages, setMessages] = useState(() => [makeWelcome(locKey)]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [suggestions, setSuggestions] = useState(() => (locKey ? STARTER_QUESTIONS : []));
  const [unread, setUnread] = useState(false);
  const abortRef = useRef(null);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);
  const prevKeyRef = useRef(locKey);
  const viewRef = useRef(view);
  viewRef.current = view;
  const isOpen = view === "open";

  // Konum değişti: bekleyen istek iptal; sohbet yoksa yeni karşılama, varsa konum ayracı.
  useEffect(() => {
    if (prevKeyRef.current === locKey) return;
    prevKeyRef.current = locKey;
    abortRef.current?.abort();
    abortRef.current = null;
    setIsLoading(false);
    setMessages((prev) => {
      if (!prev.some((m) => m.role === "user")) return [makeWelcome(locKey)];
      if (!locKey) return prev;
      return [...prev, { id: nextId(), role: "divider", locKey, label: coordLabel(location) }];
    });
    setSuggestions(locKey ? STARTER_QUESTIONS : []);
  }, [locKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    if (!isOpen) return;
    setUnread(false);
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
    inputRef.current?.focus({ preventScroll: true });
  }, [isOpen]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  const textOf = (m) => {
    if (!m.welcome) return m.content;
    if (!m.locKey) return NO_LOCATION_TEXT;
    return welcomeText(m.locKey === locKey ? locationName : null);
  };

  const send = useCallback(
    async (text, baseMessages) => {
      const withUser = [...baseMessages, { id: nextId(), role: "user", content: text, locKey }];
      if (!location) {
        // Konum yok: Gemini çağrılmaz, varsayılan/sahte konum kullanılmaz.
        setMessages([...withUser, { id: nextId(), role: "assistant", content: NEED_LOCATION_REPLY, local: true }]);
        return;
      }
      // Yalnızca son konum ayracından sonraki (bu konuma ait) mesajlar geçmiş olarak gönderilir.
      const lastDivider = baseMessages.map((m) => m.role).lastIndexOf("divider");
      const history = baseMessages
        .slice(lastDivider + 1)
        .filter((m) => !m.error && !m.local && (m.role === "user" || m.role === "assistant"))
        .map((m) => ({ role: m.role, content: textOf(m) }));
      setMessages(withUser);
      setIsLoading(true);
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const data = await postAssistantChat(
          { latitude: location.latitude, longitude: location.longitude, message: text, history },
          { signal: controller.signal }
        );
        if (controller.signal.aborted) return;
        setMessages([...withUser, { id: nextId(), role: "assistant", content: data.reply || "", data }]);
        if (viewRef.current !== "open") setUnread(true);
      } catch (err) {
        if (err?.name === "AbortError" || controller.signal.aborted) return;
        setMessages([...withUser, { id: nextId(), role: "assistant", content: userFacingError(err), error: true, retryText: text }]);
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
          setIsLoading(false);
        }
      }
    },
    [location?.latitude, location?.longitude, locKey, locationName] // eslint-disable-line react-hooks/exhaustive-deps
  );

  const handleSubmit = (e) => {
    e?.preventDefault();
    const text = input.trim();
    if (!text || isLoading) return;
    setInput("");
    setSuggestions([]);
    send(text, messages);
  };

  const handleRetry = (msg) => {
    const base = messages.filter((m) => m.id !== msg.id);
    const last = base[base.length - 1];
    const withoutUser = msg.retryText && last?.role === "user" && last.content === msg.retryText ? base.slice(0, -1) : base;
    send(msg.retryText || "", withoutUser);
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsLoading(false);
    setInput("");
    setMessages([makeWelcome(locKey)]);
    setSuggestions(locKey ? STARTER_QUESTIONS : []);
    inputRef.current?.focus();
  };

  const onKeyDown = (e) => {
    if (e.key === "Escape") onViewChange("closed");
  };

  if (view === "closed") {
    return createPortal(
      <button
        type="button"
        onClick={() => onViewChange("open")}
        aria-label="CityCo AI Asistanını aç"
        title="CityCo AI Asistanı"
        className="cityco-chat-bubble group fixed bottom-5 right-5 z-[60] flex h-14 w-14 cursor-pointer items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 text-white shadow-[0_10px_30px_rgba(13,71,161,0.35)] ring-4 ring-white/70 transition hover:scale-105 hover:shadow-[0_14px_36px_rgba(13,71,161,0.45)] focus-visible:outline-none focus-visible:ring-blue-300"
      >
        <MessageCircle className="h-6 w-6" />
        <Sparkles className="absolute right-3 top-3 h-3 w-3 text-emerald-100" />
        {unread && <span className="absolute right-0.5 top-0.5 h-3.5 w-3.5 rounded-full border-2 border-white bg-red-500" aria-label="Yeni yanıt" />}
      </button>,
      document.body
    );
  }

  const headerSub = location ? (locationName || coordLabel(location)) : "Konum seçilmedi";

  if (view === "minimized") {
    return createPortal(
      <div className="fixed bottom-5 right-5 z-[60] flex w-[min(18rem,calc(100vw-2.5rem))] items-center gap-2 rounded-2xl border border-blue-100 bg-white/95 py-2 pl-3 pr-2 shadow-xl backdrop-blur-sm">
        <button type="button" onClick={() => onViewChange("open")} className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 text-left" aria-label="Sohbet penceresini büyüt">
          <span className="rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 p-1.5 text-white"><Sparkles className="h-3.5 w-3.5" /></span>
          <span className="min-w-0">
            <span className="block text-xs font-bold text-blue-950">CityCo AI Asistanı</span>
            <span className="block truncate text-[11px] text-slate-500">{isLoading ? "Yanıt hazırlanıyor…" : unread ? "Yeni yanıt var" : headerSub}</span>
          </span>
        </button>
        {unread && <span className="h-2.5 w-2.5 rounded-full bg-red-500" />}
        <button type="button" onClick={() => onViewChange("closed")} aria-label="Sohbeti kapat" className="cursor-pointer rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
          <X className="h-4 w-4" />
        </button>
      </div>,
      document.body
    );
  }

  return createPortal(
    <section
      role="dialog"
      aria-label="CityCo AI Asistanı"
      onKeyDown={onKeyDown}
      className="cityco-chat-window fixed inset-x-2 bottom-2 z-[60] flex h-[min(82dvh,640px)] flex-col overflow-hidden rounded-2xl border border-blue-200 bg-white shadow-[0_24px_60px_rgba(15,23,42,0.28)] sm:inset-x-auto sm:bottom-5 sm:right-5 sm:h-[min(640px,calc(100dvh-2.5rem))] sm:w-[min(400px,calc(100vw-2.5rem))]"
    >
      <header className="flex items-center gap-2.5 bg-gradient-to-r from-emerald-600 to-blue-600 px-3.5 py-2.5 text-white">
        <span className="rounded-full bg-white/20 p-1.5"><Sparkles className="h-4 w-4" /></span>
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-bold leading-tight">CityCo AI Asistanı</h2>
          <p className="flex items-center gap-1 truncate text-[11px] text-emerald-50/90">
            <MapPin className="h-3 w-3 shrink-0" /> <span className="truncate">{headerSub}</span>
          </p>
        </div>
        <button type="button" onClick={handleNewChat} title="Yeni sohbet" aria-label="Yeni sohbet başlat"
          className="cursor-pointer rounded-lg p-1.5 text-white/90 transition hover:bg-white/15 hover:text-white">
          <MessageSquarePlus className="h-4 w-4" />
        </button>
        <button type="button" onClick={() => onViewChange("minimized")} title="Küçült" aria-label="Sohbeti küçült"
          className="cursor-pointer rounded-lg p-1.5 text-white/90 transition hover:bg-white/15 hover:text-white">
          <Minus className="h-4 w-4" />
        </button>
        <button type="button" onClick={() => onViewChange("closed")} title="Kapat" aria-label="Sohbeti kapat"
          className="cursor-pointer rounded-lg p-1.5 text-white/90 transition hover:bg-white/15 hover:text-white">
          <X className="h-4 w-4" />
        </button>
      </header>

      <div ref={scrollRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain bg-gradient-to-b from-slate-50/80 to-white px-3 py-3">
        {messages.map((m) => {
          if (m.role === "divider") {
            const label = m.locKey === locKey ? locationName || m.label : m.label;
            return (
              <div key={m.id} className="flex items-center gap-2 py-1 text-[11px] text-slate-500" role="separator">
                <span className="h-px flex-1 bg-blue-100" />
                <span className="inline-flex max-w-[80%] items-center gap-1 rounded-full border border-blue-100 bg-white px-2 py-0.5">
                  <MapPin className="h-3 w-3 shrink-0 text-emerald-600" />
                  <span className="truncate">Konum değişti: {label}. Yanıtlar artık bu konumun verilerine dayanır.</span>
                </span>
                <span className="h-px flex-1 bg-blue-100" />
              </div>
            );
          }
          if (m.role === "user") {
            return (
              <div key={m.id} className="flex justify-end">
                <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-gradient-to-r from-emerald-600 to-blue-600 px-3.5 py-2 text-sm text-white shadow-xs">
                  {m.content}
                </div>
              </div>
            );
          }
          return (
            <div key={m.id} className="flex min-w-0 flex-col items-start">
              <div className={`w-full min-w-0 max-w-full break-words rounded-2xl rounded-bl-md border px-3 py-2.5 shadow-2xs ${m.error ? "border-red-200 bg-red-50" : "border-blue-100 bg-white"}`}>
                {m.error ? (
                  <div className="flex items-start gap-2 text-sm text-red-700">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <div>
                      <p>{m.content}</p>
                      <button type="button" onClick={() => handleRetry(m)} disabled={isLoading}
                        className="mt-1.5 inline-flex cursor-pointer items-center gap-1 rounded-lg border border-red-200 bg-white px-2 py-1 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-60">
                        <RotateCcw className="h-3 w-3" /> Tekrar dene
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <ChatMarkdown text={textOf(m)} />
                    {m.data && (
                      <ScenarioResult
                        data={m.data}
                        mapLayerActive={scenarioOverlayId === m.id}
                        onShowOnMap={
                          onToggleScenarioOverlay && sameSpot(m.data.chart_payload?.twin_visual_hints, location)
                            ? (hints) => onToggleScenarioOverlay(m.id, hints)
                            : undefined
                        }
                      />
                    )}
                  </>
                )}
              </div>
              {m.data && <AssistantMeta data={m.data} />}
            </div>
          );
        })}

        {isLoading && (
          <div className="flex w-fit items-center gap-2 rounded-2xl rounded-bl-md border border-blue-100 bg-white px-3.5 py-2.5 text-xs text-slate-500 shadow-2xs">
            <span className="flex gap-1" aria-hidden="true">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.3s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.15s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-blue-500" />
            </span>
            <span>CityCo AI yanıt hazırlıyor…</span>
          </div>
        )}
      </div>

      <div className="border-t border-blue-100 bg-white px-3 pb-2.5 pt-2">
        {suggestions.length > 0 && !isLoading && (
          <div className="mb-2 flex gap-1.5 overflow-x-auto pb-0.5 [scrollbar-width:thin]">
            {suggestions.map((s) => (
              <button key={s} type="button" onClick={() => { setSuggestions([]); send(s, messages); }}
                className="shrink-0 cursor-pointer rounded-full border border-emerald-300 bg-white px-2.5 py-1 text-xs font-semibold text-emerald-900 transition hover:border-blue-500 hover:bg-blue-50 hover:text-blue-900">
                {s}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          <textarea
            ref={inputRef}
            id="cityco-chat-input"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) handleSubmit(e);
            }}
            maxLength={2000}
            aria-label="Mesajınız"
            placeholder={location ? "Sorunuzu yazın…" : "Önce haritadan bir konum seçin veya arayın…"}
            className="max-h-28 min-h-10 flex-1 resize-none rounded-xl border border-blue-200 bg-white px-3 py-2 text-sm text-slate-800 placeholder-slate-400 outline-none transition [field-sizing:content] focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
          />
          <button type="submit" disabled={isLoading || !input.trim()} aria-label="Gönder"
            className="inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-xl bg-gradient-to-r from-emerald-600 to-blue-600 text-white shadow-sm transition hover:from-emerald-700 hover:to-blue-700 disabled:cursor-not-allowed disabled:opacity-50">
            <Send className="h-4 w-4" />
          </button>
        </form>
        <p className="mt-1.5 flex items-start gap-1 text-[10px] leading-snug text-slate-400">
          <Info className="mt-px h-3 w-3 shrink-0" />
          Hava kalitesi CAMS modelidir; yeşil alan OSM kayıtlarına dayanır. Senaryolar gerçek verileri değiştirmez,
          hesaplanamayan etkiler “{NOT_COMPUTED}” olarak gösterilir.
        </p>
      </div>
    </section>,
    document.body
  );
}
