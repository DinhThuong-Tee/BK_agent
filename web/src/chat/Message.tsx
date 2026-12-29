// One turn of the conversation. Assistant answers render their markdown, sources, cards and the copy / read-aloud
// row; a failed turn stays on screen with "Thử lại" (plan items W3 and W6).
import { memo, useMemo, type ReactNode } from "react";
import type { Citation } from "../api/chat";
import type { ChatAnswer, ChatBody, TurnStep } from "../api/chat";
import { ActionCard } from "../cards/registry";
import type { CardContext } from "../cards/types";
import { Icons } from "../layout/icons";
import { typedText } from "./again";
import { COPY_ICONS, useCopy } from "./copy";
import { linkPolicy, Markdown, NO_LINKS } from "./Markdown";
import { Sources } from "./Sources";
import { SavedSteps, StepList } from "./Steps";

export type Turn =
  // fresh: sent in this visit, so it rises in (bk-extras.css); turns loaded from the history have no fresh and stay still.
  // pressed: the message of a card's button ("Cho phép một lần"), not typed.
  | { id: string; role: "user"; text: string; fresh?: boolean; pressed?: boolean }
  | { id: string; role: "assistant"; text: string; payload?: ChatAnswer; live: boolean }
  // stopped: the student's Dừng, not a failure. report: what «Sao chép chi tiết lỗi» copies (chat/failure.ts).
  | { id: string; role: "error"; text: string; retry?: ChatBody; stopped?: boolean; report?: string }
  | { id: string; role: "typing"; text: string; draft?: string; steps?: TurnStep[]; stopping?: boolean; fresh?: boolean };

export const STATUSES: Record<string, string> = {
  done: "Đã hoàn tất", partial: "Đã xử lý một phần", needs_information: "Chờ bạn bổ sung", authentication_required: "Chờ xác thực",
  setup_required: "Cần thiết lập kết nối", configuration_required: "Chưa cấu hình thao tác cổng trường",
  unavailable: "Chưa thực hiện được", interrupted: "Cần kiểm tra lại tiến trình", waiting: "Đang chờ",
  awaiting_confirmation: "Chờ bạn duyệt", stopped: "Đã dừng",
};

const ICONS = {
  ...COPY_ICONS,
  speak: <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3.5 8v4h3l4 3.5v-11l-4 3.5Z" /><path d="M13.5 7.5a3.5 3.5 0 0 1 0 5M15.5 5.5a6.3 6.3 0 0 1 0 9" /></svg>,
};

