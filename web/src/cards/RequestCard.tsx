// Forms and emails: pick a template, fill its fields, preview the draft, then download it, open the mail app or
// (when switched on) send it from the student's mailbox. Port of studentRequestCard in the old app/web/chat.js.
// Links come from the verified procedures table and only https ones become clickable.
import { memo, useEffect, useMemo, useState, type FormEvent } from "react";
import { draft as makeDraft, mailtoHref, templates as loadTemplates, type Draft, type Template } from "../api/studentRequests";
import { MailSendBox } from "./MailSendBox";
import { MailSummary } from "./MailSummary";
import type { CardProps } from "./types";
import { busyClass } from "../layout/shimmer";

function RequestLink({ text, url, className = "chat-action" }: { text: string; url?: string | null; className?: string }) {
  return url?.startsWith("https://")
    ? <a className={className} href={url} target="_blank" rel="noopener noreferrer">{text}</a>
    : <span className={className}>{text}</span>;
}

export function requestPlace(item: Template & Partial<Draft>): string {
  if (item.kind === "in_person") return item.submit_at ?? "";
  if (item.kind === "guide") return item.procedure_note ?? "";  // the table's own wording: "Nộp đơn trực tiếp tại …"
  if (item.kind === "form") return `Nơi nộp: ${item.recipient_name ?? ""}`;
  if (item.recipient_missing) return `Bảng thủ tục chưa ghi địa chỉ email cho «${item.procedure ?? item.title}»; BK-Agent không tự điền địa chỉ.`;
  return `Người nhận: ${item.recipient_name ?? ""}${item.recipient_email ? ` · ${item.recipient_email}` : ""}`;
}

function Sources({ item }: { item: Template }) {
  return (
    <div className="chat-request-notice chat-request-sources">
      {item.procedure_note && item.kind !== "guide" && <p>Ghi chú trong bảng thủ tục: {item.procedure_note}</p>}
      {(item.see_also ?? []).map(other => (
        <p key={other.url}>Xem thêm: <RequestLink text={other.title} url={other.url} className="chat-request-link" />{other.note ? ` — ${other.note}` : ""}</p>
      ))}
      {item.source?.title && <p>Theo: <RequestLink text={item.source.title} url={item.source.url} className="chat-request-link" /></p>}
    </div>
  );
}

function DraftPreview({ item, values, result, onEdit, onStatus, sessionId }: {
  item: Template; values: Record<string, string>; result: Draft; onEdit: () => void; onStatus: (text: string) => void;
  sessionId?: string;
}) {
  const download = useMemo(() => result.kind === "email" ? ""
    : URL.createObjectURL(new Blob([result.body], { type: "text/plain;charset=utf-8" })), [result]);
  useEffect(() => () => { if (download) URL.revokeObjectURL(download); }, [download]);
  return (
    <div className="chat-request-preview">
      {result.to
        ? <MailSummary to={result.to} name={result.recipient_name} subject={result.subject ?? ""} body={result.body} />
        : <p className="chat-request-recipient">{requestPlace({ ...item, ...result })}</p>}
      <pre className="chat-request-body">{result.body}</pre>
      {result.notice && <p className="chat-request-notice">{result.notice}</p>}
      {result.form_url && <RequestLink text="Tải mẫu đơn chính thức" url={result.form_url} className="chat-action chat-request-official" />}
      {result.kind !== "email"
        ? <a className="chat-action" href={download} download="ban-nhap-don.txt">Tải bản nháp đơn</a>
        : <>
          <a className="chat-action" href={mailtoHref(result.to ?? "", result.subject ?? "", result.body)}
             onClick={() => onStatus("BK-Agent chưa gửi email. Hãy kiểm tra và tự gửi trong ứng dụng email.")}>Mở ứng dụng email</a>
          {result.to && <MailSendBox templateId={item.id} fields={values} onStatus={onStatus} sessionId={sessionId} />}
        </>}
      <button type="button" className="chat-action" onClick={onEdit}>Sửa nội dung</button>
    </div>
  );
}

