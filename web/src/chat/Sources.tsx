// Sources under an answer: one line per document with its readable title, the articles and sections used below it;
// collapsed by default so the answer stays in view. A title or a section opens the source panel (SourcePanel.tsx)
// at that passage, highlighted; the ↗ beside the title opens the original, scrolled to the passage when the server
// found it there (Citation.anchor_url). Port of the old chat.js sourceList. While the list is folded, the first articles
// used from the school's documents show under it (CITED), so what the answer rests on is seen without opening anything.
import { memo, useCallback, useMemo, useRef, useState } from "react";
import type { Citation } from "../api/chat";
import { safeUrl } from "./parse";
import { SourcePanel } from "./SourcePanel";
import "./sources.css";

export type SourceGroup = { item: Citation; sections: { label: string; item: Citation }[] };

export function shortSection(section: string | null | undefined): string {
  const text = String(section || "").trim();
  const article = text.match(/^(Điều\s+\d+\w*)\s+—\s+[^:]+:\s*(.+)$/);  // "Điều 6 — QĐ 5445/QĐ-ĐHBK: Hoãn thi…"
  if (article) return `${article[1]}: ${article[2]}`;
  return text.split(" — ")[0].replace(/\s*\(TT [^)]*\)\s*$/, "");
}

export function fallbackTitle(source: string | null | undefined): string {
  const match = String(source || "").match(/^kb_.+?__(.+?)_\d{2,}\.md$/);
  if (!match) return source || "Nguồn";
  return match[1] === "thamkhao" ? "Tài liệu tổng hợp tham khảo" : match[1];
}

/** Summary notes not checked against the school's original text. */
const unverified = (item: Citation) => item.verified === false || /__thamkhao_\d{2,}\.md$/.test(item.source || "");

export function groupSources(citations: Citation[]): SourceGroup[] {
  const groups = new Map<string, SourceGroup>();
  for (const item of citations) {
    const key = unverified(item) ? "archive" : item.source_id || item.title || fallbackTitle(item.source);  // all notes: one line
    if (!groups.has(key)) groups.set(key, { item, sections: [] });
    const label = shortSection(item.section);
    const group = groups.get(key)!;
    if (label && !group.sections.some(section => section.label === label)) group.sections.push({ label, item });
  }
  return [...groups.values()].sort((a, b) => Number(unverified(a.item)) - Number(unverified(b.item)));  // official first
}

/** What the folded line says: the school's own documents, and apart from them the ones nobody checked against an original. */
export function sourcesLine(groups: SourceGroup[]): { checked: string; unchecked: string } {
  const notes = groups.filter(group => unverified(group.item)).length;
  const official = groups.filter(group => group.item.verified && !unverified(group.item)).length;
  const others = groups.length - notes - official;  // a project's own files: neither
  return { checked: [official && `${official} văn bản của Trường`, others && `${others} tài liệu`].filter(Boolean).join(" · "),
           unchecked: notes ? `${notes} tài liệu chưa đối chiếu` : "" };
}

const CITED = 4;

// Memoised (web goal 10): re-renders only when its props change.
export const Sources = memo(function Sources({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState<Citation | null>(null);
  const close = useCallback(() => setOpen(null), []);
  const groups = useMemo(() => groupSources(citations), [citations]);
  const list = useRef<HTMLDetailsElement>(null);
  const [listed, setListed] = useState(false);
  if (!groups.length) return null;
  const cited = groups.filter(group => !unverified(group.item))
    .flatMap(({ item, sections }) => sections.map(section => ({ ...section, title: item.title || fallbackTitle(item.source) })));
  const onToggle = () => {
    const node = list.current;
    if (!node) return;
    setListed(node.open);
    if (node.open) node.scrollIntoView?.({ block: "nearest" });  // at the end of the chat it unfolds under the message box
  };
  const { checked, unchecked } = sourcesLine(groups);
  return (
    <>
      <details className="sources" ref={list} onToggle={onToggle}>
        <summary><span>Nguồn{checked && ` · ${checked}`}{unchecked && <> · <span className="sources-unchecked">{unchecked}</span></>}</span></summary>
        <ol>
          {groups.map(({ item, sections }, index) => {
            const url = safeUrl(item.url);
            const original = safeUrl(item.anchor_url) ?? url;
            const title = item.title || fallbackTitle(item.source);
            const meta = unverified(item) ? "chưa đối chiếu với văn bản gốc của Trường" : url ? url.hostname.replace(/^www\./, "") : "";
            return (
              <li key={index}>
                <button type="button" className="source-title source-open" title="Xem đoạn được dẫn" onClick={() => setOpen(item)}>{title}</button>
                {original && (
                  <a className="source-original" href={original.href} target="_blank" rel="noopener noreferrer"
                     title={item.anchor_url ? "Mở bản gốc tại đoạn này" : "Mở văn bản gốc"} aria-label={`Mở bản gốc: ${title}`}>↗</a>
                )}
                {meta && <span className="source-meta">{meta}</span>}
                {sections.length > 0 && (
                  <div className="source-sections">
                    {sections.map((section, at) => (
                      <button type="button" key={at} className="source-section" title="Xem đoạn này trong văn bản"
                              onClick={() => setOpen(section.item)}>{section.label}</button>
                    ))}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      </details>
      {!listed && cited.length > 0 && (
        <div className="sources sources-cited" role="group" aria-label="Điều khoản được dẫn">
          {cited.slice(0, CITED).map((section, at) => (
            <button type="button" key={at} className="source-section" title={`${section.label} · ${section.title}`}
                    onClick={() => setOpen(section.item)}>{section.label}</button>
          ))}
          {cited.length > CITED && (
            <button type="button" className="source-section source-more" onClick={() => { if (list.current) list.current.open = true; }}>
              Thêm {cited.length - CITED} điều khoản</button>
          )}
        </div>
      )}
      {open && <SourcePanel citation={open} onClose={close} />}
    </>
  );
});
