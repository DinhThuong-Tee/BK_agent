// A document of «Trong kho của tôi» read in the app: what the search holds of it (GET /v1/sources/document), in a popup.
// The text comes from the web and is not checked: it goes through visible(), and its links are not followed.
import { useEffect, useRef, useState } from "react";
import { sourceDocument, type SourceDocument } from "../api/sources";
import { visible } from "../cards/ChangedLines";
import { Markdown } from "../chat/Markdown";

export type Added = { id: string; title: string; url: string; unread: { name: string; url: string; why: string }[] };

/** What a passage's heading adds to the title: "Title — Điều 3" → "Điều 3"; "Title (phần 2)" → nothing. */
export function heading(section: string, title: string): string {
  const cut = section.indexOf(" — ");
  return cut >= 0 ? section.slice(cut + 3) : section.startsWith(title.slice(0, 150)) ? "" : section;
}

export function AddedReader({ added, onClose }: { added: Added; onClose: () => void }) {
  const [doc, setDoc] = useState<SourceDocument | null>(null);
  const [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal?.();
    return () => node?.close?.();
  }, []);
  useEffect(() => {
    let alive = true;
    sourceDocument(`kb_user__${added.id}_01.md`, "")
      .then(found => { if (alive) setDoc(found); })
      .catch((failure: Error) => { if (alive) setError(failure.message || "Không mở được văn bản."); });
    return () => { alive = false; };
  }, [added.id]);
  return (
    <dialog ref={dialog} className="bk-dialog school-reader" aria-labelledby="school-reader-title" onClose={onClose}
            onClick={event => { if (event.target === dialog.current) onClose(); }}>
      <div className="bk-dialog-head">
        <h2 id="school-reader-title">{visible(added.title)}</h2>
        <a className="mbtn" href={added.url} target="_blank" rel="noreferrer">Bản gốc ↗</a>
        <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={onClose}>×</button>
      </div>
      <div className="school-reader-body">
        {error && <p className="model-small model-error" role="alert">{error}</p>}
        {added.unread.length > 0 && (
          <section>
            <h3>Tệp đính kèm chưa đọc được</h3>
            <ul>{added.unread.map(file => (
              <li key={file.url}><a href={file.url} target="_blank" rel="noreferrer">{visible(file.name)}</a>: {visible(file.why)}</li>
            ))}</ul>
            <p className="model-small">Muốn thử lại: bấm «Xem» ở bài này trong «Trường mới đăng» (hoặc dán địa chỉ bài), rồi «Cập nhật trong kho».</p>
          </section>
        )}
        {!doc && !error && <p className="model-small shimmer">Đang mở văn bản…</p>}
        {doc?.passages.map(passage => (
          <section key={passage.id}>
            {heading(passage.section, added.title) && <h3>{visible(heading(passage.section, added.title))}</h3>}
            <Markdown text={visible(passage.text)} />
          </section>
        ))}
        {doc && doc.after > 0 && <p className="model-small">… còn {doc.after} đoạn, xem ở bản gốc.</p>}
      </div>
    </dialog>
  );
}
