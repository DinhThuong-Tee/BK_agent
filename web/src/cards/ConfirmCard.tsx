// Cho phép một lần / Từ chối và góp ý for a draft (calendar saves and deletes, class registration, profile writes),
// with the time left before it expires (bước 3). Cho phép sends control + draft_id + draft_hash, so exactly the draft
// shown is confirmed: a draft that changed since (another hash) is refused by the server. There is no "always allow"
// (decision Q3). Từ chối opens a box: the feedback is sent as a message about the open draft, so it is revised;
// "Chỉ hủy" drops it. Typing "chốt" or "hủy" still works. Only the conversation's current draft has buttons (W4).
// A calendar draft lists what it changes and shows the week it lands in (WeekPreview.tsx, 2026-12-18): display only.
import { useEffect, useState } from "react";
import type { CardProps } from "./types";
import { ChangeList, WeekPreview } from "./WeekPreview";

const clock = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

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

export function ConfirmCard({ action, ctx }: CardProps<"confirm_draft">) {
  const current = action.draft_id === ctx.liveDraftId;
  const expiresAt = Date.parse(action.expires_at);
  const now = useNow(current);
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  if (!current) return <p className="chat-confirm-note">Bản nháp này đã được xử lý, thay thế hoặc hết hạn.</p>;
  const expired = !Number.isFinite(expiresAt) || now >= expiresAt;
  // No "pressed once" lock: ctx.busy locks the buttons while the turn runs, and a turn that failed leaves the draft
  // current, so it can be pressed again (the same draft_hash; the server does not apply it twice).
  const allow = allowLabel(action.confirm_label);
  const locked = expired || ctx.busy;
  const sendFeedback = () => {
    const text = feedback.trim();
    if (!text) return;
    setFeedback("");
    setRejecting(false);
    ctx.ask(text);
  };
  return (
    <section className={`chat-confirm${action.danger ? " danger" : ""}`} aria-label="Duyệt bản nháp">
      {action.changes?.length ? <>
        <ChangeList changes={action.changes} />
        <WeekPreview changes={action.changes} />
      </> : null}
      <p className="chat-confirm-time">
        {expired ? "Bản nháp đã hết hạn. Hãy yêu cầu lập lại."
          : `Hết hạn lúc ${clock.format(expiresAt)} (${remaining(expiresAt, now)}). Bạn cũng có thể gõ “chốt” hoặc “hủy”.`}
      </p>
      {action.draft_hash && (
        <p className="chat-confirm-hash" title={action.draft_hash}>
          Mã bản nháp <code>{action.draft_hash.slice(0, 12)}</code>: chỉ đúng nội dung ở trên được thực hiện, một lần.
        </p>
      )}
      <div className="chat-confirm-actions">
        <button type="button" className={`chat-action chat-confirm-yes${action.danger ? " danger" : ""}`}
                disabled={locked} onClick={() => ctx.control("confirm", action, allow)}>{allow}</button>
        <button type="button" className="chat-action" disabled={locked} aria-expanded={rejecting}
                onClick={() => setRejecting(open => !open)}>Từ chối và góp ý</button>
      </div>
      {rejecting && (
        <div className="chat-confirm-reject">
          <textarea aria-label="Góp ý cho bản nháp" rows={2} value={feedback} disabled={locked}
                    placeholder="Ví dụ: đổi sang 15h, bỏ buổi thứ Bảy…" onChange={event => setFeedback(event.target.value)}
                    onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendFeedback(); } }} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={locked || !feedback.trim()} onClick={sendFeedback}>Gửi góp ý</button>
            <button type="button" className="chat-action" disabled={locked}
                    onClick={() => { setRejecting(false); ctx.control("cancel", action, "Hủy"); }}>Chỉ hủy bản nháp</button>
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
