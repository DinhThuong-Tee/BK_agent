// «Bộ nhớ» (docs/memory.md; app/core/memory/routes.py): what BK-Agent remembered across conversations (USER.md /
// MEMORY.md on this machine), each project's own notes (read only in that project's chats), the switch, and the
// changes a background review proposes. Each change saves at once.
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { busyClass } from "../layout/shimmer";

type Target = "user" | "memory";
interface Store { entries: string[]; usage: string; limit: number }
interface ProjectStore extends Store { id: string; name: string }
interface Pending { id: string; target: string; operation: { action: string; content?: string; old_text?: string }; matched_entry: string | null }
export interface MemoryState {
  enabled: boolean; review_every: number; stores: Record<Target, Store>; projects?: ProjectStore[]; pending: Pending[];
}

const TITLES: Record<Target, [string, string]> = {
  user: ["Về bạn", "Điều BK-Agent biết về bạn: tên gọi, khóa, ngành, mục tiêu, cách bạn muốn được trả lời."],
  memory: ["Ghi chú của BK-Agent", "Việc bạn đã làm, điều bạn quan tâm và quy ước lâu dài, theo chủ đề."],
};
const PROJECT_NOTE = "Chỉ dùng khi chat trong dự án này; cuộc trò chuyện khác không đọc.";
/** A long store shows only its newest entries until «Xem tất cả». */
const SHOWN = 6;

/** One store: its entries with «Xóa», and a box to add one. ``save`` sends the whole new list. */
function StoreCard({ title, note, store, enabled, save }: {
  title: string; note: string; store: Store; enabled: boolean; save: (entries: string[], done: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState("");
  const [all, setAll] = useState(false);
  const hidden = all ? 0 : Math.max(0, store.entries.length - SHOWN);
  const add = () => {
    const text = draft.trim();
    if (text) void save([...store.entries, text], "Đã thêm vào bộ nhớ.").then(() => setDraft(""));
  };
  return (
    <div className="memory-store">
      <h3>{title} <small className="personal-count">{store.usage}</small></h3>
      <p className="model-small">{note}</p>
      {store.entries.length === 0 ? <p className="model-small">Chưa có gì.</p> : (
        <ul aria-label={title}>
          {store.entries.slice(hidden).map(entry => (
            <li key={entry}>
              <span>{entry}</span>
              <button type="button" className="mbtn ghost" aria-label={`Xóa: ${entry}`}
                      onClick={() => void save(store.entries.filter(item => item !== entry), "Đã xóa.")}>Xóa</button>
            </li>
          ))}
        </ul>
      )}
      {(hidden > 0 || all) && store.entries.length > SHOWN && (
        <button type="button" className="memory-more" aria-expanded={all} onClick={() => setAll(value => !value)}>
          {all ? "Thu gọn" : `Xem tất cả ${store.entries.length} mục`}
        </button>
      )}
      <div className="memory-add">
        <input value={draft} aria-label={`Thêm vào ${title}`} placeholder="Thêm một điều cần nhớ"
               maxLength={store.limit} disabled={!enabled}
               onChange={event => setDraft(event.target.value)}
               onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); add(); } }} />
        <button type="button" className="mbtn" disabled={!enabled || !draft.trim()} onClick={add}>Thêm</button>
      </div>
    </div>
  );
}

const isState = (value: unknown): value is MemoryState =>
  typeof value === "object" && value !== null && "stores" in value && "pending" in value;

export function MemorySection() {
  const [state, setState] = useState<MemoryState | null>(null);
  const [message, setMessage] = useState("");

  const take = (value: unknown) => { if (isState(value)) setState(value); };
  useEffect(() => { api<MemoryState>("/v1/memory").then(take).catch((error: Error) => setMessage(error.message)); }, []);

  const send = async (path: string, method: string, body: unknown, done = "") => {
    setMessage("");
    try {
      take(await api<MemoryState>(path, { method, body: JSON.stringify(body) }));
      setMessage(done);
    } catch (error) {
      setMessage((error as Error).message);
    }
  };
  if (state === null) return message ? <p className={busyClass("model-small", message)}>{message}</p> : null;

  const saveTo = (path: string) => (entries: string[], done: string) => send(path, "PUT", { entries }, done);

  return (
    <section className="model-card" aria-labelledby="memory-title">
      <h2 id="memory-title">Bộ nhớ</h2>
      <p className="model-small">BK-Agent tự ghi lại điều bền vững bạn kể (tên, khóa, mục tiêu…) và dùng từ cuộc trò chuyện
        sau. Mọi điều đã ghi đều hiện ở đây để bạn sửa hoặc xóa. Chỉ lưu trên máy này; không lưu mật khẩu hay mã OTP.</p>
      <label className="model-check">
        <input type="checkbox" checked={state.enabled}
               onChange={event => void send("/v1/memory/settings", "PUT",
                 { enabled: event.target.checked, review_every: state.review_every })} />
        <span>Bật bộ nhớ<small>Tắt thì BK-Agent không đọc và không ghi bộ nhớ.</small></span>
      </label>
      <label className="model-check">
        <input type="checkbox" checked={state.review_every > 0} disabled={!state.enabled}
               onChange={event => void send("/v1/memory/settings", "PUT",
                 { enabled: state.enabled, review_every: event.target.checked ? 1 : 0 })} />
        <span>Tự ghi điểm chính sau mỗi tin nhắn<small>Chạy nền: thêm điều đáng nhớ theo chủ đề; sửa hay xóa thì chờ bạn duyệt ở dưới.</small></span>
      </label>

      {state.pending.length > 0 && (
        <div className="memory-pending">
          <h3>Chờ bạn duyệt</h3>
          <ul>
            {state.pending.map(item => (
              <li key={item.id}>
                <span>{item.operation.action === "remove" ? "Xóa" : "Sửa"}: «{item.matched_entry ?? item.operation.old_text}»
                  {item.operation.action === "patch" && <> → «{item.operation.content}»</>}</span>
                <button type="button" className="mbtn primary" onClick={() => void send(`/v1/memory/pending/${item.id}`, "POST", { approve: true }, "Đã áp dụng.")}>Áp dụng</button>
                <button type="button" className="mbtn" onClick={() => void send(`/v1/memory/pending/${item.id}`, "POST", { approve: false }, "Đã bỏ đề xuất.")}>Bỏ</button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {(Object.keys(TITLES) as Target[]).map(target => (
        <StoreCard key={target} title={TITLES[target][0]} note={TITLES[target][1]} store={state.stores[target]}
                   enabled={state.enabled} save={saveTo(`/v1/memory/${target}`)} />
      ))}
      {(state.projects ?? []).map(project => (
        <StoreCard key={project.id} title={`Dự án «${project.name}»`} note={PROJECT_NOTE} store={project}
                   enabled={state.enabled} save={saveTo(`/v1/memory/project/${encodeURIComponent(project.id)}`)} />
      ))}
      {message && <p role="status" className={busyClass("model-small", message)}>{message}</p>}
    </section>
  );
}
