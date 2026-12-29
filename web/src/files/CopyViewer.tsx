// An edited copy looked at inside the app (docs/computer_files.md «Bản sửa»): its pages as pictures beside those of the file
// as it was, and every changed line. The text of a file is shown as text only. Nothing here writes to the computer except
// «Tải về», which asks where each time and is refused for the file the copy came from.
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { ChangedLines, visible } from "../cards/ChangedLines";
import { copyDetails, copyView, pagePicture, type CopyDetails, type CopyView, type Side } from "./computerFiles";
import { SaveCopy } from "./SaveCopy";

type Tab = Side | "lines";
const TAB_NAMES: Record<Tab, string> = { new: "Bản sửa", old: "Bản gốc", lines: "Chỗ đã đổi" };
const BY_OFFICE = new Set(["word", "slides", "sheets"]);

function SideView({ id, side, kind }: { id: string; side: Side; kind: string }) {
  const [view, setView] = useState<CopyView | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    copyView(id, side).then(found => { if (live) setView(found); }).catch(cause => { if (live) setError((cause as Error).message); });
    return () => { live = false; };
  }, [id, side]);
  if (error) return <p className="copy-viewer-note" role="alert">{error}</p>;
  if (!view) return <p className="copy-viewer-note shimmer" role="status">{BY_OFFICE.has(kind) ? "Đang dựng các trang bằng Microsoft Office trên máy, lần đầu mất vài giây…" : "Đang mở…"}</p>;
  if (view.pages) return <>
    {Array.from({ length: view.pages }, (_, page) => (
      <img key={page} src={pagePicture(id, side, page)} alt={`Trang ${page + 1}/${view.pages}`} loading="lazy" className="copy-viewer-page" />
    ))}
  </>;
  return <>
    {view.note && <p className="copy-viewer-note">{view.note}</p>}
    <pre className="copy-viewer-text">{visible(view.text.replace(/\r\n/g, "\n"))}</pre>
  </>;
}

export function CopyViewer({ id, onClose }: { id: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [details, setDetails] = useState<CopyDetails | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("new");
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal?.();
    return () => node?.close?.();
  }, []);
  useEffect(() => {
    let live = true;
    copyDetails(id).then(found => { if (live) setDetails(found); }).catch(cause => { if (live) setError((cause as Error).message); });
    return () => { live = false; };
  }, [id]);

  const tabs: Tab[] = details?.source ? ["new", "old", "lines"] : ["new"];
  const onTabKey = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = tabs[(tabs.indexOf(tab) + step + tabs.length) % tabs.length];
    setTab(next);
    document.getElementById(`copy-tab-${next}`)?.focus();
  };
  return createPortal(
    <dialog ref={dialog} className="bk-dialog copy-viewer" aria-labelledby="copy-viewer-title"
            onClose={onClose} onCancel={event => { event.preventDefault(); onClose(); }}>
      <div className="bk-dialog-head">
        <h2 id="copy-viewer-title">{details ? visible(details.name) : "Bản sửa"}</h2>
        <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={onClose}>×</button>
      </div>
      {error && <p className="copy-viewer-note" role="alert">{error}</p>}
      {details && <>
        {tabs.length > 1 && (
          <div className="copy-viewer-tabs" role="tablist" aria-label="Xem phần nào" onKeyDown={onTabKey}>
            {tabs.map(name => (
              <button key={name} id={`copy-tab-${name}`} type="button" role="tab" aria-selected={tab === name} aria-controls="copy-panel"
                      tabIndex={tab === name ? 0 : -1} onClick={() => setTab(name)}>{TAB_NAMES[name]}</button>
            ))}
          </div>
        )}
        <div id="copy-panel" className="copy-viewer-body" role={tabs.length > 1 ? "tabpanel" : "region"} tabIndex={0}
             aria-label={TAB_NAMES[tab]} key={tab}>
          {tab === "lines"
            ? details.lines.length
              ? <><ChangedLines lines={details.lines} />{details.cut && <p className="copy-viewer-note">Còn nhiều chỗ đổi nữa; xem đủ ở phần «Bản sửa».</p>}</>
              : <p className="copy-viewer-note">Không có dòng chữ nào đổi.</p>
            : <SideView id={id} side={tab} kind={details.kind} />}
        </div>
        <div className="copy-viewer-end">
          <p>{details.source ? <>Tệp gốc <span title={details.source}>«{visible(details.source)}»</span> giữ nguyên. </> : "Tệp mới, chưa lưu ở đâu ngoài app. "}
            Muốn sửa thêm thì đóng lại và nhắn trong chat.</p>
          <SaveCopy id={id} name={details.name} className="mbtn primary" />
        </div>
      </>}
    </dialog>, document.body);
}
