// Cài đặt model (owner, 2026-11-30; docs/model_settings.md): the ready providers, the default model, a model for each task, the list of
// models by type (LLM, OCR) with an on/off switch, «Thêm model» (a modal: type, name, model ID, base URL,
// API key) and «Nâng cao» per model (temperature, top_p, max tokens, reasoning effort, thinking, timeout). Ollama on
// this computer is the built-in default, installed at the first start. Keys are sent once and never come back
// (only "…1234").
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, json } from "../api/client";
import { OllamaSetup, type Ollama } from "../chat/ModelHint";
import { Select } from "../layout/Select";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { askConfirm } from "../layout/popup";
import { busyClass } from "../layout/shimmer";
import { ProviderList } from "../setup/Providers";

export type ModelType = "llm" | "embedding" | "ocr";
export type Options = {
  temperature?: number; top_p?: number; max_tokens?: number;
  reasoning_effort?: "low" | "medium" | "high"; thinking?: "auto" | "enabled" | "disabled"; timeout_seconds?: number;
  wait_for_quota?: boolean;
  google_calendar?: boolean; // its plan does not train on what it gets, so it may read the Google calendar
};
export type Model = {
  id: string; type: ModelType; name: string; model_id: string; base_url: string; enabled: boolean; local: boolean;
  has_key: boolean; key_hint: string | null; options: Options;
  may_train?: boolean; // its service may train on what it gets: no Google calendar until the student says so («Nâng cao»)
};
type Task = "agent" | "answer" | "ocr";
export type ModelState = {
  active: boolean; models: Model[]; default: string | null; tasks: Record<Task, string | null>;
  task_labels: Record<Task, string>; using: Record<Task, string | null>;
  ollama?: Ollama & { setup?: { phase: string }; machine?: { level: string; why: string } };
};
type Tested = { ok: boolean; message: string; models: string[]; missing?: boolean };

export const TYPES: { type: ModelType; label: string; hint: string }[] = [
  { type: "llm", label: "LLM", hint: "Trả lời và phân tích yêu cầu." },
  { type: "ocr", label: "OCR", hint: "Đọc chữ trong ảnh tải lên (model đọc được ảnh)." },
];
const TASKS: Task[] = ["agent", "answer", "ocr"];
const OLLAMA_ID = "ollama";

/** The display name ("Ollama"); the model ID is on the line under it. */
const label = (model: Model) => model.name || model.model_id;

