// An empty or failed state that says what to do next (2026-12-18): a sentence, then actions (a retry, a link to the
// page that fixes it) and, when the fix is a command to run, the command with a copy button. Used by «Hôm nay»
// (chat/TodayCard.tsx), the MCP page's server panel and the lists that can fail to load.
import { useState, type ReactNode } from "react";
import { Icons } from "./icons";

export type EmptyAction = { label: string; onClick?: () => void; href?: string; primary?: boolean };

export function EmptyState({ tone = "empty", title, children, actions = [], command, className = "" }: {
  /** empty: nothing yet (muted); error: it failed (warning colours, role=alert). */
  tone?: "empty" | "error";
  title?: string;
  children?: ReactNode;
  actions?: EmptyAction[];
  /** A command that fixes it, e.g. how to start a server; shown in monospace with «Sao chép». */
  command?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState("");
  const copy = () => {
    if (!command) return;
    navigator.clipboard?.writeText(command).then(() => setCopied("Đã sao chép"), () => setCopied("Trình duyệt chặn sao chép"));
    window.setTimeout(() => setCopied(""), 1600);
  };
  return (
    <div className={`empty-box ${tone} ${className}`.trim()} role={tone === "error" ? "alert" : undefined}>
      {title && <p className="empty-box-title">{title}</p>}
      {children && <div className="empty-box-text">{children}</div>}
      {command && (
        <div className="empty-box-command">
          <code>{command}</code>
          <button type="button" className="empty-box-copy" onClick={copy}>{copied || "Sao chép"}</button>
        </div>
      )}
      {actions.length > 0 && (
        <div className="empty-box-actions">
          {actions.map(action => action.href
            ? <a key={action.label} className={`mbtn${action.primary ? " primary" : ""}`} href={action.href}>{action.label}</a>
            : <button key={action.label} type="button" className={`mbtn${action.primary ? " primary" : ""}`} onClick={action.onClick}>
                {action.label === "Thử lại" && Icons.refresh}{action.label}
              </button>)}
        </div>
      )}
    </div>
  );
}

/** A list still loading (2026-12-18): grey rows shaped like the ones to come, a light band sweeping across them.
 *  ``row``: an icon and two lines (Trình kết nối, Skills, MCP, Dự án); ``line``: one line (lists of titles, «Hôm nay»).
 *  The words stay for screen readers. The band moves whatever the motion switch says, like every «Đang …» line
 *  (owner, 2026-12-16: a running line always moves). */
export function Skeleton({ text, rows = 3, kind = "row" }: { text: string; rows?: number; kind?: "row" | "line" }) {
  return (
    <div className={`skeleton is-${kind}`} role="status">
      <span className="sr-only">{text}</span>
      {Array.from({ length: rows }, (_, index) => kind === "row"
        ? <div key={index} className="skeleton-row" aria-hidden="true">
            <span className="skeleton-icon" /><span className="skeleton-lines"><span /><span /></span>
          </div>
        : <span key={index} className="skeleton-line" aria-hidden="true" />)}
    </div>
  );
}

/** "Đang tải…" in the same frame: two grey lines (Skeleton), the words for screen readers. */
export function LoadingState({ text = "Đang tải…" }: { text?: string }) {
  return <Skeleton text={text} rows={2} kind="line" />;
}
