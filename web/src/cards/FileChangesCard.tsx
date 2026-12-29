// The agent asks to change files of the work folder (app/core/agent/file_tools.py). Nothing is written yet: the card shows
// every removed and added line and every moved file's old and new place, and «Cho phép một lần» answers as an mcp_call card's does (call_id, nonce). The app then
// makes the plan again from the disk and writes only when it is this one. The lines are the student's own files and the
// model's text: always shown as text, with the characters that do not show, or turn the reading order round, written out.
import { memo, useState } from "react";
import type { components } from "../api/schema";
import { folderName, undoChanges } from "../setup/workFolder";
import { expiryLine, onEnter, useNow } from "./shared";
import type { CardProps } from "./types";

type FileChange = components["schemas"]["FileChange"];
type Line = components["schemas"]["ChangedLine"];
const ACTION_WORDS = { edit: "Sửa", create: "Tạo", delete: "Xóa", move: "Chuyển" } as const;
const SIGN = { add: "+", del: "−", same: " ", gap: "" } as const;
const SAID = { add: "Thêm: ", del: "Bớt: ", same: "", gap: "" } as const;
const HIDDEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb]/g;

/** "a⟦U+202E⟧b": what cannot be seen on the card is named on it. */
export const visible = (text: string) =>
  text.replace(HIDDEN, char => `⟦U+${char.charCodeAt(0).toString(16).toUpperCase().padStart(4, "0")}⟧`);

type Changed = { path: string; action: FileChange["action"]; to?: string | null; is_folder?: boolean };
const parent = (path: string) => path.slice(0, path.lastIndexOf("/") + 1);

/** "Sửa bai1.md", "Đổi tên a.md → b.md", "Chuyển thư mục Cũ → Kỳ 1/Cũ": what is done to one file or folder. */
export function ChangedFile({ file }: { file: Changed }) {
  const renamed = file.action === "move" && !!file.to && parent(file.to) === parent(file.path);
  return (
    <>
      <span className={`file-change-action is-${file.action}`}>{renamed ? "Đổi tên" : ACTION_WORDS[file.action]}{file.is_folder && " thư mục"}</span>{" "}
      <code>{visible(file.path)}</code>
      {file.to && <>{" "}<span aria-hidden="true">→</span><span className="sr-only">thành</span>{" "}<code>{visible(file.to)}</code></>}
    </>
  );
}

function Lines({ file }: { file: FileChange }) {
  if (file.action === "delete") return <p className="file-change-note">Cả tệp ({file.size}) được chuyển vào Thùng rác.</p>;
  if (!file.lines.length) return <p className="file-change-note">Tệp trống.</p>;
  return (
    <div className="file-change-lines" role="region" tabIndex={0} aria-label={`Thay đổi của ${file.path}`}>
      {file.lines.map((line: Line, at) => line.kind === "gap"
        ? <div key={at} className="is-gap" aria-label="Các dòng không đổi">⋯</div>
        : <div key={at} className={`is-${line.kind}`}>
            <span aria-hidden="true">{line.new ?? line.old}</span><span aria-hidden="true">{SIGN[line.kind]}</span>
            <code>{SAID[line.kind] && <span className="sr-only">{SAID[line.kind]}</span>}{visible(line.text) || " "}</code>
          </div>)}
    </div>
  );
}

