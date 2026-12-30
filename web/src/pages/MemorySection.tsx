// «Bộ nhớ» (docs/memory.md; app/core/memory/routes.py): what BK-Agent remembered across conversations (USER.md /
// MEMORY.md on this machine), each project's own notes (read only in that project's chats), the switch, and the
// changes a background review proposes, the skills' lessons (self-improvement), the Dream Diary with «Mơ ngay», and
// the latest guardrail blocks. Each change saves at once.
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Fold } from "../layout/Fold";
import { busyClass } from "../layout/shimmer";

type Target = "user" | "memory";
interface Store { entries: string[]; usage: string; limit: number }
interface ProjectStore extends Store { id: string; name: string }
interface Pending { id: string; target: string; operation: { action: string; content?: string; old_text?: string }; matched_entry: string | null }
interface SkillLessons { skill: string; name: string; entries: string[]; usage: string }
interface SkillPending { id: string; skill: string; name: string; operation: { action: string; content?: string; old_text?: string }; matched_entry: string | null }
interface Dreams { last_run_at: number | null; last_outcome: string | null; diary: string }
interface GuardEvent { at: number; kind: string; categories: string[] }
export interface MemoryState {
  enabled: boolean; review_every: number; stores: Record<Target, Store>; projects?: ProjectStore[]; pending: Pending[];
  skill_learning?: boolean; dreaming?: boolean;
  skills?: { lessons: SkillLessons[]; pending: SkillPending[] };
  dreams?: Dreams; guardrails?: GuardEvent[];
}