/** The page's writes: each answers the whole new state. */
function useModels() {
  const [state, setState] = useState<ModelState | null>(null);
  const [message, setMessage] = useState("");
  const load = useCallback(async () => {
    try { setState(await api<ModelState>("/v1/models/settings")); } catch (error) { setMessage((error as Error).message); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const write = useCallback(async (path: string, body: unknown) => {
    setMessage("");
    try {
      setState(await api<ModelState>(path, json(body)));
      return true;
    } catch (error) {
      setMessage((error as Error).message);
      return false;
    }
  }, []);
  return { state, message, setMessage, load, write };
}

// --- «Thêm model» / «Sửa» --------------------------------------------------------------------------------------------

type Draft = { type: ModelType; name: string; model_id: string; base_url: string; api_key: string };
const EMPTY: Draft = { type: "llm", name: "", model_id: "", base_url: "", api_key: "" };

export function ModelDialog({ editing, onClose, onSave }: {
  editing: Model | "new" | null; onClose: () => void; onSave: (draft: Draft, editing: Model | null) => Promise<boolean>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [tested, setTested] = useState<Tested | null>(null);
  const [busy, setBusy] = useState(false);
  const saved = editing && editing !== "new" ? editing : null;

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (editing && !node.open) {
      setDraft(saved ? { type: saved.type, name: saved.name, model_id: saved.model_id, base_url: saved.base_url, api_key: "" } : EMPTY);
      setTested(null);
      node.showModal?.();
      if (!node.showModal) node.setAttribute("open", "");
    } else if (!editing && node.open) {
      node.close?.();
      node.removeAttribute("open");
    }
  }, [editing, saved]);

  const field = (key: keyof Draft) => (event: { target: { value: string } }) => setDraft(current => ({ ...current, [key]: event.target.value }));
  const test = async () => {
    setBusy(true);
    try {
      setTested(await api<Tested>("/v1/models/test", json({
        ...(saved ? { id: saved.id } : {}), base_url: draft.base_url.trim() || undefined,
        api_key: draft.api_key.trim() || undefined, model_id: draft.model_id.trim() || undefined })));
    } catch (error) {
      setTested({ ok: false, message: (error as Error).message, models: [] });
    } finally {
      setBusy(false);
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    const ok = await onSave(draft, saved);
    setBusy(false);
    if (ok) onClose();
  };
  return (
    <dialog ref={dialog} className="bk-dialog model-dialog" aria-labelledby="model-dialog-title" onClose={onClose}>
      <form onSubmit={submit}>
        <header className="bk-dialog-head">
          <h2 id="model-dialog-title">{saved ? `Sửa ${label(saved)}` : "Thêm model"}</h2>
          <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={onClose}>×</button>
        </header>
        <fieldset className="model-type-pick" disabled={Boolean(saved)}>
          <legend>Loại model</legend>
          {TYPES.map(item => (
            <label key={item.type} className="model-check">
              <input type="radio" name="model-type" value={item.type} checked={draft.type === item.type}
                     onChange={() => setDraft(current => ({ ...current, type: item.type }))} />
              <span>{item.label}<small>{item.hint}</small></span>
            </label>
          ))}
        </fieldset>
        <label className="model-field">Base URL
          <input required value={draft.base_url} onChange={field("base_url")} placeholder="https://api.openai.com/v1" autoComplete="off" />
        </label>
        <label className="model-field">API key
          <input type="password" value={draft.api_key} onChange={field("api_key")} autoComplete="off"
                 placeholder={saved?.has_key ? `Đã lưu ${saved.key_hint ?? ""}; để trống để giữ` : "Bỏ trống nếu máy chủ không cần key"} />
        </label>
        <label className="model-field">Tên model (hiển thị)
          <input value={draft.name} onChange={field("name")} placeholder="Ví dụ: DeepSeek V4.1 Flash" maxLength={80} />
        </label>
        <label className="model-field">Model ID
          <input required value={draft.model_id} onChange={field("model_id")} placeholder="Ví dụ: deepseek-v4.1-flash" autoComplete="off" />
        </label>
        {tested && (
          <p className={`model-small ${tested.ok && !tested.missing ? "" : "model-error"}`} role="status">{tested.message}</p>
        )}
        {tested?.ok && tested.models.length > 0 && (
          <div className="model-field">Chọn từ danh sách của máy chủ
            <Select label="Chọn từ danh sách của máy chủ" value={tested.models.includes(draft.model_id) ? draft.model_id : ""}
                    placeholder={`— ${tested.models.length} model —`}
                    options={tested.models.map(name => ({ value: name, label: name }))}
                    onChange={name => setDraft(current => ({ ...current, model_id: name }))} />
          </div>
        )}
        <footer className="model-dialog-actions">
          <button type="button" className="mbtn" disabled={busy || !draft.base_url.trim()} onClick={test}>Kiểm tra kết nối</button>
          <span />
          <button type="button" className="mbtn ghost" onClick={onClose}>Hủy</button>
          <button type="submit" className="mbtn primary" disabled={busy}>{saved ? "Lưu" : "Thêm model"}</button>
        </footer>
      </form>
    </dialog>
  );
}

// --- «Nâng cao» ------------------------------------------------------------------------------------------------------

const numberOrUndefined = (text: string) => (text.trim() === "" ? undefined : Number(text));

export function AdvancedOptions({ model, onSave }: { model: Model; onSave: (options: Options) => Promise<boolean> }) {
  const [form, setForm] = useState<Record<string, string>>({});
  const [waits, setWaits] = useState(false);
  const [google, setGoogle] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    const own = model.options;
    setForm({
      temperature: own.temperature?.toString() ?? "", top_p: own.top_p?.toString() ?? "",
      max_tokens: own.max_tokens?.toString() ?? "", timeout_seconds: own.timeout_seconds?.toString() ?? "",
      reasoning_effort: own.reasoning_effort ?? "", thinking: own.thinking ?? "auto",
    });
    setWaits(own.wait_for_quota ?? false);
    setGoogle(own.google_calendar ?? false);
  }, [model]);
  const set = (key: string) => (event: { target: { value: string } }) => { setSaved(false); setForm(current => ({ ...current, [key]: event.target.value })); };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const options: Options = {
      temperature: numberOrUndefined(form.temperature), top_p: numberOrUndefined(form.top_p),
      max_tokens: numberOrUndefined(form.max_tokens), timeout_seconds: numberOrUndefined(form.timeout_seconds),
      reasoning_effort: (form.reasoning_effort || undefined) as Options["reasoning_effort"],
      thinking: (form.thinking === "auto" ? undefined : form.thinking) as Options["thinking"],
      wait_for_quota: waits || undefined,
      google_calendar: google || undefined,
    };
    setSaved(await onSave(options));
  };
  return (
    <form className="model-details model-advanced" onSubmit={submit} aria-label={`Nâng cao: ${label(model)}`}>
      <p className="model-small">Để trống thì dùng giá trị mặc định của từng việc trong app.</p>
      <div className="model-advanced-grid">
        <label className="model-field">Temperature <small>0–2</small>
          <input type="number" min={0} max={2} step={0.1} value={form.temperature ?? ""} onChange={set("temperature")} />
        </label>
        <label className="model-field">Top P <small>0–1</small>
          <input type="number" min={0.01} max={1} step={0.05} value={form.top_p ?? ""} onChange={set("top_p")} />
        </label>
        <label className="model-field">Max tokens
          <input type="number" min={1} max={200000} step={1} value={form.max_tokens ?? ""} onChange={set("max_tokens")} />
        </label>
        <label className="model-field">Thời gian chờ (giây)
          <input type="number" min={5} max={600} step={5} value={form.timeout_seconds ?? ""} onChange={set("timeout_seconds")} />
        </label>
        <div className="model-field">Reasoning effort
          <Select label="Reasoning effort" value={form.reasoning_effort ?? ""} onChange={value => set("reasoning_effort")({ target: { value } })}
                  options={[{ value: "", label: "Không gửi" }, { value: "low", label: "Thấp" }, { value: "medium", label: "Vừa" }, { value: "high", label: "Cao" }]} />
        </div>
        <div className="model-field">Thinking
          <Select label="Thinking" value={form.thinking ?? "auto"} onChange={value => set("thinking")({ target: { value } })}
                  options={[{ value: "auto", label: "Tự động (tắt với DeepSeek)" }, { value: "enabled", label: "Bật" }, { value: "disabled", label: "Tắt" }]} />
        </div>
      </div>
      <label className="model-check">
        <input type="checkbox" checked={waits} onChange={event => { setSaved(false); setWaits(event.target.checked); }} />
        <span>Hết lượt miễn phí thì chờ rồi thử lại<small>Dành cho gói giới hạn số lượt mỗi phút; chờ tối đa khoảng 1 phút.</small></span>
      </label>
      {model.may_train && (
        <label className="model-check">
          <input type="checkbox" checked={google} onChange={event => { setSaved(false); setGoogle(event.target.checked); }} />
          <span>Cho model này đọc lịch Google của tôi<small>Google cấm đưa lịch cho nơi dùng nó để huấn luyện AI. Chỉ tích khi bạn chắc nơi này không dùng nội dung bạn gửi để huấn luyện; gói miễn phí thường có dùng. Đổi key thì phải tích lại.</small></span>
        </label>
      )}
      <div className="model-inline">
        <button type="submit" className="mbtn primary">Lưu nâng cao</button>
        {saved && <span className="model-small" role="status">Đã lưu.</span>}
      </div>
    </form>
  );
}

