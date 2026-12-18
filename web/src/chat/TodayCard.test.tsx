import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TodayCard, todayIso } from "./TodayCard";

afterEach(() => vi.restoreAllMocks());

const reply = (data: unknown) => new Response(JSON.stringify({ text: "", data }));

describe("TodayCard", () => {
  it("shows the school week, today's events and the next reminders from the read-only tools", async () => {
    const today = todayIso();
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async input => {
      const url = String(input);
      if (url.endsWith("/core/school_week")) return reply({ found: true, week: 16, school_year: "2026-2027", days_off: {} });
      if (url.endsWith("/read_schedule")) return reply({ events: [{ title: "Lớp Giải tích", start: `${today}T07:00:00+07:00`, end: `${today}T09:00:00+07:00` }] });
      return reply({ telegram_connected: true, upcoming_reminders: [{ title: "Nộp bài tập", next_start: "2999-01-02T08:00:00+07:00" }] });
    });
    render(<TodayCard onInsert={vi.fn()} busy={false} />);
    expect(await screen.findByText("Tuần 16 · năm học 2026-2027")).toBeTruthy();
    expect(await screen.findByText("Lớp Giải tích")).toBeTruthy();
    expect(screen.getByText("07:00–09:00")).toBeTruthy();
    expect(await screen.findByText("Nộp bài tập")).toBeTruthy();
    const schedule = fetch.mock.calls.find(([url]) => String(url).endsWith("/read_schedule"))!;
    expect(JSON.parse(String(schedule[1]?.body))).toEqual({ from_day: today, to_day: today });
  });

  it("says what to do when today is empty, and retries a part that failed", async () => {
    let failing = true;
    vi.spyOn(globalThis, "fetch").mockImplementation(async input => {
      const url = String(input);
      if (url.endsWith("/core/school_week")) return reply({ found: false });
      if (url.endsWith("/read_schedule")) return reply({ events: [] });
      return failing ? new Response('{"detail": "Máy chủ đang bận."}', { status: 503 }) : reply({ upcoming_reminders: [] });
    });
    const onInsert = vi.fn();
    render(<TodayCard onInsert={onInsert} busy={false} />);
    fireEvent.click(await screen.findByRole("button", { name: "Tạo lịch" }));
    expect(onInsert).toHaveBeenCalledWith("Tạo lịch cá nhân: ");
    expect(await screen.findByText(/Máy chủ đang bận/)).toBeTruthy();
    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Không có nhắc lịch nào trong 30 ngày tới.")).toBeTruthy();
    expect(screen.getByText("Ngoài kế hoạch năm học")).toBeTruthy();
  });
});