const SKILL_LIMIT = 240;
const GUARD_KINDS: Record<string, string> = {
  request: "Yêu cầu bị từ chối", answer: "Câu trả lời đã lọc",
};
/** ``untrusted:<tool>``: a tool read text that tried to give the model orders. */
const guardKind = (kind: string) => GUARD_KINDS[kind] ?? (kind.startsWith("untrusted:") ? "Dữ liệu đọc vào có chèn lệnh" : kind);
const GUARD_CATEGORIES: Record<string, string> = {
  weapons: "vũ khí, chất nổ", drugs: "ma túy", malware: "mã độc", poison: "chất độc", account_takeover: "chiếm tài khoản",
  self_harm: "tự hại (đã gợi ý nơi hỗ trợ)", system_prompt: "lộ system prompt", api_key: "khóa API", oauth_token: "token đăng nhập",
  jwt: "token", bot_token: "token bot", private_key: "khóa riêng",
};
const when = (seconds: number) => new Date(seconds * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

const TITLES: Record<Target, [string, string]> = {
  user: ["Về bạn", "Điều BK-Agent biết về bạn: tên gọi, khóa, ngành, mục tiêu, cách bạn muốn được trả lời."],
  memory: ["Ghi chú của BK-Agent", "Việc bạn đã làm, điều bạn quan tâm và quy ước lâu dài, theo chủ đề."],
};
const PROJECT_NOTE = "Chỉ dùng khi chat trong dự án này; cuộc trò chuyện khác không đọc.";
/** A long store shows only its newest entries until «Xem tất cả». */
const SHOWN = 6;

/** One store: its entries, the newest on top (the file keeps them oldest first), with «Xóa», and a box to add one. ``save`` sends the whole new list.
 *  ``inside``: already in an opened part, so shown whole. */
function StoreCard({ title, note, store, enabled, save, inside }: {
  inside?: boolean; title: string; note: string; store: Store; enabled: boolean; save: (entries: string[], done: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState("");
  const [all, setAll] = useState(false);
  const hidden = all ? 0 : Math.max(0, store.entries.length - SHOWN);
  const add = () => {
    const text = draft.trim();
    if (text) void save([...store.entries, text], "Đã thêm vào bộ nhớ.").then(() => setDraft(""));
  };
  const content = (<>
      <p className="model-small">{note}</p>
      {store.entries.length === 0 ? <p className="model-small">Chưa có gì.</p> : (
        <ul aria-label={title}>
          {store.entries.slice(hidden).reverse().map(entry => (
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
    </>);
  if (inside) return <div className="memory-store"><h3>{title} <small className="personal-count">{store.usage}</small></h3>{content}</div>;
  return <Fold level={3} title={title} className="memory-store" note={`${store.entries.length} mục · ${store.usage}`}>{content}</Fold>;
}

/** The proposals waiting for one lesson, together: they are choices, and applying one closes the others. */
function byLesson(items: SkillPending[]): SkillPending[][] {
  const groups = new Map<string, SkillPending[]>();
  for (const item of items) {
    const key = `${item.skill}\n${item.matched_entry ?? item.id}`;
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups.values()];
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
  /** «Mơ ngay»: one model call, so the line says «Đang mơ…» until it answers. */
  const dreamNow = async () => {
    setMessage("Đang mơ…");
    try {
      const result = await api<MemoryState & { dream: { status: string } }>("/v1/memory/dream", { method: "POST", body: "{}" });
      take(result);
      setMessage(result.dream.status === "empty" ? "Không có tin nhắn mới để mơ."
        : result.dream.status === "failed" ? "Chưa mơ được: model không trả lời. Lần sau sẽ đọc lại."
        : "Đã mơ xong; xem nhật ký bên dưới.");
    } catch (error) {
      setMessage((error as Error).message);
    }
  };
  if (state === null) return message ? <p className={busyClass("model-small", message)}>{message}</p> : null;

  const saveTo = (path: string) => (entries: string[], done: string) => send(path, "PUT", { entries }, done);

  const waiting = state.pending.length + (state.skills?.pending.length ?? 0);
  const lessons = (state.skills?.lessons ?? []).reduce((sum, item) => sum + item.entries.length, 0);

  return (
    <Fold title="Bộ nhớ" note={<>{state.enabled ? "Đang bật" : "Đang tắt"} · {state.stores.user.entries.length + state.stores.memory.entries.length} mục đã ghi
      {waiting > 0 && <> · <strong>{waiting} đề xuất chờ bạn duyệt</strong></>}</>}>
      <p className="model-small">BK-Agent tự ghi lại điều bền vững bạn kể (tên, khóa, mục tiêu…) và dùng từ cuộc trò chuyện
        sau. Mọi điều đã ghi đều hiện ở đây để bạn sửa hoặc xóa. Chỉ lưu trên máy này; không lưu mật khẩu hay mã OTP.</p>
      <label className="model-check">
        <input type="checkbox" checked={state.enabled}
               onChange={event => void send("/v1/memory/settings", "PUT",
                 { enabled: event.target.checked, review_every: state.review_every })} />
        <span>Bật bộ nhớ<small>Tắt thì BK-Agent không đọc và không ghi bộ nhớ.</small></span>
      </label>
      <label className="model-check">
        <input type="checkbox" checked={state.skill_learning ?? true} disabled={!state.enabled}
               onChange={event => void send("/v1/memory/settings", "PUT",
                 { enabled: state.enabled, review_every: state.review_every, skill_learning: event.target.checked })} />
        <span>Tự học cách dùng skill<small>Khi bạn sửa BK-Agent («không phải thế», «lần sau…», «từ giờ…»), nó rút ra một bài học cho skill vừa dùng.</small></span>
      </label>
      <label className="model-check">
        <input type="checkbox" checked={state.dreaming ?? true} disabled={!state.enabled}
               onChange={event => void send("/v1/memory/settings", "PUT",
                 { enabled: state.enabled, review_every: state.review_every, dreaming: event.target.checked })} />
        <span>Mơ khi rảnh (dreaming)<small>Mỗi ngày một lần, lúc bạn không chat: đọc lại các cuộc trò chuyện, gộp ghi chú trùng và thêm điểm chính bền vững.</small></span>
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
          <p className="model-small">Lượt chat có tệp đính kèm thì mọi điều muốn ghi đều chờ ở đây, vì tệp có thể do người khác viết.</p>
          <ul>
            {state.pending.map(item => (
              <li key={item.id}>
                <span>{item.operation.action === "add" ? <>Thêm: «{item.operation.content}»</>
                  : <>{item.operation.action === "remove" ? "Xóa" : "Sửa"}: «{item.matched_entry ?? item.operation.old_text}»</>}
                  {item.operation.action === "patch" && <> → «{item.operation.content}»</>}</span>
                <button type="button" className="mbtn primary" onClick={() => void send(`/v1/memory/pending/${item.id}`, "POST", { approve: true }, "Đã áp dụng.")}>Áp dụng</button>
                <button type="button" className="mbtn" onClick={() => void send(`/v1/memory/pending/${item.id}`, "POST", { approve: false }, "Đã bỏ đề xuất.")}>Bỏ</button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {(state.skills?.pending.length ?? 0) > 0 && (
        <div className="memory-pending">
          <h3>Bài học skill chờ bạn duyệt</h3>
          <ul>
            {byLesson(state.skills!.pending).map(group => group.length > 1 ? (
              <li key={group[0].id} className="memory-choices">
                <span>[{group[0].name}] Bài học: «{group[0].matched_entry}». Có {group.length} đề xuất, chọn một:</span>
                <ul aria-label={`Đề xuất cho bài học của ${group[0].name}`}>
                  {group.map(item => (
                    <li key={item.id}>
                      <span>{item.operation.action === "remove" ? "Xóa bài học này" : <>Sửa thành «{item.operation.content}»</>}</span>
                      <button type="button" className="mbtn primary" onClick={() => void send(`/v1/memory/skills/pending/${item.id}`, "POST", { approve: true }, "Đã áp dụng.")}>Áp dụng</button>
                      <button type="button" className="mbtn" onClick={() => void send(`/v1/memory/skills/pending/${item.id}`, "POST", { approve: false }, "Đã bỏ đề xuất.")}>Bỏ</button>
                    </li>
                  ))}
                </ul>
              </li>
            ) : group.map(item => (
              <li key={item.id}>
                <span>[{item.name}] {item.operation.action === "remove" ? "Xóa" : "Sửa"}: «{item.matched_entry ?? item.operation.old_text}»
                  {item.operation.action === "patch" && <> → «{item.operation.content}»</>}</span>
                <button type="button" className="mbtn primary" onClick={() => void send(`/v1/memory/skills/pending/${item.id}`, "POST", { approve: true }, "Đã áp dụng.")}>Áp dụng</button>
                <button type="button" className="mbtn" onClick={() => void send(`/v1/memory/skills/pending/${item.id}`, "POST", { approve: false }, "Đã bỏ đề xuất.")}>Bỏ</button>
              </li>
            )))}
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
      <Fold level={3} title="Bài học khi dùng skill" note={lessons ? `${lessons} bài học` : "Chưa có bài học nào"}>
        <p className="model-small">Điều BK-Agent tự rút ra về cách bạn muốn từng skill làm việc. Dùng ở mọi cuộc trò chuyện sau; xóa mục nào không đúng.</p>
        {(state.skills?.lessons.length ?? 0) === 0 ? <p className="model-small">Chưa có bài học nào.</p> : state.skills!.lessons.map(item => (
          <StoreCard inside key={item.skill} title={item.name} note={`Skill ${item.skill}`}
                     store={{ entries: item.entries, usage: item.usage, limit: SKILL_LIMIT }} enabled={state.enabled}
                     save={saveTo(`/v1/memory/skills/${encodeURIComponent(item.skill)}`)} />
        ))}
      </Fold>

      <Fold level={3} title="Nhật ký giấc mơ" note={state.dreams?.last_run_at ? `Lần gần nhất: ${when(state.dreams.last_run_at)}` : "Chưa mơ lần nào"}>
        <div className="memory-dream-now">
          <p className="model-small">Gộp hay xóa ghi chú luôn chờ bạn duyệt ở trên.</p>
          <button type="button" className="mbtn" disabled={!state.enabled || state.dreaming === false}
                  onClick={() => void dreamNow()}>Mơ ngay</button>
        </div>
        {state.dreams?.diary ? <div className="memory-diary" aria-label="Nhật ký giấc mơ">{state.dreams.diary}</div> : null}
      </Fold>

      {(state.guardrails?.length ?? 0) > 0 && (
        <Fold level={3} title="Guardrails gần đây" className="memory-guard" note={`${state.guardrails!.length} lần chặn hoặc lọc`}>
          <p className="model-small">Các lần BK-Agent chặn hoặc lọc nội dung (chỉ ghi loại, không ghi nội dung; mất khi tắt app).</p>
          <ul>
            {state.guardrails!.map(event => (
              <li key={`${event.at}-${event.kind}`}>{when(event.at)} · {guardKind(event.kind)}: {event.categories.map(item => GUARD_CATEGORIES[item] ?? item).join(", ")}</li>
            ))}
          </ul>
        </Fold>
      )}
      {message && <p role="status" className={busyClass("model-small", message)}>{message}</p>}
    </Fold>
  );
}
