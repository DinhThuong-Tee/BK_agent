// Add an OAuth client from the app instead of copying a file into data/ (app/core/oauth/clients.py checks it and
// stores it encrypted). Google Calendar and Gmail: the JSON file from Google Cloud Console.
import { useState, type ReactNode } from "react";
import { api, json } from "../api/client";
import { busyClass } from "../layout/shimmer";

const ORIGIN = "http://127.0.0.1:8000";
export const REDIRECT = {
  google: `${ORIGIN}/v1/google/callback`,
  gmail: `${ORIGIN}/v1/student-requests/mail/gmail/callback`,
};
const MAX_BYTES = 100_000;
type Saved = { configured: boolean; message?: string };

function fileText(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(file, "utf-8");
  });
}

/** The parsed JSON of a chosen client file, or a Vietnamese error. */
export async function readClientFile(file: File): Promise<unknown> {
  if (file.size > MAX_BYTES) throw new Error("Tệp quá lớn so với một tệp OAuth client.");
  try {
    return JSON.parse(await fileText(file));
  } catch {
    throw new Error("Tệp này không phải JSON. Hãy chọn tệp tải về bằng nút Download JSON.");
  }
}

export function ClientFileUpload({ endpoint, onSaved }: { endpoint: string; onSaved?: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const choose = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await api<Saved>(endpoint, json({ config: await readClientFile(file) }));
      const done = result.message ?? "Đã lưu cấu hình.";
      setMessage(done);
      onSaved?.(done);
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="client-setup">
      <label className={`mbtn primary client-file${busy ? " busy" : ""}`}>
        {busy ? <span className="shimmer">Đang kiểm tra…</span> : "Chọn tệp JSON…"}
        <input type="file" accept=".json,application/json" disabled={busy} aria-label="Chọn tệp JSON của OAuth client"
               style={{ position: "absolute", width: 1, height: 1, opacity: 0 }}
               onChange={event => { void choose(event.target.files?.[0]); event.target.value = ""; }} />
      </label>
      {message && <p className={busyClass("client-setup-status", message)} role="status">{message}</p>}
    </div>
  );
}

/** A redirect URI to paste into the provider's console, with a copy button. */
function CopyUri({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch { /* clipboard unavailable: the text stays selectable */ }
  };
  return (
    <div className="setup-uri">
      <code>{value}</code>
      <button type="button" className="mbtn" onClick={() => void copy()}>{copied ? "Đã chép" : "Sao chép"}</button>
    </div>
  );
}

function Step({ n, children }: { n: number; children: ReactNode }) {
  return <li className="setup-step"><span className="setup-step-n" aria-hidden="true">{n}</span><div>{children}</div></li>;
}

/** Shown on the connections page when the Gmail row is not set up yet. */
export function MailSetup({ onSaved, onClose }: { onSaved: (message: string) => void; onClose: () => void }) {
  return (
    <section className="connection-setup" aria-label="Thiết lập Gmail">
      <header className="connection-setup-head">
        <div>
          <h2>Thiết lập Gmail</h2>
          <p>Chỉ cần làm một lần. Thông tin được lưu mã hóa trên máy này.</p>
        </div>
        <button type="button" className="mbtn ghost" onClick={onClose}>Đóng</button>
      </header>
      <ol className="setup-steps">
        <Step n={1}>Mở <a href="https://console.cloud.google.com/" target="_blank" rel="noopener noreferrer">Google Cloud Console</a>, bật <b>Gmail API</b> và cấu hình màn hình đồng ý. Trong Google Auth Platform → <b>Audience</b> → <b>Test users</b>, thêm email Gmail bạn sẽ kết nối, kể cả khi bạn là chủ dự án; thiếu bước này Google báo lỗi <i>403 access_denied</i>.</Step>
        <Step n={2}>Tạo OAuth client loại <b>Web application</b> với Authorized redirect URI:<CopyUri value={REDIRECT.gmail} /></Step>
        <Step n={3}>Bấm <b>Download JSON</b> rồi chọn tệp đó. Ứng dụng kiểm tra tệp và lưu mã hóa trên máy.
          <ClientFileUpload endpoint="/v1/student-requests/mail/gmail/client" onSaved={onSaved} /></Step>
      </ol>
    </section>
  );
}
