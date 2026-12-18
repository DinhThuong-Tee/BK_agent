// The source panel: the whole cited document from the corpus (copied word for word from the school's original),
// scrolled to the cited passage and highlighted, with a link to the original that lands on the same words when the
// server could find them there (Citation.anchor_url). Opened from the «Nguồn» list under an answer.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Citation } from "../api/chat";
import { sourceDocument, type SourceDocument } from "../api/sources";
import { Markdown } from "./Markdown";
import { safeUrl } from "./parse";

export function SourcePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const [doc, setDoc] = useState<SourceDocument | null>(null);
  const [error, setError] = useState("");
  const closeRef = useRef<HTMLButtonElement>(null);
  const focusRef = useRef<HTMLElement>(null);

  useEffect(() => {
    let alive = true;
    setDoc(null);
    setError("");
    sourceDocument(citation.source, citation.id)
      .then(found => { if (alive) setDoc(found); })
      .catch((failure: Error) => { if (alive) setError(failure.message || "Không mở được văn bản nguồn."); });
    return () => { alive = false; };
  }, [citation.source, citation.id]);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); opener?.focus?.(); };
  }, [onClose]);

  useEffect(() => {
    focusRef.current?.scrollIntoView?.({ block: "center" });
  }, [doc]);

  const original = safeUrl(doc?.anchor_url ?? citation.anchor_url ?? doc?.url ?? citation.url);
  const page = doc?.page ?? citation.page;
  const title = doc?.title || citation.title || "Văn bản nguồn";
  // In <body>: a bubble or the chat's scroll box must not clip or offset a fixed panel.
  return createPortal(
    <div className="source-panel-scrim" onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
      <aside className="source-panel" role="dialog" aria-modal="true" aria-label={`Nguồn: ${title}`}>
        <header className="source-panel-head">
          <div className="source-panel-title">
            <strong>{title}</strong>
            <span className="source-meta">
              {doc && !doc.verified ? "chưa đối chiếu với văn bản gốc của Trường"
                : [page ? `trang ${page} của bản PDF` : "", original ? original.hostname.replace(/^www\./, "") : ""].filter(Boolean).join(" · ")}
            </span>
          </div>
          {original && (
            <a className="source-panel-original" href={original.href} target="_blank" rel="noopener noreferrer"
               title={doc?.anchor_url ?? citation.anchor_url ? "Mở bản gốc tại đoạn này" : "Mở văn bản gốc"}>Mở bản gốc ↗</a>
          )}
          <button type="button" ref={closeRef} className="source-panel-close" aria-label="Đóng" onClick={onClose}>×</button>
        </header>
        <div className="source-panel-body">
          {error && <p className="source-panel-note" role="alert">{error}</p>}
          {!doc && !error && <p className="source-panel-note shimmer">Đang mở văn bản…</p>}
          {doc && !doc.focus && <p className="source-panel-note">Kho văn bản đã cập nhật nên không còn đoạn được dẫn; dưới đây là văn bản hiện tại.</p>}
          {doc && doc.before > 0 && <p className="source-panel-note">… {doc.before} đoạn phía trước không hiện ở đây.</p>}
          {doc?.passages.map(passage => {
            const focused = passage.id === doc.focus;
            return (
              <section key={passage.id} ref={focused ? focusRef : undefined}
                       className={focused ? "source-passage source-passage-focus" : "source-passage"}
                       aria-current={focused ? "true" : undefined}>
                <h4>{passage.section}</h4>
                {/* The corpus is the school's own text, checked before it was indexed: its links may be followed. */}
                <Markdown text={passage.text} links={null} />
              </section>
            );
          })}
          {doc && doc.after > 0 && <p className="source-panel-note">… {doc.after} đoạn phía sau không hiện ở đây.</p>}
        </div>
      </aside>
    </div>,
    document.body,
  );
}