function TemplateForm({ item, onStatus, sessionId }: { item: Template; onStatus: (text: string) => void; sessionId?: string }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Draft | null>(null);
  const [working, setWorking] = useState(false);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fields = Object.fromEntries([...new FormData(event.currentTarget).entries()].map(([key, value]) => [key, String(value)]));
    setWorking(true);
    onStatus("Đang tạo bản nháp…");
    try {
      setValues(fields);
      setResult(await makeDraft(item.id, fields));
      onStatus("");
    } catch (error) {
      onStatus((error as Error).message);
    } finally {
      setWorking(false);
    }
  };
  const guide = item.kind === "guide";
  return <>
    {/* The form stays mounted while the preview shows, so "Sửa nội dung" returns to the values typed. */}
    <form className="chat-request-fields" hidden={result !== null} onSubmit={guide ? event => event.preventDefault() : submit}>
      <strong>{item.title}</strong>
      <p className="chat-request-recipient">{requestPlace(item)}</p>
      {item.form_url && <RequestLink text={item.kind === "form" ? "Tải mẫu đơn chính thức (nên dùng)" : "Tải mẫu đơn chính thức"}
                                     url={item.form_url} className="chat-action chat-request-official" />}
      {item.fields.map(field => (
        <label key={field.name} className="chat-request-field">
          <span>{field.label}{field.required ? " *" : ""}</span>
          {field.multiline ? <textarea name={field.name} autoComplete="off" required={field.required} maxLength={4000} />
            : <input name={field.name} autoComplete="off" required={field.required} maxLength={300} />}
        </label>
      ))}
      {guide && (item.links ?? []).map(link => (  // guide-only: no fields and no draft, the table's own links
        <RequestLink key={link.url} text={link.label.replace(/\s*tại đây$/i, "")} url={link.url} className="chat-action chat-request-guide-link" />
      ))}
      {item.notice && <p className="chat-request-notice">{item.notice}</p>}
      <Sources item={item} />
      {!guide && (
        <button type="submit" className="chat-action primary" disabled={working || Boolean(item.recipient_missing)}>
          {item.kind === "email" ? "Xem trước email" : item.kind === "form" ? "Xem trước bản dự phòng" : "Xem trước đơn"}
        </button>
      )}
    </form>
    {result && <DraftPreview item={item} values={values} result={result} onEdit={() => setResult(null)} onStatus={onStatus}
                             sessionId={sessionId} />}
  </>;
}

// Memoised (web goal 10): re-renders only when its props change.
export const RequestCard = memo(function RequestCard({ action, ctx }: CardProps<"student_request_form">) {
  const [choices, setChoices] = useState<Template[] | null>(null);
  const [chosen, setChosen] = useState<Template | null>(null);
  const [status, setStatus] = useState("");
  useEffect(() => {
    loadTemplates().then(list => {
      const found = list.filter(item => !action.template_id || item.id === action.template_id);
      setChoices(found);
      if (found.length === 1) setChosen(found[0]);
      if (!found.length) setStatus("Mẫu này tạm thời chưa dùng được vì bảng thủ tục của Ban Đào tạo thiếu thông tin cần thiết.");
    }).catch(error => { setChoices([]); setStatus((error as Error).message); });
  }, [action.template_id]);
  return (
    <section className="chat-request-card">
      {choices && choices.length > 1 && (
        <div className="chat-request-choices">
          {choices.map(item => (
            <button key={item.id} type="button" className="chat-action" aria-pressed={chosen?.id === item.id}
                    onClick={() => { setChosen(item); setStatus(""); }}>{item.title}</button>
          ))}
        </div>
      )}
      {chosen && <TemplateForm key={chosen.id} item={chosen} onStatus={setStatus} sessionId={ctx.sessionId} />}
      <p className={busyClass("chat-request-status", choices === null ? "Đang tải mẫu đơn…" : status)} role="status">{choices === null ? "Đang tải mẫu đơn…" : status}</p>
    </section>
  );
});
