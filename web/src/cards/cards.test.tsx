import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mailtoHref } from "../api/studentRequests";
import { ConfirmCard } from "./ConfirmCard";
import { ActionCard, CARDS } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: "d1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), openTelegram: vi.fn(), ...extra });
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

  it("is closed when replayed from history", () => {
    const context = ctx({ live: false });
    render(<ActionCard action={action} ctx={context} />);
    expect((screen.getByRole("button", { name: "Vẫn tạo" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("ConfirmCard", () => {
  const action = { type: "confirm_draft" as const, draft_id: "d1", draft_hash: "a".repeat(64), confirm_label: "Xác nhận xóa",
                   danger: true, expires_at: new Date(Date.now() + 10 * 60_000).toISOString() };

  it("sends the control with the draft it shows", () => {
    const context = ctx();
    render(<ConfirmCard action={action} ctx={context} />);
    expect(screen.getByText(/còn 10 phút/)).toBeTruthy();
    expect(screen.getByText("aaaaaaaaaaaa")).toBeTruthy();  // the draft's hash, shortened
    expect(screen.queryByRole("button", { name: /Luôn cho phép/ })).toBeNull();  // decision Q3
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận xóa (một lần)" }));
    expect(context.control).toHaveBeenCalledWith("confirm", action, "Xác nhận xóa (một lần)");
  });

  it("says Cho phép một lần for a plain draft", () => {
    render(<ConfirmCard action={{ ...action, confirm_label: "Xác nhận", danger: false }} ctx={ctx()} />);
    expect(screen.getByRole("button", { name: "Cho phép một lần" })).toBeTruthy();
  });

  it("rejects with feedback (a message about the draft) or just cancels", () => {
    const context = ctx();
    render(<ConfirmCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Từ chối và góp ý" }));
    const send = screen.getByRole("button", { name: "Gửi góp ý" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Góp ý cho bản nháp"), { target: { value: "đổi sang 15h" } });
    fireEvent.click(send);
    expect(context.ask).toHaveBeenCalledWith("đổi sang 15h");
    expect(context.control).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Từ chối và góp ý" }));
    fireEvent.click(screen.getByRole("button", { name: "Chỉ hủy bản nháp" }));
    expect(context.control).toHaveBeenCalledWith("cancel", action, "Hủy");
  });

  it("locks the buttons only while the turn runs, so a failed press can be repeated (F074)", () => {
    const { rerender } = render(<ConfirmCard action={action} ctx={ctx({ busy: true })} />);
    expect((screen.getByRole("button", { name: "Từ chối và góp ý" }) as HTMLButtonElement).disabled).toBe(true);
    rerender(<ConfirmCard action={action} ctx={ctx({ busy: false })} />);  // the turn failed; the draft is still current
    expect((screen.getByRole("button", { name: "Xác nhận xóa (một lần)" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("has no buttons once the draft is no longer the current one", () => {
    render(<ConfirmCard action={action} ctx={ctx({ liveDraftId: "d2" })} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/đã được xử lý, thay thế hoặc hết hạn/)).toBeTruthy();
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