function MessageTools({ text, meta, done, onAgain }: { text: string; meta: string; done: boolean; onAgain?: () => void }) {
  const [copyLabel, copied, copy] = useCopy(text, "Sao chép");
  const speak = () => {
    if (speechSynthesis.speaking) { speechSynthesis.cancel(); return; }
    const utterance = new SpeechSynthesisUtterance(text.replace(/[*`#|]/g, ""));
    utterance.lang = "vi-VN";
    speechSynthesis.speak(utterance);
  };
  return (
    <div className="message-actions">
      <button type="button" className="message-tool" title={copyLabel} aria-label={copyLabel} onClick={copy}>
        {copied ? ICONS.done : ICONS.copy}
      </button>
      {"speechSynthesis" in window && (
        <button type="button" className="message-tool" data-tool="speak" title="Đọc to" aria-label="Đọc to" onClick={speak}>{ICONS.speak}</button>
      )}
      {onAgain && (
        <button type="button" className="message-tool" title="Trả lời lại (hỏi lại câu này)" aria-label="Trả lời lại" onClick={onAgain}>{Icons.refresh}</button>
      )}
      <span className="meta">{done && <span className="meta-check">{ICONS.done}</span>}{meta}</span>
    </div>
  );
}

function CopyReport({ report }: { report: string }) {
  const [label, , copy] = useCopy(report, "Sao chép chi tiết lỗi");
  return <button type="button" className="chat-action" onClick={copy}>{label}</button>;
}

function Frame({ role, className = "", beside, children }: {
  role: "user" | "assistant"; className?: string; children: ReactNode;
  /** Outside the bubble (it scrolls sideways, so it would cut a button placed past its edge). */
  beside?: ReactNode;
}) {
  return (
    <article className={`message ${role} ${className}`.trim()}>
      <div className="avatar">{role === "user" ? "Bạn" : "BK"}</div>
      {beside}
      <div className="bubble">{children}</div>
    </article>
  );
}

// Memoised: while an answer streams in, only the turn being written renders again, not the whole history.
export const Message = memo(function Message({ turn, ctx, last = true, onRetry, onEdit, onAgain }: {
  last?: boolean;  // the newest turn: only its file or MCP card still waits
  turn: Turn; ctx: Omit<CardContext, "live">; onRetry: (body: ChatBody, turnId: string) => void;
  /** Put this question back in the box, to change and send as a new message. */
  onEdit?: (text: string) => void;
  /** «Trả lời lại»: given to the newest answer only, when its question can be asked again (chat/again.ts). */
  onAgain?: () => void;
}) {
  switch (turn.role) {
    case "user":
      return (
        <Frame role="user" className={turn.fresh ? "is-fresh" : ""} beside={onEdit && !turn.pressed && (
          <button type="button" className="message-edit" title="Sửa và gửi thành tin nhắn mới" aria-label="Sửa câu hỏi"
                  onClick={() => onEdit(typedText(turn.text))}>{Icons.pencil}</button>
        )}>
          <div className="message-body"><p>{turn.text}</p></div>
        </Frame>
      );
    case "typing":
      return (
        <Frame role="assistant" className={turn.fresh ? "typing is-fresh" : "typing"}>
          {turn.steps?.length ? <StepList steps={turn.steps} /> : null}
          {turn.draft
            ? <><div className="message-body"><Markdown text={turn.draft} links={NO_LINKS} /></div><p className="meta chat-writing">Đang viết câu trả lời…</p></>
            : !turn.steps?.length && <div className="message-body"><p className="chat-thinking">{turn.text}</p></div>}
          {/* Dừng is the composer's send button while a turn runs (Composer onStop), and Esc. */}
          {turn.stopping && <p className="meta chat-stopping" role="status">Đang dừng ở bước kế tiếp… Việc đang ghi ra ngoài (nếu có) sẽ làm xong rồi mới dừng.</p>}
        </Frame>
      );
    case "error":
      return (
        <Frame role="assistant" className={turn.stopped ? "message-error message-stopped" : "message-error"}>
          <div className="message-body" role={turn.stopped ? "status" : "alert"}><p>{turn.text}</p></div>
          {(turn.retry || turn.report) && (
            <div className="message-error-actions">
              {turn.retry && <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => onRetry(turn.retry!, turn.id)}>Thử lại</button>}
              {turn.report && <CopyReport report={turn.report} />}
            </div>
          )}
        </Frame>
      );
    case "assistant":
      return <Answer turn={turn} ctx={ctx} last={last} onAgain={onAgain} />;
  }
});

const NO_CITATIONS: Citation[] = [];

/** An answer. Its link policy and card context are kept between renders, so a change of ctx.busy (each new turn)
 *  re-renders its cards but not its markdown or sources (both memoised). */
function Answer({ turn, ctx, last, onAgain }: {
  turn: Extract<Turn, { role: "assistant" }>; ctx: Omit<CardContext, "live">; last: boolean; onAgain?: () => void;
}) {
  const payload = turn.payload;
  const links = useMemo(() => linkPolicy(payload), [payload]);
  // An answer that asked for a decision says «Chờ bạn duyệt» only while its draft waits; the card then tells the result.
  const draft = payload?.actions?.find(action => action.type === "confirm_draft");
  const settled = payload?.task_status === "awaiting_confirmation"
    && (draft?.type === "confirm_draft" ? draft.draft_id !== ctx.liveDraftId : !(turn.live && last));  // a file or MCP card closes with the next message
  const cardCtx = useMemo(() => ({ ...ctx, live: turn.live }), [ctx, turn.live]);
  const modelFailed = payload?.generated_by === "model-error";
  // An answer written without something one of its steps could not read is not «Đã hoàn tất».
  const short = payload?.task_status === "done" && (payload.steps ?? []).some(step => step.kind === "tool_call" && step.state === "failed");
  const status = !payload?.task_status || settled ? "" : short ? "Đã trả lời, có bước không thành công"
    : STATUSES[payload.task_status] ?? "Đang xử lý tác vụ";
  // A failed model (model_router.ModelFailed) is told like the other errors, so it does not read as an answer.
  return (
    // is-live: an answer of this visit, so its cards and ✓ animate in; one opened from the history does not move.
    <Frame role="assistant" className={`${modelFailed ? "message-error" : ""}${turn.live ? " is-live" : ""}`}>
      {/* The steps stay where they ran, above the answer: they do not jump when it is done. */}
      {payload?.steps?.length ? <SavedSteps steps={payload.steps} traceUrl={payload.trace_url} live={turn.live} onAgain={modelFailed ? undefined : onAgain} /> : null}
      {/* A question card shows the questions itself: their words stay in the answer for the copy and the history. */}
      {!payload?.actions?.some(action => action.type === "ask_user") &&
        <div className="message-body"><Markdown text={turn.text} links={links} /></div>}
      {payload && <>
        <Sources citations={payload.citations ?? NO_CITATIONS} />
        {payload.retrieval?.graph && <p className="meta">Phần này do máy tổng hợp từ nhiều văn bản, chưa có điều khoản cụ thể để đối chiếu.</p>}
        {modelFailed && (
          <div className="message-error-actions">
            {onAgain && <button type="button" className="chat-action" onClick={onAgain}>Thử lại</button>}
            <a className="chat-action" href="/settings/models">Đổi model</a>
          </div>
        )}
        {(payload.actions ?? []).map((action, index) => <ActionCard key={index} action={action} ctx={cardCtx} />)}
        {/* The answering source (payload.answered_by) is not shown under the answer (owner, 2026-11-30). */}
        <MessageTools text={turn.text} onAgain={modelFailed ? undefined : onAgain} done={payload.task_status === "done" && !short} meta={status} />
      </>}
    </Frame>
  );
}
