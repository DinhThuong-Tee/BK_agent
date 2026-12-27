// The source panel: the whole cited document from the corpus (copied word for word from the school's original),
// scrolled to the cited passage and highlighted, with a link to the original that lands on the same words when the
// server could find them there (Citation.anchor_url). Opened from the «Nguồn» list under an answer.
// Pinned (2026-12-18): the 📌 button docks it as a column on the right, so the student reads the regulation and chats
// at once; no scrim, the chat narrows to make room (body.source-docked, --source-w), and the left edge drags to resize
// (arrow keys on it too). Pinned or not and the width are kept per browser (storage.ts). Only one panel is open at a
// time: opening another source closes the one before (the event SOURCE_EVENT). A window too narrow to leave the chat
// CHAT_MIN beside the sidebar and the panel shows a pinned panel floating, as unpinned, until it is wide enough again.
import { useCallback, useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent } from "react";
import { createPortal } from "react-dom";
import type { Citation } from "../api/chat";
import { sourceDocument, type SourceDocument } from "../api/sources";
import { Icons } from "../layout/icons";
import { store } from "../layout/storage";
import { Markdown } from "./Markdown";
import { safeUrl } from "./parse";

export const PINNED_KEY = "bk-source-pinned";
export const WIDTH_KEY = "bk-source-width";
const SOURCE_EVENT = "bk-source-panel";
const MIN_WIDTH = 320;
const DEFAULT_WIDTH = 480;
const CHAT_MIN = 420;
const SIDEBAR = 264;  // bk-ui.css .shell
const STEP = 32;

/** The text size zooms <body> (bk-extras.css --vz): a width set in CSS is that much smaller than on the screen. */
const zoom = () => Number(window.getComputedStyle(document.documentElement).getPropertyValue("--vz")) || 1;
const pageWidth = () => Math.round(window.innerWidth / zoom());

/** The widest docked panel that leaves the chat CHAT_MIN beside the sidebar. */
const widest = (windowWidth: number) => Math.min(900, windowWidth - SIDEBAR - CHAT_MIN);
export const canDock = (windowWidth = pageWidth()) => widest(windowWidth) >= MIN_WIDTH;

/** The docked width, between MIN_WIDTH and the widest that leaves room for the chat. */
export function clampWidth(value: number, windowWidth = pageWidth()): number {
  const most = Math.max(MIN_WIDTH, widest(windowWidth));
  return Math.min(most, Math.max(MIN_WIDTH, Math.round(value) || DEFAULT_WIDTH));
}

