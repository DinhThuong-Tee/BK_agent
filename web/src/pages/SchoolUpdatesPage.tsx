// Cài đặt → Văn bản mới (docs/school_updates_plan.md): what the school published, and the documents the student adds to
// their own regulations on this computer. Nothing is added without a click; titles and text from the web go through visible().
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";
import { visible } from "../cards/ChangedLines";
import { EmptyState, Skeleton } from "../layout/EmptyState";
import { askConfirm } from "../layout/popup";
import { OcrToolCard } from "../setup/OcrTool";
import { Icons } from "../layout/icons";
import { Shell } from "../layout/Shell";
import { AddedReader, type Added } from "./AddedReader";
import { busyClass } from "../layout/shimmer";

type Updates = components["schemas"]["SchoolUpdates"];
type Preview = components["schemas"]["SchoolPreview"];

const PATH = "/v1/school-updates";
const SHOWN = 30;
const MINE_SHOWN = 5;
const icon = (path: string) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path} /></svg>
);
const PLUS = "M12 5v14M5 12h14";
const EYE = "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z";
const OPEN = "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5";
const UNCHECKED = "Văn bản bạn thêm chưa được đối chiếu. Bản quét được đọc bằng OCR nên số và bảng có thể sai; nếu máy chưa có công cụ đọc ảnh thì ảnh trang được gửi tới model OCR bạn đã cài.";
const day = (date: string) => date ? date.split("-").reverse().join("/") : "chưa rõ ngày";
const plain = (text: string) => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");

function PreviewCard({ preview, onAdd, onClose }: { preview: Preview; onAdd: (chosen: string[]) => void; onClose: () => void }) {
  const [chosen, setChosen] = useState<string[]>(preview.chosen);
  const toggle = (url: string) => setChosen(now => now.includes(url) ? now.filter(one => one !== url) : [...now, url]);
  // «Xem» is often pressed far down the list, and the preview is above it.
  const card = useRef<HTMLElement>(null);
  useEffect(() => { card.current?.scrollIntoView?.({ block: "start" }); }, []);
  return (
    <section ref={card} className="model-card school-preview" aria-labelledby="school-preview">
      <h2 id="school-preview">{visible(preview.title)}</h2>
      <p className="model-small">{day(preview.date)} · <a className="mbtn school-original" href={preview.url} target="_blank" rel="noreferrer">{icon(OPEN)}Mở bản gốc</a></p>
      {preview.is_pdf ? <p className="model-small">Đây là một tệp: app đọc chữ khi bạn thêm vào kho.</p>
        : <pre className="school-text">{visible(preview.text) || "Trang này chỉ có tệp đính kèm."}</pre>}
      {preview.attachments.length > 0 && (
        <fieldset className="school-files">
          <legend>Tệp đính kèm sẽ đọc cùng bài (bỏ tích tệp bạn không cần)</legend>
          {preview.attachments.map(file => (
            <label key={file.url}>
              <input type="checkbox" checked={chosen.includes(file.url)} onChange={() => toggle(file.url)} />
              <span>{visible(file.name)} · <a href={file.url} target="_blank" rel="noreferrer">mở</a></span>
            </label>
          ))}
        </fieldset>
      )}
      <p className="model-small">{UNCHECKED}</p>
      <div className="files-actions">
        <button type="button" className="mbtn primary" onClick={() => onAdd(chosen)}>{preview.added ? "Cập nhật trong kho" : "Thêm vào kho của tôi"}</button>
        <button type="button" className="mbtn ghost" onClick={onClose}>Đóng</button>
      </div>
    </section>
  );
}

/** One button per source of ``of``, with how many it has; nothing when there is only one. */
function Sources({ label, of, chosen, onChoose }: { label: string; of: string[]; chosen: string; onChoose: (name: string) => void }) {
  const names = [...new Set(of)];
  if (names.length < 2) return null;
  return (
    <div className="school-sources" role="group" aria-label={label}>
      {["", ...names].map(name => (
        <button key={name} type="button" className="mbtn" aria-pressed={chosen === name} onClick={() => onChoose(name)}>
          {name || "Tất cả"} <span>{of.filter(one => !name || one === name).length}</span>
        </button>
      ))}
    </div>
  );
}