// --- one model in the list -------------------------------------------------------------------------------------------

function ModelRow({ model, isDefault, ollama, onToggle, onEdit, onRemove, onOptions }: {
  model: Model; isDefault: boolean; ollama?: ModelState["ollama"];
  onToggle: (enabled: boolean) => void; onEdit: () => void; onRemove: () => void;
  onOptions: (options: Options) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const isOllama = model.id === OLLAMA_ID;
  const ollamaReady = !isOllama || ollama?.state === "ready";
  const host = (() => { try { return new URL(model.base_url).host; } catch { return model.base_url; } })();
  return (
    <article className="model-item" aria-label={label(model)}>
      <div className="model-item-main">
        <div className="connection-details">
          <h2>{label(model)} {isDefault && <span className="model-pill ok">Mặc định</span>}</h2>
          <p>{model.name && model.name !== model.model_id ? `${model.model_id} · ` : ""}{host}{model.local ? "" : model.has_key ? ` · key ${model.key_hint ?? "đã lưu"}` : " · không có key"}
            {Object.keys(model.options).length ? " · có tùy chỉnh nâng cao" : ""}</p>
        </div>
        <label className="model-toggle" title={model.enabled ? "Đang bật" : "Đang tắt"}>
          <input type="checkbox" checked={model.enabled} aria-label={`Bật ${label(model)}`}
                 onChange={event => onToggle(event.target.checked)} />
          <span aria-hidden="true" />
        </label>
      </div>
      <div className="model-item-actions">
        <button type="button" className="mbtn ghost" aria-expanded={open} onClick={() => setOpen(value => !value)}>
          {open ? "Đóng nâng cao" : "Nâng cao"}
        </button>
        <button type="button" className="mbtn ghost" onClick={onEdit}>Sửa</button>
        <button type="button" className="mbtn ghost" onClick={onRemove}>Xóa</button>
        {isOllama && !ollamaReady && <span className="model-small">Ollama chưa sẵn sàng: xem mục «Ollama trên máy này».</span>}
      </div>
      {open && <AdvancedOptions model={model} onSave={onOptions} />}
    </article>
  );
}

// --- the page --------------------------------------------------------------------------------------------------------

export function ModelSettingsPage() {
  const { state, message, setMessage, load, write } = useModels();
  const [editing, setEditing] = useState<Model | "new" | null>(null);
  const [tab, setTab] = useState<ModelType>("llm");

  const save = async (draft: Draft, saved: Model | null) => {
    const body = { name: draft.name.trim(), model_id: draft.model_id.trim(), base_url: draft.base_url.trim(),
                   ...(draft.api_key.trim() ? { api_key: draft.api_key.trim() } : {}) };
    if (saved) return write(`/v1/models/items/${saved.id}`, body);
    const ok = await write("/v1/models/items", { type: draft.type, ...body });
    if (ok) setTab(draft.type);
    return ok;
  };
  const remove = async (model: Model) => {
    if (!await askConfirm(`Xóa ${label(model)}? Key đã lưu của model này cũng bị xóa.`,
                          { title: "Xóa model?", confirmLabel: "Xóa", danger: true })) return;
    void write(`/v1/models/items/${model.id}/remove`, {});
  };
  const setTask = (task: Task, id: string) => {
    if (!state) return;
    void write("/v1/models/tasks", { ...state.tasks, [task]: id || null });
  };

  const models = state?.models ?? [];
  const enabled = (type: ModelType) => models.filter(model => model.type === type && model.enabled);
  const shown = models.filter(model => model.type === tab);

  return (
    <Shell active="/settings/models" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
          <SettingsTabs active="/settings/models" />
          <div className="connections-heading"><div>
            <p className="section-label">TÙY CHỈNH</p><h1>Cài đặt model</h1>
            <p>Model AI mà BK-Agent dùng: thêm một model có key API, hoặc tải Ollama để chạy model ngay trên máy.</p>
          </div></div>
          {state === null ? <p className={busyClass("empty-state", message || "Đang tải…")}>{message || "Đang tải…"}</p> : <>
            {!state.active && (
              <p className="model-alert" role="status">Chế độ dev: app đang dùng model trong .env (MODEL_SOURCE=env). Các model dưới đây
                chỉ được dùng khi bỏ dòng đó và khởi động lại app.</p>
            )}
            {message && <p className="model-alert" role="alert">{message}</p>}

            <section className="model-card" aria-labelledby="quick-title">
              <h2 id="quick-title">Thêm nhanh</h2>
              <p className="model-small">Chọn một nơi rồi dán key: app thử key và đặt làm model mặc định. Nơi khác thì bấm «+ Thêm model» ở dưới.</p>
              <ProviderList onSaved={() => void load()} />
            </section>

            <section className="model-card" aria-labelledby="ollama-title">
              <h2 id="ollama-title">Ollama trên máy này</h2>
              <p className="model-small">Chạy model AI ngay trên máy: không cần key, dữ liệu không rời máy. Chỉ tải khi bạn bấm:
                khoảng 6,5 GB (Ollama 1,7 GB và model Qwen2.5 7B 4,7 GB), lưu trong thư mục của BK-Agent; Ollama chạy cùng app
                và tắt khi tắt app.</p>
              {state.ollama?.machine && state.ollama.state !== "ready" && <p className="model-small model-error">{state.ollama.machine.why}</p>}
              <OllamaSetup ollama={state.ollama ?? null} onDone={() => { void load(); }} />
            </section>

            <section className="model-card" aria-labelledby="default-title">
              <h2 id="default-title">Model mặc định</h2>
              <p className="model-small">Dùng cho mọi việc chưa chọn model riêng ở bên dưới.</p>
              <Select label="Model mặc định" className="model-default-select" value={state.default ?? ""} placeholder="— Chưa có model LLM nào đang bật —"
                      options={enabled("llm").map(model => ({ value: model.id, label: label(model) }))}
                      onChange={id => void write("/v1/models/default", { model_id: id })} />
            </section>

            <section className="model-card" aria-labelledby="tasks-title">
              <h2 id="tasks-title">Model cho từng việc</h2>
              {TASKS.map(task => {
                const choices = enabled(task === "ocr" ? "ocr" : "llm");
                return (
                  <div key={task} className="model-task-row">
                    <span>{state.task_labels[task]}<small>Đang dùng: {state.using[task] ?? (task === "ocr" ? "Tesseract" : "chưa có model")}</small></span>
                    <Select label={state.task_labels[task]} value={state.tasks[task] ?? ""} onChange={id => setTask(task, id)}
                            options={[{ value: "", label: task === "ocr" ? "Không dùng model (Tesseract)" : "Theo model mặc định" },
                                      ...choices.map(model => ({ value: model.id, label: label(model) }))]} />
                  </div>
                );
              })}
            </section>

            <section className="model-card" aria-labelledby="list-title">
              <header className="model-list-head">
                <h2 id="list-title">Danh sách model</h2>
                <button type="button" className="mbtn primary" onClick={() => { setMessage(""); setEditing("new"); }}>+ Thêm model</button>
              </header>
              <div className="model-mode" role="tablist" aria-label="Loại model">
                {TYPES.map(item => (
                  <button key={item.type} type="button" role="tab" aria-selected={tab === item.type} aria-pressed={tab === item.type}
                          onClick={() => setTab(item.type)}>
                    {item.label} ({models.filter(model => model.type === item.type).length})
                  </button>
                ))}
              </div>
              {shown.length ? (
                <div className="model-list">
                  {shown.map(model => (
                    <ModelRow key={model.id} model={model} isDefault={state.default === model.id} ollama={state.ollama}
                              onToggle={enabled => void write(`/v1/models/items/${model.id}`, { enabled })}
                              onEdit={() => { setMessage(""); setEditing(model); }} onRemove={() => remove(model)}
                              onOptions={options => write(`/v1/models/items/${model.id}`, { options })} />
                  ))}
                </div>
              ) : <p className="empty-state">Chưa có model {TYPES.find(item => item.type === tab)!.label}.</p>}
            </section>
          </>}
          <ModelDialog editing={editing} onClose={() => setEditing(null)} onSave={save} />
        </div>
      </section>
    </Shell>
  );
}

export default ModelSettingsPage;