export function SourcePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const [doc, setDoc] = useState<SourceDocument | null>(null);
  const [error, setError] = useState("");
  const [pinned, setPinned] = useState(() => store.get(PINNED_KEY, "") === "1");
  const [chosenWidth, setWidth] = useState(() => Number(store.get(WIDTH_KEY, String(DEFAULT_WIDTH))));
  const [windowWidth, setWindowWidth] = useState(pageWidth);
  const fits = canDock(windowWidth);
  const docked = pinned && fits;
  const width = clampWidth(chosenWidth, windowWidth);
  const dockedNow = useRef(docked);
  dockedNow.current = docked;
  const closeRef = useRef<HTMLButtonElement>(null);
  const focusRef = useRef<HTMLElement>(null);
  const token = useRef(Symbol("source-panel"));

  useEffect(() => {
    let alive = true;
    setDoc(null);
    setError("");
    sourceDocument(citation.source, citation.id)
      .then(found => { if (alive) setDoc(found); })
      .catch((failure: Error) => { if (alive) setError(failure.message || "Không mở được văn bản nguồn."); });
    return () => { alive = false; };
  }, [citation.source, citation.id]);

  useEffect(() => {  // one panel at a time: a newer one (another answer's source) closes this one
    const mine = token.current;
    document.dispatchEvent(new CustomEvent(SOURCE_EVENT, { detail: mine }));
    const other = (event: Event) => { if ((event as CustomEvent).detail !== mine) onClose(); };
    document.addEventListener(SOURCE_EVENT, other);
    return () => document.removeEventListener(SOURCE_EVENT, other);
  }, [onClose]);

  useEffect(() => {
    const onResize = () => setWindowWidth(pageWidth());
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      // Docked, Esc in the chat's box stops a running turn there (ChatPage), so it closes the panel only from inside it.
      if (event.key !== "Escape") return;
      const inside = (event.target as Element | null)?.closest?.(".source-panel");
      if (!dockedNow.current || inside) { event.preventDefault(); onClose(); }  // not also a Dừng (ChatPage)
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); opener?.focus?.(); };
  }, [onClose]);

  useEffect(() => {
    focusRef.current?.scrollIntoView?.({ block: "center" });
  }, [doc]);

  useEffect(() => {  // docked: the page makes room for the column
    const body = document.body;
    if (!docked) return;
    body.classList.add("source-docked");
    body.style.setProperty("--source-w", `${width}px`);
    return () => { body.classList.remove("source-docked"); body.style.removeProperty("--source-w"); };
  }, [docked, width]);

  const togglePin = () => {
    const next = !pinned;
    store.set(PINNED_KEY, next ? "1" : "");
    setPinned(next);
  };
  const resizeTo = useCallback((value: number) => {
    const next = clampWidth(value);
    setWidth(next);
    store.set(WIDTH_KEY, String(next));
  }, []);
  const startDrag = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const handle = event.currentTarget;
    handle.setPointerCapture?.(event.pointerId);
    const move = (moved: globalThis.PointerEvent) => setWidth(clampWidth((window.innerWidth - moved.clientX) / zoom()));
    const end = (ended: globalThis.PointerEvent) => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", end);
      handle.removeEventListener("pointercancel", end);
      resizeTo((window.innerWidth - ended.clientX) / zoom());
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", end);
    handle.addEventListener("pointercancel", end);
  };
  const keyResize = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowLeft") { event.preventDefault(); resizeTo(width + STEP); }
    if (event.key === "ArrowRight") { event.preventDefault(); resizeTo(width - STEP); }
  };

  const original = safeUrl(doc?.anchor_url ?? citation.anchor_url ?? doc?.url ?? citation.url);
  const page = doc?.page ?? citation.page;
  const title = doc?.title || citation.title || "Văn bản nguồn";
  const panel = (
    <aside className={`source-panel${docked ? " docked" : ""}`} role="dialog" aria-modal={docked ? "false" : "true"}
           aria-label={`Nguồn: ${title}`} style={docked ? { width } : undefined}>
      {docked && (
        <div className="source-panel-resize" role="separator" aria-orientation="vertical" aria-label="Kéo để đổi độ rộng khung nguồn"
             aria-valuenow={width} aria-valuemin={MIN_WIDTH} tabIndex={0} onPointerDown={startDrag} onKeyDown={keyResize} />
      )}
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
        <button type="button" className="source-panel-pin" aria-pressed={docked} disabled={!fits} onClick={togglePin}
                title={!fits ? "Cửa sổ quá hẹp để ghim khung nguồn cạnh cuộc trò chuyện" : pinned ? "Bỏ ghim: khung nổi lên trên cuộc trò chuyện" : "Ghim thành cột bên phải, vừa đọc vừa chat"}
                aria-label={docked ? "Bỏ ghim khung nguồn" : "Ghim khung nguồn"}>{docked ? Icons.unpin : Icons.pin}</button>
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
  );
  // In <body>: a bubble or the chat's scroll box must not clip or offset a fixed panel. Docked, there is no scrim.
  return createPortal(
    docked ? panel : (
      <div className="source-panel-scrim" onClick={event => { if (event.target === event.currentTarget) onClose(); }}>{panel}</div>
    ),
    document.body,
  );
}
