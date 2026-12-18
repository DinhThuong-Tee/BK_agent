// «Hôm nay» on the home page (2026-12-18): the school week today is in, today's saved events and the next reminders,
// from the app's read-only tools (POST /v1/tools/core/school_week, /v1/tools/personal-calendar/read_schedule and
// …/reminder_channels; no approval, nothing written). Only real data, as the rest of the home page: a part that has
// nothing says so with what to do, a part that fails says so with «Thử lại», and the others still show.
import { useCallback, useEffect, useState } from "react";
import { api, json } from "../api/client";
import { EmptyState, LoadingState } from "../layout/EmptyState";
import { Icons } from "../layout/icons";

type ToolResult<T> = { text: string; data: T };
type Week = { found: boolean; week?: number; school_year?: string; days_off?: Record<string, string> };
type Event = { title: string; start: string; end: string };
type Channels = { upcoming_reminders: { title: string; next_start: string }[] };
type Part<T> = { value?: T; error?: string };

const ZONE = "Asia/Ho_Chi_Minh";
const UPCOMING = 3;
const longDay = new Intl.DateTimeFormat("vi-VN", { timeZone: ZONE, weekday: "long", day: "2-digit", month: "2-digit" });
const shortDay = new Intl.DateTimeFormat("vi-VN", { timeZone: ZONE, weekday: "short", day: "2-digit", month: "2-digit" });

/** "2026-12-18": today in Hà Nội, whatever the computer's own zone. */
export function todayIso(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: ZONE, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}
const hour = (value: string) => value.slice(11, 16);
const tool = <T,>(path: string, body: object) => api<ToolResult<T>>(path, json(body)).then(result => result.data);

function useTool<T>(load: () => Promise<T>): [Part<T> | null, () => void] {
  const [part, setPart] = useState<Part<T> | null>(null);
  const run = useCallback(() => {
    setPart(null);
    load().then(value => setPart({ value }), (error: Error) => setPart({ error: error.message }));
  }, [load]);
  useEffect(run, [run]);
  return [part, run];
}

export function TodayCard({ onInsert, busy }: { onInsert: (text: string) => void; busy: boolean }) {
  const today = todayIso();
  const [week, reloadWeek] = useTool(useCallback(() => tool<Week>("/v1/tools/core/school_week", {}), []));
  const [events, reloadEvents] = useTool(useCallback(() => tool<{ events: Event[] }>(
    "/v1/tools/personal-calendar/read_schedule", { from_day: today, to_day: today }).then(data => data.events ?? []), [today]));
  const [channels, reloadChannels] = useTool(useCallback(() => tool<Channels>("/v1/tools/personal-calendar/reminder_channels", {}), []));

  const off = week?.value?.days_off ?? {};
  const offToday = off[today];
  const upcoming = (channels?.value?.upcoming_reminders ?? []).filter(item => item.next_start.slice(0, 10) > today).slice(0, UPCOMING);

  return (
    <section className="home-card today-card" aria-label="Hôm nay">
      <header className="today-head">
        <h2>{Icons.calendar}<span>Hôm nay · {longDay.format(new Date())}</span></h2>
        {week === null ? <LoadingState text="Đang tra tuần học…" />
          : week.error ? <button type="button" className="today-retry" onClick={reloadWeek}>Chưa tra được tuần học · Thử lại</button>
          : week.value?.found ? <p className="today-week">Tuần {week.value.week} · năm học {week.value.school_year}</p>
          : <p className="today-week">Ngoài kế hoạch năm học</p>}
      </header>
      {offToday && <p className="today-off">Hôm nay nghỉ: {offToday}</p>}
      {!offToday && Object.keys(off).length > 0 && (
        <p className="today-off">Tuần này nghỉ: {Object.entries(off).map(([day, name]) => `${day.slice(8, 10)}/${day.slice(5, 7)} ${name}`).join(" · ")}</p>
      )}
      <div className="today-cols">
        <div className="today-col">
          <h3>Lịch hôm nay</h3>
          {events === null ? <LoadingState text="Đang đọc lịch…" />
            : events.error ? <EmptyState tone="error" actions={[{ label: "Thử lại", onClick: reloadEvents }]}>Chưa đọc được lịch: {events.error}</EmptyState>
            : events.value?.length ? (
              <ul className="today-list">
                {events.value.map((event, index) => (
                  <li key={index}><b>{hour(event.start)}{event.end ? `–${hour(event.end)}` : ""}</b><span>{event.title}</span></li>
                ))}
              </ul>
            ) : (
              <EmptyState actions={[{ label: "Tạo lịch", onClick: () => !busy && onInsert("Tạo lịch cá nhân: ") }]}>
                Hôm nay chưa có lịch nào đã lưu.
              </EmptyState>
            )}
        </div>
        <div className="today-col">
          <h3>Nhắc lịch sắp tới</h3>
          {channels === null ? <LoadingState text="Đang đọc nhắc lịch…" />
            : channels.error ? <EmptyState tone="error" actions={[{ label: "Thử lại", onClick: reloadChannels }]}>Chưa đọc được nhắc lịch: {channels.error}</EmptyState>
            : upcoming.length ? (
              <ul className="today-list">
                {upcoming.map((item, index) => (
                  <li key={index}><b>{shortDay.format(new Date(item.next_start))} {hour(item.next_start)}</b><span>{item.title}</span></li>
                ))}
              </ul>
            ) : <EmptyState>Không có nhắc lịch nào trong 30 ngày tới.</EmptyState>}
        </div>
      </div>
    </section>
  );
}
