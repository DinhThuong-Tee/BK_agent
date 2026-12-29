// A free email the agent drafted (compose_message, docs/agent_main_path_plan.md 5h). The student edits recipient,
// subject and body, presses «Xem trước email», then opens the mail app or, when sending is switched on, sends it
// through MailSendBox («Xác nhận gửi»). Editing after the preview closes it: a new preview is needed before sending.
// The server checks the message again (one plain address of any domain, no attachments); an address outside
// hust.edu.vn gets a warning, as in the plan the server returns.
import { memo, useState, type FormEvent } from "react";
import { mailtoHref, type MailMessage } from "../api/studentRequests";
import { MailSendBox } from "./MailSendBox";
import { MailSummary } from "./MailSummary";
import type { CardProps } from "./types";
import { busyClass } from "../layout/shimmer";

const ADDRESS = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/;
const SCHOOL = /@([A-Za-z0-9-]+\.)*hust\.edu\.vn$/i;

/** One plain address: the same rule the server applies (message_rules.valid_recipient). */
export function plainAddress(value: string): boolean {
  return value.trim().length <= 254 && ADDRESS.test(value.trim());
}
/** An address of the school (hust.edu.vn or a subdomain), like message_rules.school_recipient. */
export function schoolAddress(value: string): boolean {
  return plainAddress(value) && SCHOOL.test(value.trim());
}

// Memoised (web goal 10): re-renders only when its props change.
export const MessageDraftCard = memo(function MessageDraftCard({ action, ctx }: CardProps<"student_message_draft">) {
  const [message, setMessage] = useState<MailMessage>({ to: action.to ?? "", subject: action.subject, body: action.body });
  const [reviewed, setReviewed] = useState<MailMessage | null>(null);
  const [status, setStatus] = useState("");
  const edit = (key: keyof MailMessage) => (event: { target: { value: string } }) =>
    setMessage(current => ({ ...current, [key]: event.target.value }));
  const review = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!plainAddress(message.to)) {
      setStatus("Người nhận phải là đúng một địa chỉ email, ví dụ ten@gmail.com hoặc ten.ho@hust.edu.vn.");
      return;
    }
    setStatus("");
    setReviewed({ to: message.to.trim(), subject: message.subject.trim(), body: message.body.trim() });
  };
  return (
    <section className="chat-request-card chat-message-card">
      <form className="chat-request-fields chat-message-fields" hidden={reviewed !== null} onSubmit={review}>
        <strong>Email soạn sẵn</strong>
        <label className="chat-request-field">
          <span>Người nhận *</span>
          <input name="to" type="email" autoComplete="off" spellCheck={false} required maxLength={254} value={message.to} onChange={edit("to")}
                 placeholder="ten@gmail.com hoặc ten.ho@hust.edu.vn" />
        </label>
        <label className="chat-request-field">
          <span>Tiêu đề *</span>
          <input name="subject" autoComplete="off" required maxLength={200} value={message.subject} onChange={edit("subject")} />
        </label>
        <label className="chat-request-field">
          <span>Nội dung *</span>
          <textarea name="body" required maxLength={8000} rows={10} value={message.body} onChange={edit("body")} />
        </label>
        <p className="chat-request-notice">Bạn sửa tùy ý. BK-Agent chỉ gửi khi bạn bấm «Xác nhận gửi», tới đúng một người nhận, không đính kèm tệp.</p>
        <button type="submit" className="chat-action primary">Xem trước email</button>
      </form>
      {reviewed && (
        <div className="chat-request-preview">
          <MailSummary to={reviewed.to} subject={reviewed.subject} body={reviewed.body} attachments={[]} />
          {!schoolAddress(reviewed.to) &&
            <p className="chat-request-warning">Người nhận không thuộc email của Trường: kiểm tra kỹ địa chỉ trước khi gửi.</p>}
          <pre className="chat-request-body">{reviewed.body}</pre>
          <a className="chat-action" href={mailtoHref(reviewed.to, reviewed.subject, reviewed.body)}
             onClick={() => setStatus("BK-Agent chưa gửi email. Hãy kiểm tra và tự gửi trong ứng dụng email.")}>Mở ứng dụng email</a>
          <button type="button" className="chat-action" onClick={() => navigator.clipboard?.writeText(
            `Tới: ${reviewed.to}\nTiêu đề: ${reviewed.subject}\n\n${reviewed.body}`).then(() => setStatus("Đã sao chép email."), () => undefined)}>
            Sao chép
          </button>
          {ctx.live && <MailSendBox message={reviewed} onStatus={setStatus} sessionId={ctx.sessionId} />}
          <button type="button" className="chat-action" onClick={() => { setReviewed(null); setStatus(""); }}>Sửa nội dung</button>
        </div>
      )}
      <p className={busyClass("chat-request-status", status)} role="status">{status}</p>
    </section>
  );
});
