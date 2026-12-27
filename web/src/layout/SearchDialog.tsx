// Conversation search (Ctrl+K): lists /v1/chat/sessions (a project's own in its chat); picking one opens it in the
// chat page. The results are a plain list of buttons (Tab / arrow keys), not an ARIA listbox. The list comes a page
// (50) at a time; "Xem thêm" loads the next, and typing loads them all. Each row can be deleted after askConfirm (layout/popup.ts).
// Above the conversations, the commands that match (layout/commands.tsx, 2026-12-18): with an empty box the first few,
// with ">" first only commands. Enter runs the first row; arrow keys move through commands and conversations alike.
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { DELETE_CHAT, deleteQuestion, deleteSession, listSessionPage, mergeSessions, type Session } from "../api/chat";
import { fold, matchCommand, type Command } from "./commands";
import { Icons } from "./icons";
import { Skeleton } from "./EmptyState";
import { askConfirm } from "./popup";
import { busyClass } from "./shimmer";

const LOADING = "Đang tải…";
const FIRST_COMMANDS = 4;  // shown with an empty box
const MAX_COMMANDS = 8;

export function SearchDialog({ open, projectId = null, onClose, onOpen, onDeleted, commands = [] }: {
  open: boolean; projectId?: string | null; onClose: () => void; onOpen: (id: string) => void;
  /** App actions listed above the conversations (layout/commands.tsx); running one closes the dialog. */
  commands?: Command[];
  /** A conversation was deleted here (the chat page refreshes its list and leaves it if it was open). */
  onDeleted?: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const results = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLDivElement>(null);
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

  const onlyCommands = query.trimStart().startsWith(">");
  const commandQuery = onlyCommands ? query.trimStart().slice(1) : query;
  const shownCommands = useMemo(() => {
    const matching = commands.filter(command => matchCommand(command, commandQuery));
    return matching.slice(0, commandQuery.trim() || onlyCommands ? MAX_COMMANDS : FIRST_COMMANDS);
  }, [commands, commandQuery, onlyCommands]);
  const runCommand = (command: Command) => { onClose(); command.run(); };

  const found = useMemo(() => {
    if (onlyCommands) return [];
    const words = fold(query.trim()).split(/\s+/);  // without accents, as the commands: "dieu kien" finds «Điều kiện…»
    return (sessions ?? []).filter(item => { const title = fold(item.title); return words.every(word => title.includes(word)); });
  }, [query, sessions, onlyCommands]);

  // The search covers every conversation, not only the pages loaded so far: while something is typed, the older pages come
  // in one after the other (a page that fails stops it, and «Xem thêm…» tries again).
  const searching = open && !onlyCommands && query.trim() !== "" && nextOffset !== null && !error;
  useEffect(() => { if (searching && !loadingMore) loadMore(); }, [searching, loadingMore, nextOffset]);  // loadMore reads this render's offset

  // Arrow keys move between the conversations themselves; the delete buttons are reached with Tab.
  const rows = () => [...(results.current?.querySelectorAll<HTMLButtonElement>("button.search-command, button.search-result-open") ?? [])];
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

  // One highlight that slides to the row under the mouse or with the focus (bk-extras.css .search-mark; hidden when
  // the motion is off, where each row's own :hover / :focus background shows instead). Plain DOM: no re-render per move.
  const ROW = ".search-command, .search-result-open, .search-more";
  const moveMark = (target: EventTarget | null) => {
    const box = results.current, highlight = mark.current;
    const row = target instanceof Element ? target.closest<HTMLElement>(ROW) : null;
    if (!box || !highlight) return;
    if (!row || !box.contains(row)) { highlight.classList.remove("is-shown"); return; }
    const outer = box.getBoundingClientRect(), inner = row.getBoundingClientRect();
    const first = !highlight.classList.contains("is-shown");  // appears in place; slides only from row to row
    if (first) highlight.style.transition = "none";
    highlight.style.transform = `translate(${inner.left - outer.left + box.scrollLeft}px, ${inner.top - outer.top + box.scrollTop}px)`;
    highlight.style.width = `${inner.width}px`;
    highlight.style.height = `${inner.height}px`;
    highlight.classList.add("is-shown");
    if (first) { void highlight.offsetWidth; highlight.style.transition = ""; }
  };
  useEffect(() => { mark.current?.classList.remove("is-shown"); }, [query, sessions, open]);  // rows moved

  // A failed load says so (with Thử lại) instead of "no conversations"; a list loaded earlier stays searchable.
  const status = onlyCommands ? (shownCommands.length ? null : "Không có lệnh phù hợp")
    : error && sessions === null ? null
    : sessions === null ? LOADING
    : found.length === 0 && !searching ? (sessions.length ? "Không có cuộc trò chuyện phù hợp" : "Chưa có cuộc trò chuyện nào") : null;

  return (
    <dialog ref={dialog} className="search-dialog" aria-label="Tìm cuộc trò chuyện" onClose={onClose}
            onClick={event => { if (event.target === dialog.current) onClose(); }}>
      <div className="search-field">
        {Icons.search}
        <input ref={field} type="search"
               placeholder={projectId ? "Tìm cuộc trò chuyện trong dự án, hoặc gõ > để chạy lệnh…" : "Tìm cuộc trò chuyện, hoặc gõ > để chạy lệnh…"}
               aria-label="Tìm cuộc trò chuyện" autoComplete="off" value={query}
               onChange={event => setQuery(event.target.value)} onKeyDown={onFieldKey} />
      </div>
      <div ref={results} className="search-results" onKeyDown={onResultsKey}
           onFocus={event => moveMark(event.target)} onMouseOver={event => moveMark(event.target)}
           onMouseLeave={() => moveMark(results.current?.contains(document.activeElement) ? document.activeElement : null)}>
        <div ref={mark} className="search-mark" aria-hidden="true" />
        {shownCommands.length > 0 && (
          <div role="group" aria-label="Lệnh" className="search-commands">
            <p className="search-section">Lệnh</p>
            {shownCommands.map(command => (
              <button key={command.id} type="button" className="search-command" onClick={() => runCommand(command)}>
                {command.icon}<span>{command.label}</span><small>{command.group}</small>
              </button>
            ))}
          </div>
        )}
        {!onlyCommands && shownCommands.length > 0 && <p className="search-section">Cuộc trò chuyện</p>}
        {error && !onlyCommands && (
          <p className="search-empty" role="alert">
            {error} {sessions === null && <button type="button" className="search-retry" onClick={load}>Thử lại</button>}
          </p>
        )}
        {status === LOADING ? <Skeleton text={LOADING} rows={5} kind="line" />
          : status && <p className={busyClass("search-empty", status)}>{status}</p>}
        {found.length > 0 && (
          <ul className="search-result-list" aria-label="Kết quả tìm kiếm">
            {found.map(item => (
              <li key={item.id} className="search-result-row">
                <button type="button" className="search-result-open" onClick={() => onOpen(item.id)}>{item.pinned ? Icons.pin : Icons.chat}<span>{item.title}</span></button>
                <button type="button" className="search-result-delete" aria-label={`Xóa cuộc trò chuyện ${item.title}`}
                        title="Xóa cuộc trò chuyện" onClick={() => { void remove(item); }}>{Icons.trash}</button>
              </li>
            ))}
          </ul>
        )}
        {!onlyCommands && sessions !== null && nextOffset !== null && (
          <button type="button" className="search-more" disabled={loadingMore} onClick={loadMore}>
             {searching ? <span className="shimmer">Đang tìm trong các cuộc trò chuyện cũ hơn…</span>
               : loadingMore ? <span className="shimmer">Đang tải…</span> : "Xem thêm cuộc trò chuyện cũ hơn"}
          </button>
        )}
      </div>
    </dialog>
  );
}
