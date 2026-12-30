// Cài đặt → Văn bản mới (docs/school_updates_plan.md): what the school published, and the documents the student adds to
// their own regulations on this computer. Nothing is added without a click; titles and text from the web go through visible().
import { useCallback, useEffect, useState } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";
import { visible } from "../cards/ChangedLines";
import { EmptyState, Skeleton } from "../layout/EmptyState";
import { askConfirm } from "../layout/popup";
import { SettingsTabs } from "../layout/SettingsTabs";
import { OcrToolCard } from "../setup/OcrTool";
import { Shell } from "../layout/Shell";
import { busyClass } from "../layout/shimmer";

type Updates = components["schemas"]["SchoolUpdates"];
type Preview = components["schemas"]["SchoolPreview"];

const PATH = "/v1/school-updates";
const SHOWN = 30;
const day = (date: string) => date ? date.split("-").reverse().join("/") : "chưa rõ ngày";
const plain = (text: string) => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");

function PreviewCard({ preview, onAdd, onClose }: { preview: Preview; onAdd: (chosen: string[]) => void; onClose: () => void }) {
  const [chosen, setChosen] = useState<string[]>(preview.chosen);
  const toggle = (url: string) => setChosen(now => now.includes(url) ? now.filter(one => one !== url) : [...now, url]);
  return (
    <section className="model-card school-preview" aria-labelledby="school-preview">
      <h2 id="school-preview">{visible(preview.title)}</h2>
      <p className="model-small">{day(preview.date)} · <a href={preview.url} target="_blank" rel="noreferrer">Mở bản gốc</a></p>
      {preview.is_pdf ? <p className="model-small">Tệp PDF: app đọc chữ khi bạn thêm vào kho.</p>
        : <pre className="school-text">{visible(preview.text) || "Trang này chỉ có tệp đính kèm."}</pre>}
      {preview.attachments.length > 0 && (
        <fieldset className="school-files">
          <legend>Tệp đính kèm cần đọc thêm</legend>
          {preview.attachments.map(file => (
            <label key={file.url}>
              <input type="checkbox" checked={chosen.includes(file.url)} onChange={() => toggle(file.url)} />
              <span>{visible(file.name)} · <a href={file.url} target="_blank" rel="noreferrer">mở</a></span>
            </label>
          ))}
        </fieldset>
      )}
      <p className="model-small">Văn bản bạn thêm chưa được đối chiếu. Bản quét được đọc bằng OCR nên số và bảng có thể sai; nếu máy
        chưa có công cụ đọc ảnh thì ảnh trang được gửi tới model OCR bạn đã cài.</p>
      <div className="files-actions">
        <button type="button" className="mbtn primary" onClick={() => onAdd(chosen)}>{preview.added ? "Cập nhật trong kho" : "Thêm vào kho của tôi"}</button>
        <button type="button" className="mbtn ghost" onClick={onClose}>Đóng</button>
      </div>
    </section>
  );
}

