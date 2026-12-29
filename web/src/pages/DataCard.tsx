// «Dữ liệu của bạn» on the page «Ứng dụng» (app/core/backup.py): how much there is, one file to keep or take to another computer, the copies
// the app keeps before each new version, and deleting it all. Putting back and deleting happen when the app opens again.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, apiError, NETWORK } from "../api/client";
import type { components } from "../api/schema";
import { desktopApi } from "../desktop";
import { askConfirm, showToast } from "../layout/popup";
import { closing, reopened } from "./reopen";

type Data = components["schemas"]["Data"];
type Copy = components["schemas"]["Copy"];
/** What the student sees of backup.sizes(), in this order. */
const PARTS: [string, string][] = [
  ["yours", "Của bạn: trò chuyện, lịch, hồ sơ, ghi nhớ, skill"], ["backups", "Bản sao lưu"], ["ollama", "Ollama và model đã tải"],
  ["search_model", "Mô hình tìm kiếm quy chế"], ["updates", "Bộ cài và quy chế đã tải"], ["browsers", "Cửa sổ của app và trình duyệt cổng trường"],
  ["other", "Nhật ký và tệp khác"],
];
const size = (mb: number) => (mb >= 1000 ? `${(mb / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} GB`
  : `${mb.toLocaleString("vi-VN", { maximumFractionDigits: mb < 10 ? 1 : 0 })} MB`);
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const time = (text: string) => new Date(text).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

async function upload(file: File): Promise<Copy> {
  let answer: Response;
  try {
    answer = await fetch("/v1/data/upload", { method: "POST", headers: { "Content-Type": "application/zip" }, body: file });
  } catch {
    throw new Error(NETWORK);
  }
  const body = await answer.json().catch(() => undefined) as Copy & { detail?: unknown };
  if (!answer.ok) throw apiError(answer.status, body?.detail);
  return body;
}

export function DataCard() {
  const [data, setData] = useState<Data | null>(null);
  const [busy, setBusy] = useState("");
  const [trouble, setTrouble] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const load = useCallback(() => { api<Data>("/v1/data").then(setData).catch(cause => setTrouble((cause as Error).message)); }, []);
  useEffect(load, [load]);

  const tell = (text: string) => { if (text === reopened) setBusy(text); else { setBusy(""); setTrouble(text); } };
  const run = async (label: string, action: () => Promise<void>) => {
    setTrouble("");
    setBusy(label);
    try { await action(); setBusy(""); } catch (cause) { tell((cause as Error).message); }
  };
  const save = () => run("Đang xuất dữ liệu…", async () => {
    const result = await desktopApi()?.save_backup?.();
    if (result?.error) throw new Error(result.error);
    if (result?.path) showToast(`Đã lưu tệp: ${result.path}`, "success");
  });
  const restore = async (copy: Copy) => {
    if (await askConfirm(`Trò chuyện, lịch, hồ sơ, ghi nhớ và skill đang có được thay bằng bản này (${copy.files} tệp). App giữ lại một bản sao của dữ liệu hiện tại, rồi đóng và tự mở lại. `
        + "Chỉ khôi phục tệp do chính bạn xuất: tệp của người khác có thể mang theo skill lạ.",
        { title: `Khôi phục bản lúc ${time(copy.made_at)}?`, confirmLabel: "Khôi phục và mở lại", danger: true })) {
      setTrouble("");
      await closing("/v1/data/restore", { name: copy.name }, tell);
    }
  };
  const choose = (chosen: File | undefined) => {
    if (file.current) file.current.value = "";  // the same file can be chosen again
    if (!chosen) return;
    let copy: Copy | undefined;
    void run("Đang đọc tệp…", async () => { copy = await upload(chosen); }).then(() => { if (copy) void restore(copy); });
  };
  const erase = async () => {
    if (await askConfirm("Xóa mọi cuộc trò chuyện, lịch, hồ sơ, ghi nhớ, skill, key, đăng nhập và cả các bản sao lưu app đang giữ. Không lấy lại được. "
        + "Model và quy chế đã tải vẫn còn. Muốn giữ dữ liệu, hãy xuất ra tệp trước.",
        { title: "Xóa hết dữ liệu của bạn?", confirmLabel: "Xóa hết và mở lại", danger: true })) {
      setTrouble("");
      await closing("/v1/data/erase", {}, tell);
    }
  };

  if (!data) return trouble ? <p className="model-small model-error" role="alert">{trouble}</p> : null;
  if (!data.here) {
    return (
      <section className="model-card" aria-labelledby="data-title">
        <h2 id="data-title">Dữ liệu của bạn</h2>
        <p className="model-small">Nằm ngay trong thư mục mã nguồn <code>{data.folder}</code>. Xuất, khôi phục và xóa hết chỉ có ở bản đã cài.</p>
      </section>
    );
  }
  const parts = PARTS.filter(([name]) => (data.mb[name] ?? 0) >= 0.1);
  return (
    <section className="model-card app-card" aria-labelledby="data-title">
      <header><h2 id="data-title">Dữ liệu của bạn</h2><span className="model-pill">{size(Object.values(data.mb).reduce((sum, mb) => sum + mb, 0))}</span></header>
      <p className="model-small">Chỉ nằm trên máy này, ở <code>{data.folder}</code>. Cập nhật app không đụng tới.</p>
      <dl className="choice-facts app-sizes">{parts.map(([name, label]) => <div key={name}><dt>{label}</dt><dd>{size(data.mb[name])}</dd></div>)}</dl>
      <div className="app-buttons">
        {desktopApi()?.save_backup
          ? <button type="button" className="mbtn" disabled={Boolean(busy)} onClick={() => void save()}>Xuất ra tệp ZIP</button>
          : <a className="mbtn" href="/v1/data/export" download>Xuất ra tệp ZIP</a>}
        <button type="button" className="mbtn" disabled={Boolean(busy)} onClick={() => file.current?.click()}>Khôi phục từ tệp</button>
        <input ref={file} type="file" accept=".zip,application/zip" hidden aria-label="Tệp sao lưu" onChange={event => choose(event.target.files?.[0])} />
        <button type="button" className="mbtn danger" disabled={Boolean(busy)} onClick={() => void erase()}>Xóa hết dữ liệu</button>
      </div>
      <p className="model-small">Tệp xuất ra không có key và đăng nhập: Windows mã hóa chúng riêng cho máy này. Sang máy mới, bạn nhập lại.</p>
      {busy && <p className="model-small shimmer" role="status">{busy}</p>}
      {trouble && <p className="model-small model-error" role="alert">{trouble}</p>}
      {data.copies.length > 0 && (
        <div className="app-copies">
          <h3>App tự sao lưu</h3>
          <ul>{data.copies.map(copy => (
            <li key={copy.name}>
              <span>{time(copy.made_at)}<small>{copy.why ? `${capital(copy.why)}, ` : ""}{size(copy.mb)}</small></span>
              <button type="button" className="mbtn" disabled={Boolean(busy)} aria-label={`Khôi phục bản lúc ${time(copy.made_at)}`} onClick={() => void restore(copy)}>Khôi phục</button>
            </li>
          ))}</ul>
        </div>
      )}
    </section>
  );
}
