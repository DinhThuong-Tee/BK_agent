// Forms and emails (student-requests skill) and sending them through the student's own mailbox.
// The server rebuilds recipient, subject and body itself; the client only sends the template ID and field values.
import { api, json } from "./client";

export type Link = { title: string; url: string; note?: string };
export type Template = {
  id: string; title: string; kind: "email" | "form" | "in_person" | "guide" | string;
  procedure?: string; procedure_note?: string; notice?: string; form_url?: string;
  recipient_name?: string; recipient_email?: string; recipient_missing?: boolean; submit_at?: string;
  fields: { name: string; label: string; required: boolean; multiline?: boolean }[];
  links?: { label: string; url: string }[]; see_also?: Link[]; source?: { title: string; url: string };
};
export type Draft = {
  kind: string; body: string; subject?: string; to?: string; recipient_name?: string; notice?: string; form_url?: string;
  submit_at?: string; procedure_note?: string;
};
export type MailProvider = { id: string; label: string; configured: boolean; connected: boolean; account: string; school_account?: boolean };
export type MailStatus = { enabled: boolean; providers: MailProvider[]; limits: { max_files: number; max_total_bytes: number } };
export type MailAttachment = { name: string; content_type: string; data: string; size: number };
export type MailPlan = {
  plan_id: string; nonce: string; from: string; provider: string; to: string; subject: string; body: string;
  attachments: { name: string; size: number }[]; summary: string; expires_in: number; warning?: string;
};
export type MailReceipt = { sent_at: string; from: string; to: string };

export const templates = () => api<{ templates: Template[] }>("/v1/student-requests").then(data => data.templates);
export const draft = (templateId: string, fields: Record<string, string>) =>
  api<Draft>("/v1/student-requests/draft", json({ template_id: templateId, fields }));

const MAIL = "/v1/student-requests/mail";
export const mailStatus = () => api<MailStatus>(`${MAIL}/status`);
export const mailConnect = (provider: string) => api<{ url: string; handoff?: string }>(`${MAIL}/${encodeURIComponent(provider)}/connect`, json({}));
export const mailDisconnect = (provider: string) => api(`${MAIL}/${encodeURIComponent(provider)}/disconnect`, json({}));
export const mailPrepare = (templateId: string, fields: Record<string, string>, provider: string, attachments: MailAttachment[]) =>
  api<MailPlan>(`${MAIL}/prepare`, json({ template_id: templateId, fields, provider,
    attachments: attachments.map(({ name, content_type, data }) => ({ name, content_type, data })) }));
/** A free message (compose_message, plan 5h): what the student reviewed on the card; one school address, no files. */
export type MailMessage = { to: string; subject: string; body: string };
export const mailPrepareMessage = (message: MailMessage, provider: string) =>
  api<MailPlan>(`${MAIL}/prepare-message`, json({ to: message.to, subject: message.subject, body: message.body, provider }));
/** The only call that sends an email; it runs after the student pressed "Xác nhận gửi" on the reviewed plan. */
export const mailConfirm = (plan: MailPlan, sessionId?: string) => api<MailReceipt>("/v1/student-requests/mail/confirm",
  json({ plan_id: plan.plan_id, nonce: plan.nonce, ...(sessionId ? { session_id: sessionId } : {}) }));

/** Phone photos are large: shrink JPEG/PNG over 600 kB to a 1600 px JPEG on this computer before upload. */
export async function mailAttachment(file: File): Promise<MailAttachment> {
  let blob: Blob = file;
  let type = file.type;
  let name = file.name;
  if (/^image\/(jpeg|png)$/.test(type) && file.size > 600_000) {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    blob = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(result => (result ? resolve(result) : reject(new Error("Không thu nhỏ được ảnh."))), "image/jpeg", 0.85));
    type = "image/jpeg";
    name = name.replace(/\.[^.]+$/, "") + ".jpg";
  }
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Error("Không đọc được tệp đính kèm."));
    reader.readAsDataURL(blob);
  });
  return { name, content_type: type, data, size: blob.size };
}

/** mailto: with spaces as %20: URLSearchParams writes "+", which mail apps show literally (plan item W7). */
export function mailtoHref(to: string, subject: string, body: string): string {
  return `mailto:${to}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
