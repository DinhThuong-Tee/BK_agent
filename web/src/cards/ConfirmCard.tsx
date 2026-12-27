// Cho phép một lần / Sửa… / Hủy bản nháp for a draft (calendar saves and deletes, class registration, profile writes),
// with the time left before it expires (bước 3). Cho phép sends control + draft_id + draft_hash, so exactly the draft
// shown is confirmed: a draft that changed since (another hash) is refused by the server. There is no "always allow"
// (decision Q3). Sửa… opens a box: the feedback is sent as a message about the open draft, so it is revised;
// Hủy bản nháp drops it at once. The first line says what is written and where (``effect``, from the server). Typing "chốt" or "hủy" still works. Only the conversation's current draft has buttons (W4).
// A calendar draft lists what it changes and shows the week it lands in (WeekPreview.tsx, 2026-12-18): display only.
// A closed draft keeps one line with what became of it (allowed at 22:58, cancelled, expired, replaced) and its changes
// folded, from the answer that closed it (ctx.closedDrafts): no buttons, no calls.
import { useEffect, useState } from "react";
import type { ClosedDraft, DraftChange } from "../api/chat";
import { COPY_ICONS } from "../chat/copy";
import { Icons } from "../layout/icons";
import type { CardProps } from "./types";
import { ChangeList, WeekPreview } from "./WeekPreview";

const clock = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit" });  // "01/12", as in the changes below it (vi-VN writes 01-12)
const LISTED = 20;  // app/agent/confirmations.MAX_CHANGES: a full list may leave some out, so it is not counted

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export function remaining(expiresAt: number, now: number): string {
  const seconds = Math.max(0, Math.round((expiresAt - now) / 1000));
  return seconds >= 60 ? `còn ${Math.ceil(seconds / 60)} phút` : `còn ${seconds} giây`;
}

/** "Cho phép một lần", or the draft's own verb ("Xác nhận xóa") with "(một lần)". */
export function allowLabel(confirmLabel: string): string {
  return confirmLabel === "Xác nhận" ? "Cho phép một lần" : `${confirmLabel} (một lần)`;
}

/** "22:58", with the day when it is not today. */
function closedAt(at: string): string {
  const time = Date.parse(at);
  if (!Number.isFinite(time)) return "";
  const date = day.format(time);
  return ` lúc ${clock.format(time)}${date === day.format(Date.now()) ? "" : ` ngày ${date}`}`;
}

/** What a closed draft's card says. Only a draft that was never allowed says nothing was written. */
export function closedLine(closed: ClosedDraft | undefined): string {
  switch (closed?.status) {
    case "done": return `Đã cho phép${closedAt(closed.at)}`;
    case "unfinished": return `Đã cho phép${closedAt(closed.at)}, chưa làm xong: xem câu trả lời bên dưới`;
    case "unknown": return `Đã cho phép${closedAt(closed.at)}, chưa rõ kết quả: hãy kiểm tra trước khi yêu cầu lại`;
    case "cancelled": return `Đã hủy${closedAt(closed.at)}`;
    case "expired": return "Đã hết hạn, chưa ghi gì";
    case "replaced": return "Đã thay bằng bản nháp khác, chưa ghi gì";
    default: return "Bản nháp này đã được xử lý, thay thế hoặc hết hạn";
  }
}

function ClosedDraftNote({ closed, changes }: { closed: ClosedDraft | undefined; changes: DraftChange[] }) {
  const tone = closed?.status === "done" ? " is-done" : closed?.status === "unfinished" || closed?.status === "unknown" ? " is-open" : "";
  const line = <>{closed?.status === "done" && COPY_ICONS.done}<span>{closedLine(closed)}</span></>;
  if (!changes.length) return <p className={`chat-confirm-note chat-confirm-closed${tone}`}>{line}</p>;
  return (
    <details className={`chat-confirm-note chat-confirm-closed${tone}`}>
      <summary>{line} <span className="chat-confirm-count">{changes.length < LISTED ? `${changes.length} thay đổi` : "Xem thay đổi"}{Icons.chevron}</span></summary>
      <ChangeList changes={changes} />
    </details>
  );
}

export function ConfirmCard({ action, ctx }: CardProps<"confirm_draft">) {
  const current = action.draft_id === ctx.liveDraftId;
  const expiresAt = Date.parse(action.expires_at);
  const now = useNow(current);
  const [revising, setRevising] = useState(false);
  const [feedback, setFeedback] = useState("");
  if (!current) return <ClosedDraftNote closed={ctx.closedDrafts?.[action.draft_id]} changes={action.changes ?? []} />;
  const expired = !Number.isFinite(expiresAt) || now >= expiresAt;
  // No "pressed once" lock: ctx.busy locks the buttons while the turn runs, and a turn that failed leaves the draft
  // current, so it can be pressed again (the same draft_hash; the server does not apply it twice).
  const allow = allowLabel(action.confirm_label);
  const locked = expired || ctx.busy;
  const sendFeedback = () => {
    const text = feedback.trim();
    if (!text) return;
    setFeedback("");
    setRevising(false);
    ctx.ask(text);
  };
  return (
    <section className={`chat-confirm${action.danger ? " danger" : ""}`} aria-label="Duyệt bản nháp">
      {action.effect && <p className="chat-confirm-effect"><strong>{action.effect}</strong>, chỉ lần này</p>}
      {action.changes?.length ? <>
        <ChangeList changes={action.changes} />
        <WeekPreview changes={action.changes} />
      </> : null}
      <p className="chat-confirm-time">
        {expired ? "Bản nháp đã hết hạn. Hãy yêu cầu lập lại."
          : `Hết hạn lúc ${clock.format(expiresAt)} (${remaining(expiresAt, now)}). Bạn cũng có thể gõ “chốt” hoặc “hủy”.`}
      </p>
      {action.draft_hash && (
        <p className="chat-confirm-hash" title={`Mã bản nháp ${action.draft_hash.slice(0, 12)}`}>Chỉ đúng nội dung ở trên được thực hiện, một lần.</p>
      )}
      <div className="chat-confirm-actions">
        <button type="button" className={`chat-action primary chat-confirm-yes${action.danger ? " danger" : ""}`}
                disabled={locked} onClick={() => ctx.control("confirm", action, allow)}>{allow}</button>
        <button type="button" className="chat-action" disabled={locked} aria-expanded={revising}
                onClick={() => setRevising(open => !open)}>Sửa…</button>
        <button type="button" className="chat-action" disabled={locked} onClick={() => ctx.control("cancel", action, "Hủy")}>Hủy bản nháp</button>
      </div>
      {revising && (
        <div className="chat-confirm-reject">
          <textarea aria-label="Góp ý cho bản nháp" rows={2} value={feedback} disabled={locked}
                    placeholder="Ví dụ: đổi sang 15h, bỏ buổi thứ Bảy…" onChange={event => setFeedback(event.target.value)}
                    onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendFeedback(); } }} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={locked || !feedback.trim()} onClick={sendFeedback}>Gửi góp ý</button>
          </div>
        </div>
      )}
    </section>
  );
}

export function PendingDraftNote({ action, ctx }: CardProps<"pending_draft">) {
  if (action.draft_id !== ctx.liveDraftId) return null;
  const expiresAt = action.expires_at ? Date.parse(action.expires_at) : NaN;
  return (
    <p className="chat-confirm-note">
      Bản nháp đang chờ bạn bổ sung{Number.isFinite(expiresAt) ? ` (giữ đến ${clock.format(expiresAt)})` : ""}.
    </p>
  );
}
