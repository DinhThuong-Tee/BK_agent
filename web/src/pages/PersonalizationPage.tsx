// Cá nhân hóa (owner, 2026-12-02; app/core/persona/personalization.py): what the agent calls the student, what it knows about
// them, how long its answers are and any wishes of their own. Saved on this machine and added to the system prompt of
// every model that writes to the student; it never lifts the prompt's limits. «Hiển thị» (DisplaySection.tsx) is only
// this browser's text size and density, saved at once, not with the form.
import { useEffect, useState, type ChangeEvent } from "react";
import { api } from "../api/client";
import { Fold } from "../layout/Fold";
import { Select } from "../layout/Select";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { MemorySection } from "./MemorySection";
import { DisplaySection } from "./DisplaySection";
import { NAME_KEY, store } from "../layout/storage";
import { busyClass } from "../layout/shimmer";

export type Style = "default" | "concise" | "detailed";
export type Level = "" | "dai_hoc" | "ky_su_chuyen_sau" | "thac_si" | "tien_si";
export interface Personalization { name: string; cohort: string; level: Level; about: string; style: Style; instructions: string }
interface State extends Personalization {
  styles: Record<Style, string>; levels: Record<Level, string>; limits: Record<"name" | "about" | "instructions", number>;
}

const STYLE_HINTS: Record<Style, string> = {
  default: "Độ dài theo câu hỏi",
  concise: "Vào thẳng ý chính",
  detailed: "Giải thích đủ điều kiện và các bước",
};
const EMPTY: Personalization = { name: "", cohort: "", level: "", about: "", style: "default", instructions: "" };
const pick = (value: Personalization): Personalization =>
  ({ name: value.name, cohort: value.cohort, level: value.level, about: value.about, style: value.style, instructions: value.instructions });

export function PersonalizationPage() {
  const [state, setState] = useState<State | null>(null);
  const [form, setForm] = useState<Personalization>(EMPTY);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  const take = (value: State) => {
    setState(value);
    setForm(pick(value));
    if (value.name) store.set(NAME_KEY, value.name);
    else store.remove(NAME_KEY);
  };

  useEffect(() => {
    api<State>("/v1/personalization").then(take).catch((error: Error) => setMessage(error.message));
  }, []);

  const field = (key: "name" | "cohort" | "about" | "instructions") =>
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm(value => ({ ...value, [key]: event.target.value }));
  const changed = state !== null && (Object.keys(EMPTY) as (keyof Personalization)[]).some(key => form[key] !== state[key]);

  const you = state && [form.name.trim(), form.cohort.trim(), form.level && state.levels[form.level]].filter(Boolean).join(" · ");

  const save = async () => {
    setSaving(true);
    setMessage("");
    try {
      take(await api<State>("/v1/personalization", { method: "PUT", body: JSON.stringify(form) }));
      setMessage("Đã lưu. Từ tin nhắn tiếp theo, BK-Agent sẽ trả lời theo cài đặt này.");
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Shell active="/settings/personal" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings personal-settings">
          <SettingsTabs active="/settings/personal" />
          <div className="connections-heading"><div>
            <p className="section-label">TÙY CHỈNH</p><h1>Cá nhân hóa</h1>
            <p>Cho BK-Agent biết về bạn và cách bạn muốn được trả lời. Chỉ lưu trên máy này; các quy tắc an toàn và
              việc trích nguồn quy chế vẫn giữ nguyên.</p>
          </div></div>
          {state === null ? <p className={busyClass("empty-state", message || "Đang tải…")}>{message || "Đang tải…"}</p> : (<>
            <form onSubmit={event => { event.preventDefault(); void save(); }}>
              <Fold title="Về bạn" note={you || "Tên gọi, khóa, bậc học, giới thiệu ngắn"}>
                <label className="model-field">BK-Agent nên gọi bạn là gì?
                  <input value={form.name} onChange={field("name")} maxLength={state.limits.name} placeholder="Ví dụ: Hoàng" autoComplete="off" />
                </label>
                <div className="personal-row">
                  <label className="model-field">Khóa
                    <input value={form.cohort} onChange={field("cohort")} maxLength={8} placeholder="Ví dụ: K68" autoComplete="off" />
                  </label>
                  <div className="model-field">Bậc học
                    <Select label="Bậc học" value={form.level} onChange={level => setForm(value => ({ ...value, level: level as Level }))}
                            options={(Object.keys(state.levels) as Level[]).map(level => ({ value: level, label: state.levels[level] }))} />
                  </div>
                </div>
                <p className="model-small">Khi câu hỏi không nêu khóa, BK-Agent ưu tiên quy định áp dụng cho khóa và bậc học của bạn.</p>
                <label className="model-field">Giới thiệu ngắn về bạn
                  <small>Ngành, chương trình, mục tiêu…</small>
                  <textarea rows={4} value={form.about} onChange={field("about")} maxLength={state.limits.about}
                            placeholder="Ví dụ: ngành Khoa học máy tính, chương trình chuẩn. Đang muốn tốt nghiệp sớm." />
                  <small className="personal-count">{form.about.length}/{state.limits.about}</small>
                </label>
              </Fold>

              <Fold title="Phong cách trả lời" note={`${state.styles[form.style]}${form.instructions.trim() ? " · có chỉ dẫn thêm" : ""}`}>
                <div className="personal-styles" role="radiogroup" aria-label="Phong cách trả lời">
                  {(Object.keys(state.styles) as Style[]).map(style => (
                    <label key={style} className="model-check">
                      <input type="radio" name="style" value={style} checked={form.style === style}
                             onChange={() => setForm(value => ({ ...value, style }))} />
                      <span>{state.styles[style]}<small>{STYLE_HINTS[style]}</small></span>
                    </label>
                  ))}
                </div>
                <label className="model-field">Chỉ dẫn thêm cho BK-Agent
                  <small>Ví dụ: luôn tóm tắt bằng một câu ở cuối; ưu tiên ví dụ với học phần ngành mình.</small>
                  <textarea rows={5} value={form.instructions} onChange={field("instructions")} maxLength={state.limits.instructions} />
                  <small className="personal-count">{form.instructions.length}/{state.limits.instructions}</small>
                </label>
              </Fold>

              {/* Only while there is something to save or say: with every part closed, two idle buttons would stand alone. */}
              {(changed || saving || message) && <div className="model-dialog-actions">
                {message ? <span role="status" className={busyClass("model-small", message)}>{message}</span> : <span />}
                <button type="button" className="mbtn" disabled={!changed || saving} onClick={() => take(state)}>Hoàn tác</button>
                <button type="submit" className="mbtn primary" disabled={!changed || saving}>{saving ? <span className="shimmer">Đang lưu…</span> : "Lưu"}</button>
              </div>}
            </form>
            <DisplaySection />
            <MemorySection />
          </>)}
        </div>
      </section>
    </Shell>
  );
}
