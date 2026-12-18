// Conversation search (Ctrl+K): lists /v1/chat/sessions (a project's own in its chat); picking one opens it in the
// chat page. The results are a plain list of buttons (Tab / arrow keys), not an ARIA listbox. The list comes a page
// (50) at a time; "Xem thêm" loads the next. Each row can be deleted after askConfirm (layout/popup.ts).
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { DELETE_CHAT, deleteQuestion, deleteSession, listSessionPage, mergeSessions, type Session } from "../api/chat";
import { Icons } from "./icons";
import { askConfirm } from "./popup";
import { busyClass } from "./shimmer";

export function SearchDialog({ open, projectId = null, onClose, onOpen, onDeleted }: {
  open: boolean; projectId?: string | null; onClose: () => void; onOpen: (id: string) => void;
  /** A conversation was deleted here (the chat page refreshes its list and leaves it if it was open). */
  onDeleted?: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const results = useRef<HTMLUListElement>(null);
  const [query, setQuery] = useState("");
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    listSessionPage(projectId)
      .then(page => { setSessions(page.sessions); setNextOffset(page.nextOffset); })
      .catch(cause => setError((cause as Error).message));
  }, [projectId]);

  const loadMore = () => {
    if (nextOffset === null || loadingMore) return;
    setLoadingMore(true);
    setError("");
    listSessionPage(projectId, nextOffset)
      .then(page => { setSessions(current => mergeSessions(current ?? [], page.sessions)); setNextOffset(page.nextOffset); })
      .catch(cause => setError((cause as Error).message))
      .finally(() => setLoadingMore(false));
  };

  const remove = async (item: Session) => {
    if (!await askConfirm(deleteQuestion(item.title, projectId), DELETE_CHAT)) return;
    try {
      await deleteSession(item.id, projectId);
    } catch (cause) {
      setError(`Chưa xóa được cuộc trò chuyện: ${(cause as Error).message}`);
      return;
    }
    setSessions(current => current?.filter(session => session.id !== item.id) ?? current);
    onDeleted?.(item.id);
    field.current?.focus();
  };

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) {
      setQuery("");
      node.showModal?.();
      field.current?.focus();
      load();
    } else if (!open && node.open) {
      node.close?.();
    }
  }, [open, load]);

  const found = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("vi");
    // Only the pages loaded so far are searched; "Xem thêm" brings older ones in.
    return (sessions ?? []).filter(item => item.title.toLocaleLowerCase("vi").includes(needle));
  }, [query, sessions]);

  // Arrow keys move between the conversations themselves; the delete buttons are reached with Tab.
  const rows = () => [...(results.current?.querySelectorAll<HTMLButtonElement>("button.search-result-open") ?? [])];
  const onFieldKey = (event: KeyboardEvent) => {
    if (event.key === "Enter") { event.preventDefault(); rows()[0]?.click(); }
    if (event.key === "ArrowDown") { event.preventDefault(); rows()[0]?.focus(); }
  };
  const onResultsKey = (event: KeyboardEvent) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const list = rows();
    const next = list.indexOf(document.activeElement as HTMLButtonElement) + (event.key === "ArrowDown" ? 1 : -1);
    (next < 0 ? field.current : list[Math.min(next, list.length - 1)])?.focus();
  };

  // A failed load says so (with Thử lại) instead of "no conversations"; a list loaded earlier stays searchable.
  const status = error && sessions === null ? null
    : sessions === null ? "Đang tải…"
    : found.length === 0 ? (sessions.length ? "Không có cuộc trò chuyện phù hợp" : "Chưa có cuộc trò chuyện nào") : null;

  return (
    <dialog ref={dialog} className="search-dialog" aria-label="Tìm cuộc trò chuyện" onClose={onClose}
            onClick={event => { if (event.target === dialog.current) onClose(); }}>
      <div className="search-field">
        {Icons.search}
        <input ref={field} type="search" placeholder={projectId ? "Tìm cuộc trò chuyện trong dự án…" : "Tìm cuộc trò chuyện…"}
               aria-label="Tìm cuộc trò chuyện" autoComplete="off" value={query}
               onChange={event => setQuery(event.target.value)} onKeyDown={onFieldKey} />
      </div>
      <div className="search-results">
        {error && (
          <p className="search-empty" role="alert">
            {error} {sessions === null && <button type="button" className="search-retry" onClick={load}>Thử lại</button>}
          </p>
        )}
        {status && <p className={busyClass("search-empty", status)}>{status}</p>}
        {found.length > 0 && (
          <ul ref={results} className="search-result-list" aria-label="Kết quả tìm kiếm" onKeyDown={onResultsKey}>
            {found.map(item => (
              <li key={item.id} className="search-result-row">
                <button type="button" className="search-result-open" onClick={() => onOpen(item.id)}>{Icons.chat}<span>{item.title}</span></button>
                <button type="button" className="search-result-delete" aria-label={`Xóa cuộc trò chuyện ${item.title}`}
                        title="Xóa cuộc trò chuyện" onClick={() => { void remove(item); }}>{Icons.trash}</button>
              </li>
            ))}
          </ul>
        )}
        {sessions !== null && nextOffset !== null && (
          <button type="button" className="search-more" disabled={loadingMore} onClick={loadMore}>
             {loadingMore ? <span className="shimmer">Đang tải…</span> : "Xem thêm cuộc trò chuyện cũ hơn"}
          </button>
        )}
      </div>
    </dialog>
  );
}
