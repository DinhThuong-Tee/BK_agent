// What a calendar draft changes, beside the week it lands in (2026-12-18): the confirm card lists each change (thêm /
// sửa / xóa, title, day and time; ``ConfirmDraftAction.changes`` from app/agent/confirmations.draft_changes) and shows
// that week's saved events from POST /v1/tools/personal-calendar/read_schedule (read only, no approval), with the new
// ones marked and the deleted ones struck through. Reading the week is a convenience: when it fails, the list stays.
import { useEffect, useMemo, useState } from "react";
import { api, json } from "../api/client";
import type { DraftChange } from "../api/chat";

type Saved = { id?: string; title: string; start: string; end: string };

const OPS: Record<DraftChange["op"], { mark: string; label: string }> = {
  add: { mark: "+", label: "Thêm" }, update: { mark: "~", label: "Sửa" }, delete: { mark: "−", label: "Xóa" },
};
const WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const pad = (value: number) => String(value).padStart(2, "0");
/** "2026-12-20" of a local date. */
const isoDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
/** "09:00" of an ISO time, as written (the server sends local times). */
export const hourOf = (value?: string | null) => (value && value.length >= 16 ? value.slice(11, 16) : "");
/** "20/12" of an ISO day. */
export const dayOf = (value?: string | null) => (value && value.length >= 10 ? `${value.slice(8, 10)}/${value.slice(5, 7)}` : "");

/** The Monday (local) of the week an ISO day is in. */
export function mondayOf(day: string): Date {
  const [year, month, date] = day.slice(0, 10).split("-").map(Number);
  const value = new Date(year, month - 1, date);
  value.setDate(value.getDate() - ((value.getDay() + 6) % 7));
  return value;
}

/** "T2 28/12" of an ISO day (the home page's «Hôm nay» writes its days this way too). */
export function weekdayOf(value?: string | null): string {
  if (!dayOf(value)) return "";
  const [year, month, date] = value!.slice(0, 10).split("-").map(Number);
  return `${WEEKDAYS[(new Date(year, month - 1, date).getDay() + 6) % 7]} ${dayOf(value)}`;
}
function hoursOf(start?: string | null, end?: string | null): string {
  return hourOf(start) && hourOf(end) ? `${hourOf(start)}–${hourOf(end)}` : hourOf(start);
}

/** "T2 28/12 · 08:00–09:00 → 09:00–10:00 · hằng tuần đến 18/01 · 4 buổi": the old time only when an edit changes it. */
export function changeWhen(change: DraftChange): string {
  const day = weekdayOf(change.start);
  const hours = hoursOf(change.start, change.end);
  const wasDay = weekdayOf(change.was_start);
  const wasHours = hoursOf(change.was_start, change.was_end);
  const when = !change.was_start ? [day, hours]
    : wasDay === day ? [day, `${wasHours} → ${hours}`] : [`${wasDay} ${wasHours}`.trim() + ` → ${day} ${hours}`.trimEnd()];
  return [...when, change.weekly ? `hằng tuần${change.until ? ` đến ${dayOf(change.until)}` : ""}` : "",
          change.weekly && change.count ? `${change.count} buổi` : ""].filter(Boolean).join(" · ");
}

export function ChangeList({ changes }: { changes: DraftChange[] }) {
  return (
    <ul className="draft-changes" aria-label="Thay đổi trong bản nháp">
      {changes.map((change, index) => (
        <li key={index} className={`draft-change ${change.op}`}>
          <span className="draft-change-mark" aria-hidden="true">{OPS[change.op].mark}</span>
          <span className="sr-only">{OPS[change.op].label}: </span>
          <strong>{change.title}</strong>
          <span className="draft-change-when">{changeWhen(change)}</span>
        </li>
      ))}
    </ul>
  );
}

/** The list's + ~ − again in the week, so a change is not told by colour alone. */
const Mark = ({ op }: { op: DraftChange["op"] }) => <span className="week-preview-mark" aria-hidden="true">{OPS[op].mark} </span>;

export function WeekPreview({ changes }: { changes: DraftChange[] }) {
  const first = changes.find(change => change.start)?.start ?? null;
  const days = useMemo(() => {
    if (!first) return [];
    const monday = mondayOf(first);
    return WEEKDAYS.map((label, index) => {
      const date = new Date(monday);
      date.setDate(monday.getDate() + index);
      return { label, day: isoDay(date) };
    });
  }, [first]);
  const [saved, setSaved] = useState<Saved[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!days.length) return;
    let alive = true;
    setSaved(null);
    setFailed(false);
    api<{ data: { events?: Saved[] } }>("/v1/tools/personal-calendar/read_schedule",
      json({ from_day: days[0].day, to_day: days[6].day }))
      .then(result => { if (alive) setSaved(result.data.events ?? []); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, [days]);

  if (!days.length) return null;
  const deleted = new Set(changes.filter(change => change.op === "delete").map(change => `${change.title}|${change.start?.slice(0, 16)}`));
  const updated = new Set(changes.filter(change => change.op === "update").map(change => change.title));
  return (
    <div className="week-preview" aria-label={`Lịch tuần ${dayOf(days[0].day)}–${dayOf(days[6].day)}`}>
      <p className="week-preview-head">
        Tuần {dayOf(days[0].day)}–{dayOf(days[6].day)}
        {saved === null && !failed && <span className="shimmer"> · Đang đọc lịch…</span>}
        {failed && <span> · chưa đọc được lịch đã lưu, chỉ hiện thay đổi</span>}
      </p>
      <div className="week-preview-grid">
        {days.map(({ label, day }) => {
          const existing = (saved ?? []).filter(event => event.start.slice(0, 10) === day)
            .filter(event => !updated.has(event.title) || !changes.some(change => change.title === event.title && change.start?.slice(0, 10) === day));
          const added = changes.filter(change => change.op !== "delete" && change.start?.slice(0, 10) === day);
          return (
            <div key={day} className={`week-preview-day${existing.length || added.length ? "" : " is-empty"}`}>
              <span className="week-preview-label">{label} <small>{dayOf(day)}</small></span>
              {existing.map((event, index) => {
                const gone = deleted.has(`${event.title}|${event.start.slice(0, 16)}`);
                return (
                  <span key={`s${index}`} className={`week-preview-event${gone ? " delete" : ""}`} title={event.title}>
                    <b>{gone && <Mark op="delete" />}{hourOf(event.start)}</b> {event.title}{gone && <span className="sr-only"> (sẽ xóa)</span>}
                  </span>
                );
              })}
              {added.map((change, index) => (
                <span key={`c${index}`} className={`week-preview-event ${change.op}`} title={change.title}>
                  <b><Mark op={change.op} />{hourOf(change.start)}</b> {change.title}<span className="sr-only"> ({change.op === "add" ? "mới" : "sau khi sửa"})</span>
                </span>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}
