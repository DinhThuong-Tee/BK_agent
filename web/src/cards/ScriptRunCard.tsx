// An uploaded skill asks to run one of its scripts (app/skill_runtime/custom_skills/script_runs.py). Nothing has run
// yet: the card shows the skill, the script, its code hash and the exact input, then «Cho phép một lần» posts the
// plan's nonce to /v1/skills/script-runs/{id}/run. There is no "always allow" (decision Q3). «Từ chối và góp ý» drops
// the plan, and feedback is sent as the next message. The script runs in the WebAssembly sandbox: no network, no
// files of this computer. A card replayed from history has no buttons (the plan lived in the server's memory).
import { memo, useState } from "react";
import { api, json } from "../api/client";
import { Markdown } from "../chat/Markdown";
import type { CardProps } from "./types";

type RunResult = { status: string; status_text: string; exit_code: number | null; seconds: number; answer: string };

// Memoised (web goal 10): re-renders only when its props change.
export const ScriptRunCard = memo(function ScriptRunCard({ action, ctx }: CardProps<"script_run">) {
  const [phase, setPhase] = useState<"open" | "running" | "done" | "declined">("open");
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const base = `/v1/skills/script-runs/${encodeURIComponent(action.plan_id)}`;
  const expired = Date.now() >= Date.parse(action.expires_at);
  const open = ctx.live && phase === "open" && !expired;

  const allow = async () => {
    setPhase("running");
    setError("");
    try {
      setResult(await api<RunResult>(`${base}/run`, json({ nonce: action.nonce, session_id: ctx.sessionId ?? null })));
      setPhase("done");
    } catch (cause) {
      setError((cause as Error).message);
      setPhase("done");
    }
  };
  const stop = () => { void api(`${base}/stop`, json({ nonce: action.nonce })).catch(() => undefined); };
  const decline = async (text: string) => {
    await api(`${base}/decline`, json({ nonce: action.nonce })).catch(() => undefined);
    setPhase("declined");
    setRejecting(false);
    if (text.trim()) ctx.ask(text.trim());
  };

  return (
    <section className="chat-confirm chat-script-run" aria-label="Duyệt chạy script">
      <p><strong>{action.skill_name}</strong> · script <code>{action.script}</code></p>
      <p className="chat-confirm-time">{action.description}</p>
      <p className="chat-confirm-hash" title={action.scripts_hash}>
        Mã script <code>{action.scripts_hash.slice(0, 12)}</code> · tối đa {action.timeout_seconds} giây · không có mạng,
        không đọc được tệp nào khác trên máy.
      </p>
      <pre className="chat-script-input" aria-label="Dữ liệu đưa vào script">{JSON.stringify(action.input, null, 2)}</pre>
      {!ctx.live && phase === "open" && <p className="chat-confirm-note">Yêu cầu chạy script này đã đóng.</p>}
      {ctx.live && phase === "open" && expired && <p className="chat-confirm-note">Yêu cầu đã hết hạn. Hãy hỏi lại skill.</p>}
      {open && (
        <div className="chat-confirm-actions">
          <button type="button" className="chat-action primary chat-confirm-yes" disabled={ctx.busy} onClick={allow}>Cho phép một lần</button>
          <button type="button" className="chat-action" disabled={ctx.busy} aria-expanded={rejecting}
                  onClick={() => setRejecting(value => !value)}>Từ chối và góp ý</button>
        </div>
      )}
      {open && rejecting && (
        <div className="chat-confirm-reject">
          <textarea aria-label="Góp ý cho skill" rows={2} value={feedback} placeholder="Ví dụ: dùng điểm kỳ 20261 thôi…"
                    onChange={event => setFeedback(event.target.value)} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={!feedback.trim()} onClick={() => decline(feedback)}>Gửi góp ý</button>
            <button type="button" className="chat-action" onClick={() => decline("")}>Chỉ từ chối</button>
          </div>
        </div>
      )}
      {phase === "running" && (
        <p className="chat-confirm-note" role="status"><span className="shimmer">Đang chạy script…</span> <button type="button" className="chat-action" onClick={stop}>Dừng</button></p>
      )}
      {phase === "declined" && <p className="chat-confirm-note">Đã từ chối; script không chạy.</p>}
      {error && <p className="chat-request-status" role="status">{error}</p>}
      {result && <>
        <p className="chat-confirm-note" role="status">Script {result.status_text} sau {result.seconds} giây.</p>
        <Markdown text={result.answer} />
      </>}
    </section>
  );
});