// Memoised (web goal 10): re-renders only when its props change.
export const FileChangesCard = memo(function FileChangesCard({ action, ctx }: CardProps<"file_changes">) {
  const [answered, setAnswered] = useState<"allowed" | "declined" | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const expiresAt = Date.parse(action.expires_at);
  const now = useNow(ctx.live && !answered);
  const expired = now >= expiresAt;
  const open = ctx.live && !answered && !expired;
  const answer = (allow: boolean, label: string) => {
    setAnswered(allow ? "allowed" : "declined");
    setRejecting(false);
    ctx.answerCall({ call_id: action.call_id, nonce: action.nonce, allow }, label);
  };
  return (
    <section className="chat-confirm file-changes" aria-label="Duyệt thay đổi tệp">
      <p><strong>{visible(action.summary)}</strong></p>
      <p className="chat-confirm-time">{action.files.length} {action.files.some(file => file.is_folder) ? "mục" : "tệp"} trong <span title={action.folder}>«{folderName(action.folder)}»</span></p>
      {action.files.map(file => file.action === "move"
        ? <p key={file.path} className="file-change file-change-move">
            <ChangedFile file={file} />{file.is_folder && <>{" "}<small>(cả thư mục: {file.size})</small></>}
          </p>
        : (
        <details key={file.path} className="file-change" open>
          <summary>
            <ChangedFile file={file} />
            {file.action !== "delete" && <small aria-label={`thêm ${file.added} dòng, bớt ${file.removed} dòng`}>+{file.added} −{file.removed}</small>}
          </summary>
          <Lines file={file} />
        </details>
      ))}
      {!ctx.live && !answered && <p className="chat-confirm-note">Đề xuất này đã đóng.</p>}
      {ctx.live && !answered && expired && <p className="chat-confirm-note">Đề xuất đã hết hạn nên không ghi được nữa. Hãy nhờ lại.</p>}
      {open && Number.isFinite(expiresAt) && <p className="chat-confirm-note">{expiryLine(expiresAt, now)}.</p>}
      {open && (
        <div className="chat-confirm-actions">
          <button type="button" className="chat-action primary chat-confirm-yes" disabled={ctx.busy}
                  onClick={() => answer(true, "Cho phép một lần")}>Cho phép một lần</button>
          <button type="button" className="chat-action" disabled={ctx.busy} aria-expanded={rejecting}
                  onClick={() => setRejecting(value => !value)}>Từ chối và góp ý</button>
        </div>
      )}
      {open && rejecting && (
        <div className="chat-confirm-reject">
          <textarea aria-label="Góp ý cho agent" rows={2} value={feedback} placeholder="Ví dụ: giữ nguyên phần mở đầu…"
                    onChange={event => setFeedback(event.target.value)}
                    onKeyDown={onEnter(() => { if (feedback.trim() && !ctx.busy) answer(false, feedback.trim()); })} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={!feedback.trim() || ctx.busy}
                    onClick={() => answer(false, feedback.trim())}>Gửi góp ý</button>
            <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => answer(false, "Từ chối")}>Chỉ từ chối</button>
          </div>
        </div>
      )}
      {answered === "allowed" && <p className="chat-confirm-note" role="status">Đã gửi lời cho phép một lần; kết quả ở câu trả lời bên dưới.</p>}
      {answered === "declined" && <p className="chat-confirm-note" role="status">Đã từ chối; không tệp nào bị đổi.</p>}
    </section>
  );
});

/** What was written, with «Hoàn tác»; a replayed one points to the settings page, which knows what can still be undone. */
export const FileChangesDoneCard = memo(function FileChangesDoneCard({ action, ctx }: CardProps<"file_changes_done">) {
  const [undone, setUndone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const undo = async () => {
    setBusy(true);
    setMessage("");
    try { await undoChanges(action.change_id); setUndone(true); } catch (cause) { setMessage((cause as Error).message); } finally { setBusy(false); }
  };
  return (
    <section className="chat-confirm file-changes" aria-label="Tệp đã đổi">
      <p><strong>Đã ghi vào «{folderName(action.folder)}»</strong></p>
      <ul className="file-changes-done">
        {action.files.map(file => (
          <li key={file.path}><ChangedFile file={file} /></li>
        ))}
      </ul>
      {ctx.live && !undone && (
        <div className="chat-confirm-actions">
          <button type="button" className="chat-action" disabled={busy} onClick={() => void undo()}>Hoàn tác</button>
        </div>
      )}
      {undone && <p className="chat-confirm-note" role="status">Đã hoàn tác: các tệp về như trước.</p>}
      {message && <p className="chat-request-status" role="alert">{message}</p>}
      {!ctx.live && <p className="chat-confirm-note">Muốn hoàn tác, mở <a href="/settings/folder">Cài đặt → Thư mục</a>.</p>}
    </section>
  );
});
