import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DraftChange } from "../api/chat";
import { changeWhen, ChangeList, mondayOf, WeekPreview } from "./WeekPreview";

afterEach(() => vi.restoreAllMocks());

const add: DraftChange = { op: "add", title: "Ôn thi Giải tích", start: "2026-12-17T19:00:00", end: "2026-12-17T21:00:00", weekly: false };

describe("WeekPreview", () => {
  it("names each change with its day and time", () => {
    render(<ChangeList changes={[add, { op: "delete", title: "Họp nhóm", start: "2026-12-18T09:00:00", end: null, weekly: true }]} />);
    expect(screen.getByText("Ôn thi Giải tích")).toBeTruthy();
    expect(changeWhen(add)).toBe("T5 17/12 · 19:00–21:00");
    expect(screen.getByText("T6 18/12 · 09:00 · hằng tuần")).toBeTruthy();
    expect(screen.getByText(/Xóa:/)).toBeTruthy();  // read by screen readers
  });

  it("says when a series ends, and what time an edited event had", () => {
    expect(changeWhen({ ...add, weekly: true, until: "2027-01-07", count: 4 })).toBe("T5 17/12 · 19:00–21:00 · hằng tuần đến 07/01 · 4 buổi");
    const edit = { ...add, op: "update" as const, was_start: "2026-12-17T08:00:00", was_end: "2026-12-17T10:00:00" };
    expect(changeWhen(edit)).toBe("T5 17/12 · 08:00–10:00 → 19:00–21:00");
    expect(changeWhen({ ...edit, was_start: "2026-12-16T08:00:00", was_end: "2026-12-16T10:00:00" })).toBe("T4 16/12 08:00–10:00 → T5 17/12 19:00–21:00");
  });

  it("starts the week on Monday", () => {
    const monday = mondayOf("2026-12-20");  // a Sunday
    expect([monday.getFullYear(), monday.getMonth() + 1, monday.getDate()]).toEqual([2026, 12, 14]);
  });

  it("reads that week's saved events and marks the new one", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(
      { text: "", data: { events: [{ title: "Lớp Vật lý", start: "2026-12-15T07:00:00+07:00", end: "2026-12-15T09:00:00+07:00" }] } })));
    render(<WeekPreview changes={[add]} />);
    expect(await screen.findByText("Lớp Vật lý")).toBeTruthy();
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/v1/tools/personal-calendar/read_schedule");
    expect(JSON.parse(String(init?.body))).toEqual({ from_day: "2026-12-14", to_day: "2026-12-20" });
    expect(document.querySelector(".week-preview-event.add")?.textContent).toContain("Ôn thi Giải tích");
    expect(document.querySelector(".week-preview-event.add .week-preview-mark")?.textContent).toBe("+ ");
  });

  it("keeps the list when the week cannot be read", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 500 }));
    render(<WeekPreview changes={[add]} />);
    await waitFor(() => expect(screen.getByText(/chưa đọc được lịch đã lưu/)).toBeTruthy());
    expect(document.querySelector(".week-preview-event.add")).toBeTruthy();
  });
});
