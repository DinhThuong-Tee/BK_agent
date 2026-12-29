// The agent asks to call one MCP tool that needs the student's word first (app/core/agent/calls.py): a write tool of a
// server they made on the MCP page, or any tool of a server outside the app. Nothing has been sent: the card shows the
// server, where the data goes and the exact arguments. «Cho phép một lần» sends a chat turn with mcp_call {call_id,
// nonce, allow: true}; the agent then calls the tool and goes on from its result. «Từ chối» sends allow: false (with
// the feedback, if any, as the turn's text). No "always allow". A card replayed from history has no buttons.
// ``connects``: the call is the first one of a new server the agent found in the public MCP Registry
// (app/core/agent/mcp_discovery.py): the card shows its address and tools, and allowing it also keeps the server.
import { memo, useState } from "react";
import { visible } from "./FileChangesCard";
import { expiryLine, onEnter, useNow } from "./shared";
import type { CardProps } from "./types";

/** One argument as read on the card: text as it is, anything else as JSON; hidden characters are written out. */
const shown = (value: unknown) => visible(typeof value === "string" ? value : JSON.stringify(value));

// Memoised (web goal 10): re-renders only when its props change.
export const McpCallCard = memo(function McpCallCard({ action, ctx }: CardProps<"mcp_call">) {
  const [answered, setAnswered] = useState<"allowed" | "declined" | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const expiresAt = Date.parse(action.expires_at);
  const now = useNow(ctx.live && !answered);
  const expired = now >= expiresAt;
  const open = ctx.live && !answered && !expired;
  const connects = action.connects;
  const allowLabel = connects ? "Kết nối và cho phép một lần" : "Cho phép một lần";
  const answer = (allow: boolean, label: string) => {
    setAnswered(allow ? "allowed" : "declined");
    setRejecting(false);
    ctx.answerCall({ call_id: action.call_id, nonce: action.nonce, allow }, label);
  };

  return (
    <section className="chat-confirm chat-mcp-call" aria-label={connects ? "Duyệt kết nối MCP server mới" : "Duyệt lời gọi tool MCP"}>
      {connects && <p className="chat-confirm-note">Kết nối MCP server mới, agent tìm thấy trên MCP Registry</p>}
      <p><strong>{action.server_title}</strong> · tool <code>{action.tool}</code></p>
      <p className={action.where ? "chat-confirm-warning" : "chat-confirm-time"}>
        {action.where
          ? <>Server ngoài app: tham số dưới đây sẽ được gửi tới <code>{action.where}</code>.</>
          : <>API của app trên máy này (server bạn tự thêm ở trang MCP).</>}
      </p>
      {connects && (
        <p className="chat-confirm-warning">
          Server của người lạ (<code>{connects.registry_name}</code>, địa chỉ <code>{connects.url}</code>), BK-Agent không
          kiểm chứng được. Cho phép thì server được lưu ở trang MCP với {connects.tools.length} tool
          ({connects.tools.join(", ")}); mỗi lần gọi sau vẫn hỏi bạn, và bạn xóa nó ở đó lúc nào cũng được.
        </p>
      )}
      {action.description && <p className="chat-confirm-note">{connects && "Mô tả do server tự viết: "}{action.description}</p>}
      <dl className="chat-call-args" aria-label="Tham số gửi cho tool">
        {Object.entries(action.arguments).map(([name, value]) => (
          <div key={name}><dt>{visible(name)}</dt><dd>{shown(value)}</dd></div>
        ))}
      </dl>
      {Object.keys(action.arguments).length === 0
        ? <p className="chat-confirm-note">Không gửi tham số nào.</p>
        : <details className="chat-confirm-note">
            <summary>Xem dạng JSON</summary>
            <pre className="chat-script-input">{visible(JSON.stringify(action.arguments, null, 2))}</pre>
          </details>}
      {!ctx.live && !answered && <p className="chat-confirm-note">Yêu cầu gọi tool này đã đóng.</p>}
      {ctx.live && !answered && expired && <p className="chat-confirm-note">Yêu cầu đã hết hạn. Hãy hỏi lại.</p>}
      {open && Number.isFinite(expiresAt) && <p className="chat-confirm-note">{expiryLine(expiresAt, now)}.</p>}
      {open && (
        <div className="chat-confirm-actions">
          <button type="button" className="chat-action primary chat-confirm-yes" disabled={ctx.busy}
                  onClick={() => answer(true, allowLabel)}>{allowLabel}</button>
          <button type="button" className="chat-action" disabled={ctx.busy} aria-expanded={rejecting}
                  onClick={() => setRejecting(value => !value)}>Từ chối và góp ý</button>
        </div>
      )}
      {open && rejecting && (
        <div className="chat-confirm-reject">
          <textarea aria-label="Góp ý cho agent" rows={2} value={feedback} placeholder="Ví dụ: chỉ cần thời tiết hôm nay…"
                    onChange={event => setFeedback(event.target.value)}
                    onKeyDown={onEnter(() => { if (feedback.trim() && !ctx.busy) answer(false, feedback.trim()); })} />
          <div className="chat-confirm-actions">
            <button type="button" className="chat-action" disabled={!feedback.trim() || ctx.busy}
                    onClick={() => answer(false, feedback.trim())}>Gửi góp ý</button>
            <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => answer(false, "Từ chối")}>Chỉ từ chối</button>
          </div>
        </div>
      )}
      {answered === "allowed" && <p className="chat-confirm-note" role="status">{connects ? "Đã gửi lời cho phép kết nối và gọi một lần" : "Đã gửi lời cho phép gọi một lần"}; kết quả ở câu trả lời bên dưới.</p>}
      {answered === "declined" && <p className="chat-confirm-note" role="status">{connects ? "Đã từ chối; server không được kết nối." : "Đã từ chối; tool không được gọi."}</p>}
    </section>
  );
});