export function SchoolUpdatesPage() {
  const [state, setState] = useState<Updates | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [address, setAddress] = useState("");
  const [filter, setFilter] = useState("");
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const run = useCallback(async (label: string, work: () => Promise<void>) => {
    setBusy(label);
    setError("");
    try { await work(); } catch (cause) { setError((cause as Error).message); } finally { setBusy(""); }
  }, []);
  const send = (path: string, body: unknown, method = "POST") =>
    api<Updates>(`${PATH}${path}`, { ...json(body), method }).then(setState);
  const load = useCallback(() => api<Updates>(PATH).then(setState), []);

  useEffect(() => { void run("", load); }, [run, load]);
  const working = state?.jobs.some(job => job.state !== "failed") ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => { void load().catch(() => undefined); }, 2000);
    return () => window.clearInterval(timer);
  }, [working, load]);

  const look = (url: string) => void run("Đang tải bản xem trước…", async () => {
    setPreview(null);
    setPreview(await api<Preview>(`${PATH}/preview`, json({ url })));
  });
  const add = (chosen: string[]) => preview && void run("Đang thêm…", async () => {
    await send("/add", { url: preview.url, title: preview.title, attachments: chosen });
    setPreview(null);
  });
  const remove = async (id: string, title: string) => {
    if (!await askConfirm(`Xóa «${title}» khỏi kho của bạn? Văn bản trên trang của Trường không bị ảnh hưởng.`,
      { title: "Xóa khỏi kho", confirmLabel: "Xóa", danger: true })) return;
    void run("Đang xóa…", () => send("/remove", { id }));
  };

  const found = (state?.items ?? []).filter(item => plain(item.title).includes(plain(filter.trim())));
  return (
    <Shell active="/settings/school" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
          <SettingsTabs active="/settings/school" />
          <div className="connections-heading"><div>
            <h1>Văn bản mới</h1>
            <p>Xem văn bản, thông báo Trường mới đăng và thêm vào kho tra cứu trên máy này trong lúc chờ bản BK-Agent mới.</p>
          </div></div>
          {error && <p className="model-small model-error" role="alert">{error}</p>}
          {busy && <p className={busyClass("model-small", busy)} role="status">{busy}</p>}

          <OcrToolCard />

          <section className="model-card" aria-labelledby="school-address">
            <h2 id="school-address">Thêm bằng địa chỉ</h2>
            <form className="school-address" onSubmit={event => { event.preventDefault(); if (address.trim()) look(address.trim()); }}>
              <input type="url" value={address} onChange={event => setAddress(event.target.value)}
                aria-label="Địa chỉ văn bản trên trang của Trường" placeholder="https://….hust.edu.vn/…" />
              <button type="submit" className="mbtn" disabled={!address.trim() || busy !== ""}>Xem</button>
            </form>
          </section>

          {preview && <PreviewCard key={preview.url} preview={preview} onAdd={add} onClose={() => setPreview(null)} />}

          {state && state.jobs.length > 0 && (
            <section className="model-card" aria-label="Đang thêm">
              <ul className="files-list">{state.jobs.map(job => (
                <li key={job.url}>
                  <div>
                    <strong>{visible(job.title)}</strong>
                    <small className={job.state === "failed" ? "model-error" : busyClass("", job.message)}>{visible(job.message)}</small>
                  </div>
                  {job.state === "failed" && <button type="button" className="mbtn" onClick={() => void run("", () => send("/dismiss", { url: job.url }))}>Bỏ qua</button>}
                </li>
              ))}</ul>
            </section>
          )}

          {state && state.dropped.length > 0 && (
            <p className="model-small" role="status">Quy chế đi kèm app nay đã có, nên bản bạn tự thêm được gỡ: {state.dropped.map(visible).join("; ")}.</p>
          )}

          {state && state.added.length > 0 && (
            <section className="model-card" aria-labelledby="school-added">
              <h2 id="school-added">Trong kho của tôi</h2>
              <ul className="files-list">{state.added.map(document => (
                <li key={document.id}>
                  <div>
                    <strong>{visible(document.title)}</strong>
                    <small>Đăng {day(document.date ?? "")} · thêm {day(document.added ?? "")} · chưa đối chiếu{document.scanned && " · đọc từ ảnh"}</small>
                  </div>
                  <div className="files-actions">
                    <a className="mbtn" href={document.url} target="_blank" rel="noreferrer">Bản gốc</a>
                    <button type="button" className="mbtn" aria-label={`Xóa: ${document.title}`} onClick={() => void remove(document.id, document.title)}>Xóa</button>
                  </div>
                </li>
              ))}</ul>
            </section>
          )}

          <section className="model-card" aria-labelledby="school-list">
            <h2 id="school-list">Trường mới đăng</h2>
            <div className="school-address">
              <input type="search" value={filter} onChange={event => setFilter(event.target.value)} aria-label="Lọc theo tiêu đề" placeholder="Lọc theo tiêu đề" />
              <button type="button" className="mbtn" disabled={busy !== ""} onClick={() => void run("Đang xem trang của Trường…", () => send("/check", {}))}>Kiểm tra ngay</button>
            </div>
            <label className="school-auto">
              <input type="checkbox" checked={state?.auto ?? true} disabled={!state}
                onChange={event => void run("", () => send("/settings", { auto: event.target.checked }, "PUT"))} />
              <span>Tự kiểm tra danh sách mỗi ngày</span>
            </label>
            {state?.checked_at && <p className="model-small">Lần kiểm tra gần nhất: {new Date(state.checked_at * 1000).toLocaleString("vi-VN")}</p>}
            {state?.errors.map(line => <p key={line} className="model-small model-error">{visible(line)}</p>)}
            {!state ? <Skeleton text="Đang tải danh sách…" /> : found.length === 0 ? <EmptyState>{state.items.length ? "Không có tiêu đề nào khớp." : "Chưa có danh sách. Bấm «Kiểm tra ngay»."}</EmptyState>
              : <ul className="files-list">{(all ? found : found.slice(0, SHOWN)).map(item => (
                <li key={item.url}>
                  <div>
                    <strong>{visible(item.title)}</strong>
                    <small>{day(item.date)} · {item.source}{item.new && " · Mới"}</small>
                  </div>
                  {item.status === "official" ? <span className="model-pill">Đã có trong quy chế</span>
                    : <div className="files-actions">
                      {item.status === "added" && <span className="model-pill">Đã thêm</span>}
                      <button type="button" className="mbtn" aria-label={`Xem: ${item.title}`} disabled={busy !== ""} onClick={() => look(item.url)}>Xem</button>
                    </div>}
                </li>
              ))}</ul>}
            {!all && found.length > SHOWN && <button type="button" className="mbtn ghost" onClick={() => setAll(true)}>Hiện cả {found.length} mục</button>}
          </section>
        </div>
      </section>
    </Shell>
  );
}
