// An uploaded skill asks to run one of its scripts (app/skill_runtime/custom_skills/script_runs.py). Nothing has run
// yet: the card shows the skill, the script, its code hash and the exact input, then «Cho phép một lần» posts the
// plan's nonce to /v1/skills/script-runs/{id}/run. There is no "always allow" (decision Q3). «Từ chối và góp ý» drops
// the plan, and feedback is sent as the next message. The script runs in the WebAssembly sandbox: no network, no
// files of this computer except the attached one the card names as «bản gốc», for that run only. A .xlsx, .pdf, .csv or .txt
// the script wrote has «Lưu về máy», which asks where each time. A card replayed from history has no buttons (the plan lived in the server's memory).
import { memo, useState } from "react";
import { api, apiBytes, json } from "../api/client";
import { saveFile } from "../desktop";
import { Markdown } from "../chat/Markdown";
import { expiryLine, onEnter, useNow } from "./shared";
import type { CardProps } from "./types";

// The input of a command-line script (script_runs.CLI_SCHEMA): the card shows its command, then each file.
type CommandInput = { stdin?: string; files?: { name: string; characters: number; origin: string | null; cut: boolean; content: string; size?: number }[] };
type RunResult = { status: string; status_text: string; exit_code: number | null; seconds: number; answer: string;
  files?: WrittenFile[]; next?: CardProps<"script_run">["action"] | null };

// ``save``: the file's number for POST …/file, null when it may not be saved (``save_problem`` says why).
type WrittenFile = { name: string; size: number; content: string | null; cut: boolean; save?: number | null; save_problem?: string | null };

const size = (bytes: number) => bytes < 1024 ? `${bytes} byte` : bytes < 1024 * 1024 ? `${Math.round(bytes / 1024).toLocaleString("vi-VN")} KB`
  : `${(bytes / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB`;

function Written({ file, load }: { file: WrittenFile; load: (index: number) => Promise<Uint8Array> }) {
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState("");
  const index = file.save ?? null;
  const save = async () => {
    setSaving(true);
    setNote("");
    try {
      const place = await saveFile(file.name, () => load(index!));
      if (place) setNote(`Đã lưu: ${place}`);
    } catch (cause) {
      setNote((cause as Error).message);
    } finally {
      setSaving(false);
    }
  };
  return <>
    <details>
      <summary>Script đã ghi <code>{file.name}</code> · {size(file.size)}</summary>
      {file.content === null
        ? <p className="chat-confirm-note">Không phải tệp chữ nên không xem được ở đây.</p>
        : <pre className="chat-script-input">{file.content}{file.cut && "\n…"}</pre>}
      {file.save_problem && <p className="chat-confirm-note">Không lưu được về máy: {file.save_problem}.</p>}
    </details>
    {index !== null && (
      <div className="chat-confirm-actions">
        <button type="button" className="chat-action" disabled={saving} aria-label={`Lưu về máy: ${file.name}`} onClick={save}>Lưu về máy</button>
      </div>
    )}
    {note && <p className="chat-confirm-note" role="status">{note}</p>}
  </>;
}

function CommandLine({ command, input }: { command: string; input: CommandInput }) {
  return <>
    <pre className="chat-script-input" aria-label="Lệnh sẽ chạy">{command}</pre>
    {(input.files ?? []).map(file => (
      <details key={file.name}>
        <summary>Tệp <code>{file.name}</code> · {file.origin ?? "do model viết ra"} · {file.size !== undefined
          ? size(file.size) : `${file.characters.toLocaleString("vi-VN")} ký tự`}</summary>
        {file.size !== undefined && <p className="chat-confirm-note">Script đọc được toàn bộ tệp này, chỉ trong lần chạy bạn cho phép.</p>}
        {file.characters > 0 && <pre className="chat-script-input">{file.content}{file.content.length < file.characters && "\n…"}</pre>}
      </details>
    ))}
    {(input.files ?? []).some(file => file.cut) && (
      <p className="chat-confirm-note">Tệp quá dài: script chỉ nhận phần đầu, nên kết quả có thể thiếu.</p>
    )}
    {input.stdin && <details><summary>Dữ liệu nhập thêm (stdin)</summary><pre className="chat-script-input">{input.stdin}</pre></details>}
  </>;
}

// Memoised (web goal 10): re-renders only when its props change.
export const ScriptRunCard = memo(function ScriptRunCard({ action, ctx }: CardProps<"script_run">) {
  const [phase, setPhase] = useState<"open" | "running" | "done" | "declined">("open");
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const base = `/v1/skills/script-runs/${encodeURIComponent(action.plan_id)}`;
  const expiresAt = Date.parse(action.expires_at);
  const now = useNow(ctx.live && phase === "open");
  const expired = now >= expiresAt;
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
      <p><strong>{action.skill_name}</strong> · script <code>{action.script}</code>
        {(action.step ?? 1) > 1 && ` · lần ${action.step}/${action.max_steps}`}</p>
      <p className="chat-confirm-time">{action.description}</p>
      <p className="chat-confirm-hash" title={action.scripts_hash}>
        Mã script <code>{action.scripts_hash.slice(0, 12)}</code> · tối đa {action.timeout_seconds} giây · không có mạng,
        không đọc được tệp nào khác trên máy; chỉ ghi vào thư mục tạm, xóa sau khi chạy.
      </p>
      {action.command
        ? <CommandLine command={action.command} input={action.input as CommandInput} />
        : <pre className="chat-script-input" aria-label="Dữ liệu đưa vào script">{JSON.stringify(action.input, null, 2)}</pre>}
      {(action.outside ?? []).map((item, index) => (
        <details key={index}>
          <summary>Skill đã nhận kết quả tool <code>{item.tool}</code> của {item.where}; số trong lệnh có thể lấy từ đây</summary>
          <pre className="chat-script-input">{item.text}</pre>
        </details>
      ))}
      {(action.carried ?? []).length > 0 && <p className="chat-confirm-note">Dùng tiếp tệp của lần chạy trước: {action.carried!.join(", ")}.</p>}
      {!ctx.live && phase === "open" && <p className="chat-confirm-note">Yêu cầu chạy script này đã đóng.</p>}
      {ctx.live && phase === "open" && expired && <p className="chat-confirm-note">Yêu cầu đã hết hạn. Hãy hỏi lại skill.</p>}
      {open && Number.isFinite(expiresAt) && <p className="chat-confirm-note">{expiryLine(expiresAt, now)}.</p>}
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
                    onChange={event => setFeedback(event.target.value)}
                    onKeyDown={onEnter(() => { if (feedback.trim() && !ctx.busy) void decline(feedback); })} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={!feedback.trim() || ctx.busy} onClick={() => decline(feedback)}>Gửi góp ý</button>
            <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => decline("")}>Chỉ từ chối</button>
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
        {(result.files ?? []).map(file => (
          <Written key={file.name} file={file} load={index => apiBytes(`${base}/file`,
            json({ nonce: action.nonce, session_id: ctx.sessionId ?? null, index }))} />
        ))}
        {result.next ? <ScriptRunCard action={result.next} ctx={ctx} /> : <Markdown text={result.answer} />}
      </>}
    </section>
  );
});
