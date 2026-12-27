import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mailtoHref } from "../api/studentRequests";
import type { ClosedDraft } from "../api/chat";
import { closedLine, ConfirmCard } from "./ConfirmCard";
import { ActionCard, CARDS } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: "d1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), ...extra });
afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers(); });

describe("card registry", () => {
  it("has a card for every action type in the server schema", () => {
    // The ChatResponseOut actions union of the generated schema, read as text: a new server action needs a card.
    const schema = readFileSync(join(process.cwd(), "src/api/schema.d.ts"), "utf-8");
    const union = schema.match(/ChatResponseOut: \{[\s\S]*?actions\?: \(([^)]*)\)\[\]/)![1];
    const names = [...union.matchAll(/components\["schemas"\]\["(\w+)"\]/g)].map(match => match[1]);
    const types = names.map(name => schema.match(new RegExp(`\\n {8}${name}: \\{[\\s\\S]*?type: "(\\w+)"`))![1]);
    expect(types.length).toBeGreaterThan(5);
    for (const type of types) expect(CARDS).toHaveProperty(type);
  });

  it("replays a form card from history without loading anything until Mở lại", () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"templates": []}'));
    render(<ActionCard action={{ type: "student_request_form", template_id: null }} ctx={ctx({ live: false })} />);
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Mở lại" }));
    expect(fetch).toHaveBeenCalledWith("/v1/student-requests", expect.anything());
  });
});

describe("FileDownload", () => {
  it("is a download link to the app's own route, with the file name to save", () => {
    render(<ActionCard action={{ type: "file_download", url: "/v1/calendar/classes.ics", filename: "lich-hoc.ics",
                                 label: "Tải tệp lịch học (.ics)" }} ctx={ctx({ live: false })} />);
    const link = screen.getByRole("link", { name: "Tải tệp lịch học (.ics)" });
    expect(link.getAttribute("href")).toBe("/v1/calendar/classes.ics");
    expect(link.getAttribute("download")).toBe("lich-hoc.ics");
  });

  it("shows nothing for an address outside the app", () => {
    const { container } = render(<ActionCard action={{ type: "file_download", url: "https://x.example/a.ics",
                                                       filename: "a.ics", label: "Tải" }} ctx={ctx()} />);
    expect(container.querySelector("a")).toBeNull();
  });
});

