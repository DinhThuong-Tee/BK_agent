import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ActionOf } from "../api/chat";
import { ActionCard } from "./registry";
import { layOut, weekList } from "./TimetableOptionsCard";
import type { CardContext } from "./types";

const ctx: CardContext = { live: false, liveDraftId: null, busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null,
                           answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn() };
const meeting = (day: "T2" | "T3" | "T7", start: string, end: string, class_code: string, kind = "BT", weeks = "25-31") =>
  ({ day, start, end, class_code, kind, weeks, room: "D9-101", periods: "3-4", session: "S" });
const row = (class_code: string, course_code: string, meetings: ReturnType<typeof meeting>[]) =>
  ({ class_code, course_code, title: "Tên môn", kind: "BT", seats: "3/40", note: "", schedule: "lịch", meetings });
const action: ActionOf<"timetable_options"> = {
  type: "timetable_options", semester: "20262", wishes: "", cohort: "",
  classes: [row("178873", "MI2020", [meeting("T3", "10:15", "11:45", "178873"), meeting("T3", "08:25", "10:05", "178872", "LT")]),
            row("178871", "MI2020", [meeting("T7", "08:25", "10:05", "178871")])],
  options: [{ class_codes: ["178873"], summary: "1 ngày: T3" }, { class_codes: ["178871"], summary: "1 ngày: T7" }],
};

describe("TimetableOptionsCard", () => {
  it("shows one option at a time and turns with the arrows, also from history", () => {
    render(<ActionCard action={action} ctx={ctx} />);
    expect(screen.getByText("Phương án 1/2 · kỳ 20262")).toBeTruthy();
    expect(within(screen.getByRole("list", { name: "Thứ ba" })).getAllByRole("listitem")).toHaveLength(2);  // its lecture too
    fireEvent.click(screen.getByRole("button", { name: "Phương án sau" }));
    expect(screen.getByText("Phương án 2/2 · kỳ 20262")).toBeTruthy();
    expect(within(screen.getByRole("list", { name: "Thứ ba" })).queryAllByRole("listitem")).toHaveLength(0);
    expect(within(screen.getByRole("list", { name: "Thứ bảy" })).getAllByRole("listitem")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Phương án sau" }));  // round to the first
    expect(screen.getByText("1 ngày: T3")).toBeTruthy();
    fireEvent.keyDown(screen.getByRole("button", { name: "Phương án sau" }), { key: "ArrowLeft" });
    expect(screen.getByText("1 ngày: T7")).toBeTruthy();
  });

  it("opens the whole of a block when the mouse is on it, with every week and codes to copy", async () => {
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText: write }, configurable: true });
    render(<ActionCard action={action} ctx={ctx} />);
    const blocks = within(screen.getByRole("list", { name: "Thứ ba" })).getAllByRole("listitem");
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.mouseEnter(blocks[0]);  // 08:25, the lecture
    const popup = screen.getByRole("dialog", { name: "Chi tiết lớp 178872" });
    for (const text of ["Tên môn", "LT (đi kèm lớp BT 178873)", "Thứ ba, 08:25–10:05 (sáng tiết 3-4)", "D9-101"]) expect(popup.textContent).toContain(text);
    expect(popup.textContent).toContain("25, 26, 27, 28, 29, 30, 31");
    fireEvent.click(within(popup).getByRole("button", { name: "Sao chép mã lớp 178872" }));
    expect(write).toHaveBeenCalledWith("178872");
    fireEvent.keyDown(blocks[0], { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("writes the weeks out", () => {
    expect(weekList("22,25-27,33")).toEqual([22, 25, 26, 27, 33]);
    expect(weekList("")).toEqual([]);
  });

  it("puts classes of different weeks at the same time side by side, others at full width", () => {
    const at = (start: string, end: string, code: string) => ({ row: action.classes[0], meeting: meeting("T2", start, end, code) });
    const blocks = layOut([at("06:45", "09:10", "a"), at("06:45", "09:15", "b"), at("09:15", "11:45", "c")]);
    expect(blocks.map(block => [block.meeting.class_code, block.lane, block.lanes])).toEqual([["a", 0, 2], ["b", 1, 2], ["c", 0, 1]]);
  });
});

describe("Chọn lớp cố định", () => {
  const asked = { ...action, course_codes: ["MI2020"], wishes: "nghỉ thứ 4", cohort: "", fixed_classes: [], notes: [] };
  const choice = (class_code: string, lab = false) => ({ class_code, kind: lab ? "TN" : "BT", lab, state: "open", own_program: false, note: "", seats: "1/40", schedule: "T3 sáng" });
  const answer = (data: unknown) => new Response(JSON.stringify({ text: "", data }), { status: 200 });

  it("is not offered on a card stored before it, and fetches nothing until opened", () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    const { rerender } = render(<ActionCard action={action} ctx={ctx} />);
    expect(screen.queryByRole("button", { name: /Chọn lớp cố định/ })).toBeNull();
    rerender(<ActionCard action={asked} ctx={ctx} />);
    expect(fetch).not.toHaveBeenCalled();
    fetch.mockRestore();
  });

  it("lists the classes, keeps the ticked one and leaves the lab to the app", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (_, init) => {
      const body = JSON.parse(String(init?.body));
      return body.list_classes ? answer({ choices: [{ course_code: "MI2020", title: "Xác suất", classes: [choice("178873"), choice("774000", true)] }] })
        : answer({ card: { ...asked, options: [asked.options[0]], fixed_classes: body.fixed_classes, notes: ["Đã cố định: 178873"] } });
    });
    render(<ActionCard action={asked} ctx={ctx} />);
    fireEvent.click(screen.getByRole("button", { name: "Chọn lớp cố định" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Cố định lớp 178873" }));
    expect(screen.getByText(/Lớp thí nghiệm/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xếp lại, giữ 1 lớp" }));
    expect(await screen.findByText("Phương án 1/1 · kỳ 20262")).toBeTruthy();
    expect(JSON.parse(String(fetch.mock.calls.at(-1)![1]!.body))).toEqual(
      { course_codes: ["MI2020"], semester: "20262", wishes: "nghỉ thứ 4", cohort: "", fixed_classes: ["178873"] });
    expect(screen.getByText("Đã cố định: 178873")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Xếp lại/ })).toBeNull();  // nothing changed since
    fetch.mockRestore();
  });

  it("says why nothing fits and still lets the student change the choice", () => {
    render(<ActionCard action={{ ...asked, classes: [], options: [], fixed_classes: ["1", "2"], notes: ["Hai lớp bạn cố định trùng giờ nhau"] }} ctx={ctx} />);
    expect(screen.getByText("Chưa có phương án nào · kỳ 20262")).toBeTruthy();
    expect(screen.getByText("Hai lớp bạn cố định trùng giờ nhau")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Bỏ hết" }));
    expect(screen.getByRole("button", { name: "Xếp lại, không cố định lớp nào" })).toBeTruthy();
  });
});
