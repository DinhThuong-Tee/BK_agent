// «Chọn lớp cố định» of the timetable card (owner, 2026-12-24): every class of each course, the main classes and the labs
// apart. A ticked class is kept when the card plans again; a group without a tick is left to the app. Several ticks in
// one group mean "one of these". The list comes from the app's own read-only route, only when the panel is opened.
import { useEffect, useState } from "react";
import { api, json } from "../api/client";

export type Choice = { class_code: string; kind: string; lab: boolean; state: "open" | "full" | "closed"; own_program: boolean;
                       note: string; seats: string; schedule: string };
export type CourseChoices = { course_code: string; title: string; classes: Choice[] };
export const PLAN = "/v1/tools/academic-registration/plan_classes";
const STATES = { open: "", full: "Đã đủ chỗ", closed: "Đã đóng đăng ký" };

function Group({ title, hint, rows, fixed, toggle }: { title: string; hint: string; rows: Choice[]; fixed: Set<string>; toggle(code: string): void }) {
  if (!rows.length) return null;
  return (
    <fieldset className="timetable-group">
      <legend>{title} <small>{hint}</small></legend>
      {rows.map(row => (
        <label key={row.class_code} className={row.state === "open" ? "timetable-choice" : "timetable-choice is-shut"}>
          <input type="checkbox" checked={fixed.has(row.class_code)} onChange={() => toggle(row.class_code)} aria-label={`Cố định lớp ${row.class_code}`} />
          <span className="timetable-choice-code">{row.class_code}<small>{row.kind}</small></span>
          <span>{row.schedule || "Chưa có giờ học"}{row.note && <small>{row.note}</small>}
            {row.own_program && <small className="timetable-warn">Lớp của chương trình riêng</small>}
            {STATES[row.state] && <small className="timetable-warn">{STATES[row.state]}</small>}</span>
          <span className="timetable-choice-seats">{row.seats || "—"}</span>
        </label>
      ))}
    </fieldset>
  );
}

export function FixedClassesPanel({ ask, fixed, setFixed }: {
  ask: Record<string, unknown>; fixed: string[]; setFixed(codes: string[]): void }) {
  const [courses, setCourses] = useState<CourseChoices[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify(ask);
  useEffect(() => {
    let alive = true;
    setError("");
    api<{ data: { choices?: CourseChoices[]; text?: string } }>(PLAN, json({ ...JSON.parse(key), list_classes: true }))
      .then(({ data }) => { if (alive) { if (data.choices) setCourses(data.choices); else setError(data.text || "Không đọc được danh sách lớp."); } })
      .catch(cause => { if (alive) setError((cause as Error).message); });
    return () => { alive = false; };
  }, [key, attempt]);
  if (error) return <p className="timetable-note" role="alert">{error} <button type="button" className="chat-action" onClick={() => setAttempt(at => at + 1)}>Thử lại</button></p>;
  if (!courses) return <p className="timetable-note"><span className="shimmer">Đang đọc danh sách lớp…</span></p>;
  const chosen = new Set(fixed);
  const toggle = (code: string) => setFixed(chosen.has(code) ? fixed.filter(other => other !== code) : [...fixed, code]);
  return (
    <div className="timetable-choices">
      {courses.map(course => {
        const mains = course.classes.filter(row => !row.lab);
        const labs = course.classes.filter(row => row.lab);
        const kept = course.classes.filter(row => chosen.has(row.class_code));
        return (
          <details key={course.course_code}>
            <summary><strong>{course.course_code}</strong> {course.title}
              <span className={kept.length ? "timetable-kept is-on" : "timetable-kept"}>
                {kept.length ? `Cố định ${kept.map(row => row.class_code).join(", ")}` : `App tự xếp · ${course.classes.length} lớp`}</span>
            </summary>
            <Group title="Lớp chính" hint="không tích = app tự chọn" rows={mains} fixed={chosen} toggle={toggle} />
            <Group title="Lớp thí nghiệm" hint="không tích = lớp nào cũng được, app tự chọn" rows={labs} fixed={chosen} toggle={toggle} />
          </details>
        );
      })}
    </div>
  );
}