describe("QuickReplies", () => {
  const action = { type: "quick_replies" as const, options: [
    { label: "Vẫn tạo", message: "vẫn tạo" }, { label: "Xem lịch tuần này", message: "xem lịch tuần này" }] };

  it("sends the chosen reply as a message, once", () => {
    const context = ctx();
    render(<ActionCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Vẫn tạo" }));
    expect(context.ask).toHaveBeenCalledWith("vẫn tạo");
    expect((screen.getByRole("button", { name: "Xem lịch tuần này" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("only says what was offered when replayed from history", () => {
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/^Đã gợi ý: .*Vẫn tạo/)).toBeTruthy();
  });
});

describe("ConfirmCard", () => {
  const action = { type: "confirm_draft" as const, draft_id: "d1", draft_hash: "a".repeat(64), confirm_label: "Xác nhận xóa",
                   danger: true, expires_at: new Date(Date.now() + 10 * 60_000).toISOString() };

  it("sends the control with the draft it shows", () => {
    const context = ctx();
    render(<ConfirmCard action={action} ctx={context} />);
    expect(screen.getByText(/còn 10 phút/)).toBeTruthy();
    expect(screen.getByText(/Chỉ đúng nội dung ở trên/).title).toContain("aaaaaaaaaaaa");  // the draft's hash, shortened
    expect(screen.queryByRole("button", { name: /Luôn cho phép/ })).toBeNull();  // decision Q3
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận xóa (một lần)" }));
    expect(context.control).toHaveBeenCalledWith("confirm", action, "Xác nhận xóa (một lần)");
  });

  it("says Cho phép một lần for a plain draft", () => {
    render(<ConfirmCard action={{ ...action, confirm_label: "Xác nhận", danger: false }} ctx={ctx()} />);
    expect(screen.getByRole("button", { name: "Cho phép một lần" })).toBeTruthy();
  });

  it("takes a correction (a message about the draft), and cancels with one press", () => {
    const context = ctx();
    render(<ConfirmCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Sửa…" }));
    const send = screen.getByRole("button", { name: "Gửi góp ý" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Góp ý cho bản nháp"), { target: { value: "đổi sang 15h" } });
    fireEvent.click(send);
    expect(context.ask).toHaveBeenCalledWith("đổi sang 15h");
    expect(context.control).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Hủy bản nháp" }));
    expect(context.control).toHaveBeenCalledWith("cancel", action, "Hủy");
  });

  it("locks the buttons only while the turn runs, so a failed press can be repeated (F074)", () => {
    const { rerender } = render(<ConfirmCard action={action} ctx={ctx({ busy: true })} />);
    expect((screen.getByRole("button", { name: "Sửa…" }) as HTMLButtonElement).disabled).toBe(true);
    rerender(<ConfirmCard action={action} ctx={ctx({ busy: false })} />);  // the turn failed; the draft is still current
    expect((screen.getByRole("button", { name: "Xác nhận xóa (một lần)" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("has no buttons once the draft is no longer the current one", () => {
    render(<ConfirmCard action={action} ctx={ctx({ liveDraftId: "d2" })} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/đã được xử lý, thay thế hoặc hết hạn/)).toBeTruthy();
  });

  it("keeps what became of a closed draft, with its changes folded and nothing fetched", () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    const at = new Date();
    at.setHours(at.getHours(), 5, 0, 0);
    const time = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(at);
    const changes = [{ op: "add" as const, title: "Ôn Giải tích", start: "2026-12-28T19:00:00", end: "2026-12-28T21:00:00", weekly: false },
                     { op: "add" as const, title: "Ôn Vật lý", start: "2026-12-29T19:00:00", end: "2026-12-29T21:00:00", weekly: false }];
    const { container } = render(<ConfirmCard action={{ ...action, changes }} ctx={ctx({
      live: false, liveDraftId: null, closedDrafts: { d1: { draft_id: "d1", status: "done", at: at.toISOString() } } })} />);
    expect(screen.getByText(`Đã cho phép lúc ${time}`)).toBeTruthy();
    expect(screen.getByText("2 thay đổi")).toBeTruthy();
    expect(container.querySelector("details")!.open).toBe(false);
    expect(screen.getByText("Ôn Vật lý")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("says each result in its own words, and that nothing was written only when nothing was allowed", () => {
    const line = (status: ClosedDraft["status"]) => closedLine({ draft_id: "d1", status, at: "2026-12-01T15:58:00+00:00" });
    expect(line("done")).toBe("Đã cho phép lúc 22:58 ngày 01/12");  // Vietnam time, with the day when it is not today
    expect(line("unfinished")).toMatch(/^Đã cho phép lúc 22:58.*chưa làm xong/);
    expect(line("unknown")).toMatch(/^Đã cho phép lúc 22:58.*chưa rõ kết quả/);
    expect(line("cancelled")).toBe("Đã hủy lúc 22:58 ngày 01/12");
    expect(line("expired")).toBe("Đã hết hạn, chưa ghi gì");
    expect(line("replaced")).toBe("Đã thay bằng bản nháp khác, chưa ghi gì");
    for (const status of ["done", "unfinished", "unknown", "cancelled"] as const) expect(line(status)).not.toMatch(/chưa ghi gì/);
  });

  it("gives buttons again to a draft that was put aside and is open once more", () => {
    render(<ConfirmCard action={action} ctx={ctx({ closedDrafts: { d1: { draft_id: "d1", status: "replaced", at: "2026-12-01T15:58:00+00:00" } } })} />);
    expect(screen.getByRole("button", { name: "Xác nhận xóa (một lần)" })).toBeTruthy();
  });

  it("says first what is written and where, when the server gives it", () => {
    const { container, rerender } = render(<ConfirmCard action={{ ...action, effect: "Xóa 2 lịch khỏi lịch trên máy và Google Calendar" }} ctx={ctx()} />);
    expect(container.querySelector(".chat-confirm > :first-child")!.textContent).toBe("Xóa 2 lịch khỏi lịch trên máy và Google Calendar, chỉ lần này");
    rerender(<ConfirmCard action={action} ctx={ctx()} />);  // an answer saved before the field
    expect(container.querySelector(".chat-confirm-effect")).toBeNull();
  });

  it("has one primary button, the one that allows", () => {
    const { container } = render(<ConfirmCard action={action} ctx={ctx()} />);
    fireEvent.click(screen.getByRole("button", { name: "Sửa…" }));
    expect([...container.querySelectorAll(".chat-action.primary")].map(button => button.textContent)).toEqual(["Xác nhận xóa (một lần)"]);
  });

  it("locks the buttons when the draft has expired", () => {
    render(<ConfirmCard action={{ ...action, expires_at: new Date(Date.now() - 1000).toISOString() }} ctx={ctx()} />);
    expect((screen.getByRole("button", { name: "Xác nhận xóa (một lần)" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/đã hết hạn/)).toBeTruthy();
  });
});

describe("mailto", () => {
  it("writes spaces as %20, not +", () => {
    expect(mailtoHref("ctsv@hust.edu.vn", "Xin phúc tra", "Kính gửi thầy cô"))
      .toBe("mailto:ctsv@hust.edu.vn?subject=Xin%20ph%C3%BAc%20tra&body=K%C3%ADnh%20g%E1%BB%ADi%20th%E1%BA%A7y%20c%C3%B4");
  });
});
