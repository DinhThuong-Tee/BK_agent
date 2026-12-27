// The steps of a turn (bước 3): each one shows as the turn reaches it, then collapsed as "Đã làm N bước" in the
// same place, above the answer, also when the conversation is opened again (they are saved with it). Titles are built by the server from what
// this turn does ("Tra cứu quy chế sinh viên: “…”", "Đọc lịch 01/12–07/12"), not fixed per stage (owner, 2026-11-30). Only
// the titles are shown: the step's detail ("6 đoạn từ 2 văn bản: …") stays in the data but not on screen (owner, 2026-12-02),
// except on a failed step, whose detail is the tool's own reason (2026-12-18). Each row has an icon for its state and,
// when the step took a second or more, its time (``ms``, app/core/progress.py SLOW_MS). The collapsed line says how
// many failed (a failed step of this visit opens the list, and offers what to do about it: ``stepHelp``, or asking again), and «Mở trace» opens the turn in a local Langfuse when the server gave its address (``trace_url``).
import { memo, type ReactNode } from "react";
import type { TurnStep } from "../api/chat";
import { safeUrl } from "./parse";

const svg = (path: ReactNode) => (
  <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.7"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{path}</svg>
);
const MARKS: Record<TurnStep["state"], ReactNode> = {
  running: "●",
  done: svg(<path d="m3.5 8.5 3 3 6-7" />),
  stopped: svg(<rect x="4.5" y="4.5" width="7" height="7" rx="1" />),
  waiting: svg(<><circle cx="8" cy="8" r="5.5" /><path d="M8 5v3.2l2 1.3" /></>),
  failed: svg(<><path d="M8 2.5 14 13H2Z" /><path d="M8 6.5v3M8 11.2h.01" /></>),
};
const PLAN_MARK = svg(<path d="M3 4.5h10M3 8h7M3 11.5h5" />);
const STATES: Record<TurnStep["state"], string> = {
  running: "đang làm", done: "xong", stopped: "đã dừng", waiting: "chờ bạn", failed: "không thành công",
};
const seconds = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1, minimumFractionDigits: 1 });

/** "Đang tra cứu quy chế sinh viên: “…”…" while it runs, "Tra cứu quy chế sinh viên: “…”" once done. The agent's plan
 * ("Kế hoạch: Đọc lịch → Tìm giờ trống") is what it means to do, so it reads the same while it runs. */
export function stepLabel(step: TurnStep): string {
  if (step.kind === "plan") return step.title;
  const plain = step.title.replace(/^Đang\s+/u, "").replace(/…$/u, "").trim();
  if (!plain) return step.title;
  // "…" only while it runs: the step the turn is on ends in "…", and loses it when the turn moves on (owner, 2026-12-16).
  if (step.state === "running") return "Đang " + plain[0].toLocaleLowerCase("vi") + plain.slice(1) + "…";
  return plain[0].toLocaleUpperCase("vi") + plain.slice(1);
}

/** "1,4 giây" for a step of 1 400 ms; "" when the server did not time it (quicker than a second). */
export function stepTime(step: TurnStep): string {
  if (!step.ms || step.ms < 1000) return "";
  return step.ms >= 60_000 ? `${Math.round(step.ms / 60_000)} phút` : `${seconds.format(step.ms / 1000)} giây`;
}

/** The page where a failed step can be put right, read from the tool's own words; null when none is known. */
export function stepHelp(reason: string | null | undefined): { href: string; label: string } | null {
  if (!reason) return null;
  if (/google|gmail|outlook|hộp thư/i.test(reason) && /kết nối|hết hạn|đăng nhập|quyền|phiên/i.test(reason)) return { href: "/connections", label: "Mở trang Kết nối" };
  if (/\bmodel\b|api key/i.test(reason)) return { href: "/settings/models", label: "Mở Cài đặt model" };
  if (/\bmcp\b/i.test(reason)) return { href: "/mcp", label: "Mở trang MCP" };
  return null;
}

/** ``help``: under a finished answer, a failed step links the page that puts it right. */
export function StepList({ steps, help = false }: { steps: TurnStep[]; help?: boolean }) {
  return (
    <ol className="turn-steps-list">
      {steps.map(step => {
        const time = stepTime(step);
        const fix = help && step.state === "failed" ? stepHelp(step.detail) : null;
        return (
          <li key={step.id} className={`turn-step ${step.state}${step.kind === "plan" ? " plan" : ""}`}>
            <span className="turn-step-mark" aria-hidden="true">{step.kind === "plan" && step.state !== "running" ? PLAN_MARK : MARKS[step.state]}</span>
            <span className="turn-step-text">
              <span>{stepLabel(step)}</span>
              {step.state === "failed" && step.detail && <span className="turn-step-reason">{step.detail}</span>}
              {fix && <a className="turn-step-help" href={fix.href}>{fix.label}</a>}
            </span>
            {time && <span className="turn-step-time">{time}</span>}
            <span className="sr-only"> ({STATES[step.state]})</span>
          </li>
        );
      })}
    </ol>
  );
}

/** Above a finished answer: collapsed, opened with a click; the summary says how many steps failed. ``live``: an answer
 *  of this visit, whose failed step is shown at once. ``onAgain``: ask the question again (the newest answer only). */
// Memoised (web goal 10): re-renders only when its props change.
export const SavedSteps = memo(function SavedSteps({ steps, traceUrl, live = false, onAgain }: {
  steps: TurnStep[]; traceUrl?: string | null; live?: boolean; onAgain?: () => void;
}) {
  const work = steps.filter(step => step.kind === "tool_call");
  if (!work.length) return null;
  const failed = work.filter(step => step.state === "failed").length;
  const total = work.reduce((sum, step) => sum + (step.ms ?? 0), 0);
  // Only a local Langfuse (the server gives no address otherwise), and only http(s).
  const trace = safeUrl(traceUrl ?? undefined);
  return (
    <details className={`turn-steps${failed ? " has-failed" : ""}`} open={live && failed > 0}>
      <summary>
        Đã làm {work.length} bước
        {failed > 0 && <span className="turn-steps-failed"> · {failed} bước không thành công</span>}
        {total >= 1000 && <span className="turn-steps-time"> · {stepTime({ ...work[0], ms: total })}</span>}
      </summary>
      <StepList steps={steps} help />
      {failed > 0 && onAgain && <button type="button" className="chat-action turn-steps-again" onClick={onAgain}>Hỏi lại câu này</button>}
      {trace && (
        <a className="turn-steps-trace" href={trace.href} target="_blank" rel="noopener noreferrer"
           title="Xem lượt này trong Langfuse trên máy">Mở trace ↗</a>
      )}
    </details>
  );
});
