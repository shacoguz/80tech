import React from "react";

// Asistan cevapları için küçük, güvenli Markdown görüntüleyici (HTML enjekte etmez):
// başlıklar, madde/numaralı listeler, paragraflar, **kalın**, *italik*, `kod`.
const SUB = { 0: "₀", 1: "₁", 2: "₂", 3: "₃", 4: "₄", 5: "₅", 6: "₆", 7: "₇", 8: "₈", 9: "₉" };
const SUP = { 2: "²", 3: "³" };
// LLM bazen "$CO_2$" gibi LaTeX yazar: düz metne çevir (CO₂, m²).
const plainMath = (s) =>
  String(s).replace(/\$([^$\n]{1,40})\$/g, (_, m) =>
    m.replace(/\\(text|mathrm)\{([^}]*)\}/g, "$2").replace(/_\{?(\d)\}?/g, (__, d) => SUB[d]).replace(/\^\{?([23])\}?/g, (__, d) => SUP[d]).replace(/[{}\\]/g, ""));

function inline(text, keyPrefix) {
  const parts = plainMath(text).split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g);
  return parts.map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={key} className="font-semibold text-slate-900">{part.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(part)) return <code key={key} className="rounded bg-slate-100 px-1 text-[0.85em]">{part.slice(1, -1)}</code>;
    if (/^\*[^*\s][^*]*\*$/.test(part)) return <em key={key}>{part.slice(1, -1)}</em>;
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

export default function ChatMarkdown({ text }) {
  const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let list = null;
  let para = [];

  const flushPara = () => {
    if (para.length) blocks.push({ type: "p", text: para.join(" ") });
    para = [];
  };
  const flushList = () => {
    if (list) blocks.push(list);
    list = null;
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const numbered = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    const heading = line.match(/^\s*#{1,6}\s+(.*)$/);
    if (!line.trim()) {
      flushPara();
      flushList();
    } else if (heading) {
      flushPara();
      flushList();
      blocks.push({ type: "h", text: heading[1] });
    } else if (bullet || numbered) {
      flushPara();
      const type = bullet ? "ul" : "ol";
      if (!list || list.type !== type) {
        flushList();
        list = { type, items: [], start: numbered ? Number(numbered[1]) : 1 };
      }
      list.items.push({ text: bullet ? bullet[1] : numbered[2], indent: /^\s{2,}/.test(line) });
    } else {
      flushList();
      para.push(line.trim());
    }
  }
  flushPara();
  flushList();

  return (
    <div className="space-y-2 text-sm leading-relaxed text-slate-700">
      {blocks.map((b, i) => {
        if (b.type === "h") return <p key={i} className="font-bold text-blue-950">{inline(b.text, i)}</p>;
        if (b.type === "p") return <p key={i}>{inline(b.text, i)}</p>;
        const Tag = b.type;
        return (
          <Tag key={i} start={b.type === "ol" ? b.start : undefined} className={`space-y-1 pl-5 ${b.type === "ul" ? "list-disc" : "list-decimal"}`}>
            {b.items.map((it, j) => (
              <li key={j} className={it.indent ? "ml-4" : ""}>{inline(it.text, `${i}-${j}`)}</li>
            ))}
          </Tag>
        );
      })}
    </div>
  );
}