/** The heading of a list with its magnifier: the title search and the sources (``form``) show only after a click on it.
 *  Closing clears them (``onClear``), so that nothing hidden shortens the list. */
function ListHead({ id, title, find, children, note, form, onClear }: {
  id: string; title: string; find: string; children?: ReactNode; note?: ReactNode; form: ReactNode; onClear: () => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) box.current?.querySelector("input")?.focus(); }, [open]);
  return (
    <>
      <div className="school-head">
        <h2 id={id}>{title}</h2>
        <div className="files-actions">
          <button type="button" className="mbtn icon" aria-label={find} title={find} aria-expanded={open}
                  onClick={() => { if (open) onClear(); setOpen(!open); }}>{Icons.search}</button>
          {children}
        </div>
      </div>
      {note}
      {open && <div ref={box}>{form}</div>}
    </>
  );
}

export function SchoolUpdatesPage() {
  const [state, setState] = useState<Updates | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [address, setAddress] = useState("");
  const [filter, setFilter] = useState("");
  const [source, setSource] = useState(""); // "" is every source
  const [mineFilter, setMineFilter] = useState("");
  const [mineSource, setMineSource] = useState("");
  const [all, setAll] = useState(false);
  const [allMine, setAllMine] = useState(false);
  const [reading, setReading] = useState<Added | null>(null);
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

  // An added document keeps no source of its own: it is the one of the list that names it, else «Khác».
  const listed = new Map((state?.items ?? []).filter(item => item.id).map(item => [item.id, item.source]));
  const sourceOf = (id: string) => listed.get(id) ?? "Khác";
  // A source whose last document was removed no longer filters anything.
  const mineChosen = (state?.added ?? []).some(document => sourceOf(document.id) === mineSource) ? mineSource : "";
  const mine = (state?.added ?? []).filter(document => (!mineChosen || sourceOf(document.id) === mineChosen)
    && plain(document.title).includes(plain(mineFilter.trim())));
  const found = (state?.items ?? []).filter(item => (!source || item.source === source) && plain(item.title).includes(plain(filter.trim())));
  const queued = new Set((state?.jobs ?? []).filter(job => job.state !== "failed").map(job => job.url));
  const addable = found.filter(item => item.status === "" && !queued.has(item.url));
  const waiting = state?.jobs.filter(job => job.state === "waiting").length ?? 0;
  const failed = state?.jobs.filter(job => job.state === "failed") ?? [];
  // Between two documents every job waits for a few seconds: the next one is shown then, so the card is never empty.
  const next = state?.jobs.some(job => job.state === "reading") ? undefined : state?.jobs.find(job => job.state === "waiting");
  const current = state?.jobs.find(job => job.state === "reading") ?? next;
  // No list of attachments: the app reads every file of the page.
  const addOne = (item: { url: string; title: string }) => send("/add", { url: item.url, title: item.title });
  const unseen = addable.filter(item => item.new); // appeared at the last check
  // Added before the app read every attached file; a document in the queue is being read again already.
  const old = (state?.added ?? []).filter(document => document.old && !queued.has(document.url));
  const readFiles = async () => {
    if (!await askConfirm(`Đọc lại ${old.length} bài đã có trong kho để thêm tệp đính kèm (PDF, Word, Excel, PowerPoint)? App đọc lần lượt từng bài, có thể rất lâu; đóng app giữa chừng thì lần sau bấm lại để đọc tiếp. ${UNCHECKED}`,
      { title: "Đọc tệp đính kèm", confirmLabel: "Đọc" })) return;
    void run("Đang thêm…", async () => { for (const document of old) await addOne(document); });
  };
  const addMany = async (list: typeof addable, what: string, title: string) => {
    if (!await askConfirm(`Thêm ${list.length} ${what} vào kho của bạn, kèm mọi tệp đính kèm? App đọc lần lượt từng bài, có thể lâu. ${UNCHECKED}`,
      { title, confirmLabel: "Thêm" })) return;
    void run("Đang thêm…", async () => { for (const item of list) await addOne(item); });
  };
  return (
    <Shell active="/settings/school" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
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
            <section className="model-card school-jobs" aria-labelledby="school-jobs">
              <header>
                <div>
                  <h2 id="school-jobs">{working ? "Đang thêm vào kho" : "Chưa thêm được"}</h2>
                  {waiting > 0 && <p className="model-small">Còn {waiting} bài đang chờ.</p>}
                </div>
                {waiting > 0 && <button type="button" className="mbtn" onClick={() => void run("", () => send("/stop", {}))}>Dừng</button>}
              </header>
              {current && (
                <div className="school-current">
                  <strong>{visible(current.title)}</strong>
                  <small className={busyClass("", current.message)}>{current === next ? "Bài tiếp theo, app nghỉ vài giây rồi đọc…" : visible(current.message)}</small>
                </div>
              )}
              {failed.length > 0 && (
                <details className="school-failed" open={!working}>
                  <summary>{failed.length} bài không thêm được</summary>
                  <ul>{failed.map(job => (
                    <li key={job.url}>
                      <div><strong>{visible(job.title)}</strong><small>{visible(job.message)}</small></div>
                      <button type="button" className="mbtn ghost" aria-label={`Xem: ${job.title}`} disabled={busy !== ""} onClick={() => look(job.url)}>Xem</button>
                      <button type="button" className="mbtn ghost" aria-label={`Bỏ qua: ${job.title}`} onClick={() => void run("", () => send("/dismiss", { url: job.url }))}>Bỏ qua</button>
                    </li>
                  ))}</ul>
                  {failed.length > 1 && <button type="button" className="mbtn" onClick={() => void run("", async () => { for (const job of failed) await send("/dismiss", { url: job.url }); })}>Bỏ qua tất cả</button>}
                </details>
              )}
            </section>
          )}

          {state && state.dropped.length > 0 && (
            <p className="model-small" role="status">Quy chế đi kèm app nay đã có, nên bản bạn tự thêm được gỡ: {state.dropped.map(visible).join("; ")}.</p>
          )}

          {state && state.added.length > 0 && (
            <section className="model-card school-mine" aria-labelledby="school-added">
              <ListHead id="school-added" title="Trong kho của tôi" find="Tìm và lọc trong kho" onClear={() => { setMineFilter(""); setMineSource(""); }} form={<>
                <div className="school-address">
                  <input type="search" value={mineFilter} onChange={event => setMineFilter(event.target.value)} aria-label="Lọc trong kho theo tiêu đề" placeholder="Lọc theo tiêu đề" />
                </div>
                <Sources label="Lọc trong kho theo nguồn" of={state.added.map(document => sourceOf(document.id))} chosen={mineChosen} onChoose={setMineSource} />
              </>}>
                {old.length > 0 && <button type="button" className="mbtn" disabled={busy !== ""} onClick={() => void readFiles()}>Đọc tệp đính kèm ({old.length})</button>}
              </ListHead>
              {mine.length === 0 && <EmptyState>Không có văn bản nào khớp.</EmptyState>}
              <ul className="files-list">{(allMine ? mine : mine.slice(0, MINE_SHOWN)).map(document => (
                <li key={document.id}>
                  <button type="button" className="school-open" onClick={() => setReading(document)}>
                    <strong>{visible(document.title)}</strong>
                    <small>Đăng {day(document.date ?? "")} · thêm {day(document.added ?? "")} · chưa đối chiếu{document.attachments.length > 0 && ` · ${document.attachments.length} tệp đính kèm`}{document.unread.length > 0 && ` · ${document.unread.length} tệp chưa đọc được`}{document.scanned && " · đọc từ ảnh"}</small>
                  </button>
                  <div className="files-actions">
                    <a className="mbtn" href={document.url} target="_blank" rel="noreferrer">Bản gốc</a>
                    <button type="button" className="mbtn" aria-label={`Xóa: ${document.title}`} onClick={() => void remove(document.id, document.title)}>Xóa</button>
                  </div>
                </li>
              ))}</ul>
              {!allMine && mine.length > MINE_SHOWN && <button type="button" className="mbtn ghost" onClick={() => setAllMine(true)}>Hiện cả {mine.length} văn bản</button>}
            </section>
          )}

          {reading && <AddedReader key={reading.id} added={reading} onClose={() => setReading(null)} />}

          <section className="model-card school-list" aria-labelledby="school-list">
            <ListHead id="school-list" title="Trường mới đăng" find="Tìm và lọc bài mới đăng" onClear={() => { setFilter(""); setSource(""); }} form={<>
              <div className="school-address">
                <input type="search" value={filter} onChange={event => setFilter(event.target.value)} aria-label="Lọc theo tiêu đề" placeholder="Lọc theo tiêu đề" />
              </div>
              <Sources label="Lọc theo nguồn" of={(state?.items ?? []).map(item => item.source)} chosen={source} onChoose={setSource} />
            </>} note={
              <div className="school-bar">
                <label className="school-auto">
                  <input type="checkbox" checked={state?.auto ?? true} disabled={!state}
                    onChange={event => void run("", () => send("/settings", { auto: event.target.checked }, "PUT"))} />
                  <span>Tự kiểm tra danh sách mỗi ngày</span>
                </label>
                {state?.checked_at && <span className="model-small">Lần kiểm tra gần nhất: {new Date(state.checked_at * 1000).toLocaleString("vi-VN")}</span>}
              </div>
            }>
              <button type="button" className="mbtn" disabled={busy !== ""} onClick={() => void run("Đang xem trang của Trường…", () => send("/check", {}))}>Kiểm tra ngay</button>
              {addable.length > 0 && (
                <button type="button" className={unseen.length > 0 ? "mbtn" : "mbtn primary"} disabled={busy !== ""}
                  onClick={() => void addMany(addable, "mục đang liệt kê", "Thêm tất cả")}>{icon(PLUS)}Thêm tất cả ({addable.length})</button>
              )}
              {unseen.length > 0 && (
                <button type="button" className="mbtn primary" disabled={busy !== ""}
                  onClick={() => void addMany(unseen, "bài mới", "Thêm bài mới")}>{icon(PLUS)}Thêm bài mới ({unseen.length})</button>
              )}
            </ListHead>
            {state?.errors.map(line => <p key={line} className="model-small model-error">{visible(line)}</p>)}
            {!state ? <Skeleton text="Đang tải danh sách…" /> : found.length === 0 ? <EmptyState>{state.items.length ? "Không có mục nào khớp." : "Chưa có danh sách. Bấm «Kiểm tra ngay»."}</EmptyState>
              : <ul className="files-list">{(all ? found : found.slice(0, SHOWN)).map(item => (
                <li key={item.url}>
                  <div>
                    <strong>{visible(item.title)}</strong>
                    <small>{day(item.date)} · {item.source}{item.new && " · Mới"}</small>
                  </div>
                  {item.status === "official" ? <span className="model-pill">Đã có trong quy chế</span>
                    : <div className="files-actions">
                      {item.status === "added" && <span className="model-pill">Đã thêm</span>}
                      {item.status === "" && (queued.has(item.url) ? <span className="model-pill">Đang chờ thêm</span>
                        : <button type="button" className="mbtn school-add" aria-label={`Thêm: ${item.title}`} disabled={busy !== ""}
                          onClick={() => void run("Đang thêm…", () => addOne(item))}>{icon(PLUS)}Thêm</button>)}
                      <button type="button" className="mbtn ghost" aria-label={`Xem: ${item.title}`} disabled={busy !== ""} onClick={() => look(item.url)}>{icon(EYE)}Xem</button>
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
