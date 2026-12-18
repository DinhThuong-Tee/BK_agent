// The one-line summary over an email's text (2026-12-18): who it goes to, its subject, what is attached and how long
// it is, before the full body below it. Used by the email preview of a free draft (MessageDraftCard), of a form's
// email (RequestCard) and by the «Xác nhận gửi» step (MailSendBox), so the student sees what they approve at a glance.
// Display only: it never sends or prepares anything.
import { schoolAddress } from "./MessageDraftCard";

export function MailSummary({ from, to, name, subject, body, attachments }: {
  from?: string; to: string; name?: string | null; subject: string; body: string;
  /** Files going with it; undefined when not known yet (they are picked at «Chuẩn bị gửi»). */
  attachments?: { name: string; size: number }[];
}) {
  const words = body.trim() ? body.trim().split(/\s+/).length : 0;
  const outside = to && !schoolAddress(to);
  return (
    <dl className="mail-summary" aria-label="Tóm tắt email">
      {from && <div><dt>Từ</dt><dd>{from}</dd></div>}
      <div>
        <dt>Tới</dt>
        <dd>
          {name ? `${name} <${to}>` : to}
          {outside && <span className="mail-summary-flag" title="Địa chỉ không thuộc hust.edu.vn">ngoài Trường</span>}
        </dd>
      </div>
      <div className="mail-summary-subject"><dt>Tiêu đề</dt><dd>{subject || "(không có tiêu đề)"}</dd></div>
      {attachments !== undefined && (
        <div>
          <dt>Đính kèm</dt>
          <dd>{attachments.length
            ? attachments.map(item => `${item.name} (${Math.ceil(item.size / 1000)} kB)`).join(", ")
            : "không có"}</dd>
        </div>
      )}
      <div><dt>Độ dài</dt><dd>{words} từ</dd></div>
    </dl>
  );
}
