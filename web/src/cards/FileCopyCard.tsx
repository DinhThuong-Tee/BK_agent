// The agent made an edited copy of a file of the computer, or a new file (app/core/agent/file_tools.py ``edit_file_copy``).
// The file itself never changes (owner, 2026-12-30): the student looks at the copy here, then saves it or says in the chat
// what else to change. The app keeps the copy for 30 days, so a card replayed from history works the same.
import { memo, useState } from "react";
import { CopyViewer } from "../files/CopyViewer";
import { allowFiles } from "../files/computerFiles";
import { SaveCopy } from "../files/SaveCopy";
import { visible } from "./ChangedLines";
import type { CardProps } from "./types";

export const FileCopyCard = memo(function FileCopyCard({ action }: CardProps<"file_copy">) {
  const [open, setOpen] = useState(false);
  return (
    <section className="chat-confirm file-copy" aria-label={action.source ? "Bản sửa" : "Tệp mới"}>
      <p className="file-copy-name"><strong>{visible(action.name)}</strong></p>
      <p className="chat-confirm-time">{visible(action.summary)} {action.source ? `(thêm ${action.added} dòng, bớt ${action.removed} dòng)` : ""}</p>
      <div className="chat-confirm-actions">
        <button type="button" className="chat-action primary" onClick={() => setOpen(true)}>{action.source ? "Xem bản sửa" : "Xem tệp"}</button>
        <SaveCopy id={action.copy_id} name={action.name} className="chat-action" />
      </div>
      <p className="chat-confirm-note">{action.source ? <>Tệp gốc <span className="file-copy-source">{visible(action.source)}</span> giữ nguyên. </> : ""}
        Chưa ưng thì nhắn mình cần sửa gì thêm.</p>
      {open && <CopyViewer id={action.copy_id} onClose={() => setOpen(false)} />}
    </section>
  );
});

/** A request for a file while the switch is off (app/core/chat/main_path.py): turn it on, then the request is sent again. */
export function AllowFilesCard({ action, ctx }: CardProps<"allow_files">) {
  const [state, setState] = useState<"" | "waiting" | "done">("");
  const [error, setError] = useState("");
  const allow = async () => {
    setState("waiting");
    setError("");
    try {
      await allowFiles(true);
      setState("done");
      ctx.ask(action.question);
    } catch (cause) {
      setError((cause as Error).message);
      setState("");
    }
  };
  if (!ctx.live) return <p className="chat-confirm-note">Bật hoặc tắt ở <a href="/settings/files">Cài đặt → Tệp trên máy</a>.</p>;
  return (
    <section className="chat-confirm" aria-label="Cho phép xem tệp trên máy">
      <p className="chat-confirm-effect">Phần đã đọc được gửi tới model bạn chọn để trả lời, sau khi che tên, số điện thoại và mã số.</p>
      {state === "done" ? <p className="chat-confirm-note" role="status">Đã bật. Tắt được ở Cài đặt → Tệp trên máy.</p> : (
        <div className="chat-confirm-actions">
          <button type="button" className="chat-action primary" disabled={state === "waiting" || ctx.busy} onClick={() => void allow()}>Cho phép xem tệp</button>
        </div>
      )}
      {error && <p className="chat-request-status" role="alert">{error}</p>}
    </section>
  );
}
