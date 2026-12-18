// The steps of a turn (bước 3): each one shows as the turn reaches it, then collapsed as "Đã làm N bước" under the
// answer, also when the conversation is opened again (they are saved with it). Titles are built by the server from what
// this turn does ("Tra cứu quy chế sinh viên: “…”", "Đọc lịch 01/12–07/12"), not fixed per stage (owner, 2026-11-30). Only
// the titles are shown: the step's detail ("6 đoạn từ 2 văn bản: …") stays in the data but not on screen (owner, 2026-12-02).
import { memo } from "react";
import type { TurnStep } from "../api/chat";

const MARKS: Record<TurnStep["state"], string> = { running: "●", done: "✓", stopped: "■", waiting: "!" };
const STATES: Record<TurnStep["state"], string> = {
  running: "đang làm", done: "xong", stopped: "đã dừng", waiting: "chờ bạn",
};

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

export function StepList({ steps }: { steps: TurnStep[] }) {
  return (
    <ol className="turn-steps-list">
      {steps.map(step => (
        <li key={step.id} className={`turn-step ${step.state}`}>
          <span className="turn-step-mark" aria-hidden="true">{MARKS[step.state]}</span>
          <span className="turn-step-text">{stepLabel(step)}</span>
          <span className="sr-only"> ({STATES[step.state]})</span>
        </li>
      ))}
    </ol>
  );
}

/** Under a finished answer: collapsed, opened with a click. */
// Memoised (web goal 10): re-renders only when its props change.
export const SavedSteps = memo(function SavedSteps({ steps }: { steps: TurnStep[] }) {
  const work = steps.filter(step => step.kind === "tool_call");
  if (!work.length) return null;
  return (
    <details className="turn-steps">
      <summary>Đã làm {work.length} bước</summary>
      <StepList steps={steps} />
    </details>
  );
});
