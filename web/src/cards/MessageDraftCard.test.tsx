import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MessageDraftCard, plainAddress, schoolAddress } from "./MessageDraftCard";
import type { CardContext } from "./types";

const ACTION = { type: "student_message_draft" as const, to: "", subject: "Xin hẹn gặp", body: "Kính gửi thầy" };
const STATUS = { enabled: true, limits: { max_files: 3, max_total_bytes: 5_000_000 },
  providers: [{ id: "gmail", label: "Gmail", configured: true, connected: true, account: "sv@sis.hust.edu.vn", school_account: true }] };
const PLAN = { plan_id: "p1", nonce: "n1", from: "sv@sis.hust.edu.vn", provider: "Gmail", to: "an@hust.edu.vn",
               subject: "Xin hẹn gặp", body: "Kính gửi thầy", attachments: [], summary: "Gửi 1 thư do bạn soạn", expires_in: 600 };
const ctx = { live: true, liveDraftId: null, busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), openTelegram: vi.fn() } satisfies CardContext;

function server(routes: Record<string, unknown>) {
  const calls: { key: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const key = `${init?.method ?? "GET"} ${String(input)}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const reply = routes[key];
    return reply === undefined ? new Response('{"detail": "Không có"}', { status: 404 }) : new Response(JSON.stringify(reply));
  });
  return calls;
}
afterEach(() => vi.restoreAllMocks());

describe("MessageDraftCard", () => {
  it("needs one plain address before the preview", () => {
    server({});
    render(<MessageDraftCard action={ACTION} ctx={ctx} />);
    fireEvent.change(screen.getByLabelText("Người nhận *"), { target: { value: "a@hust.edu.vn, b@hust.edu.vn" } });
    fireEvent.submit(screen.getByRole("button", { name: "Xem trước email" }).closest("form")!);
    expect(screen.getByRole("status").textContent).toContain("đúng một địa chỉ email");
    expect(screen.queryByRole("link", { name: "Mở ứng dụng email" })).toBeNull();
  });

  it("previews an address outside the school with a warning", () => {
    server({ "GET /v1/student-requests/mail/status": { enabled: false, providers: [], limits: {} } });
    render(<MessageDraftCard action={{ ...ACTION, to: "ban@gmail.com" }} ctx={ctx} />);
    fireEvent.click(screen.getByRole("button", { name: "Xem trước email" }));
    expect(screen.getByRole("link", { name: "Mở ứng dụng email" }).getAttribute("href")).toContain("mailto:ban@gmail.com");
    expect(screen.getByText(/không thuộc email của Trường/)).toBeTruthy();
  });

  it("sends the edited text only after Xác nhận gửi, with no attachments", async () => {
    const calls = server({ "GET /v1/student-requests/mail/status": STATUS, "POST /v1/student-requests/mail/prepare-message": PLAN,
                           "POST /v1/student-requests/mail/confirm": { sent_at: "10:00 04/12/2026", from: PLAN.from, to: PLAN.to } });
    render(<MessageDraftCard action={ACTION} ctx={ctx} />);
    fireEvent.change(screen.getByLabelText("Người nhận *"), { target: { value: "an@hust.edu.vn" } });
    fireEvent.click(screen.getByRole("button", { name: "Xem trước email" }));
    expect(screen.getByRole("link", { name: "Mở ứng dụng email" }).getAttribute("href")).toContain("mailto:an@hust.edu.vn");
    expect(screen.queryByText(/Đính kèm ảnh/)).toBeNull();  // no file field: a free email has no attachments
    const summary = screen.getByLabelText("Tóm tắt email");  // the summary over the body
    expect(summary.textContent).toContain("Tớian@hust.edu.vn");
    expect(summary.textContent).toContain("Đính kèmkhông có");
    fireEvent.click(await screen.findByRole("button", { name: "Chuẩn bị gửi" }));
    fireEvent.click(await screen.findByRole("button", { name: "Xác nhận gửi tới an@hust.edu.vn" }));
    await screen.findByText(/Đã gửi lúc 10:00 04\/12\/2026/);
    expect(calls.find(call => call.key === "POST /v1/student-requests/mail/prepare-message")?.body)
      .toEqual({ to: "an@hust.edu.vn", subject: "Xin hẹn gặp", body: "Kính gửi thầy", provider: "gmail" });
  });

  it("closes the preview when the student edits again", () => {
    server({ "GET /v1/student-requests/mail/status": { enabled: false, providers: [], limits: {} } });
    render(<MessageDraftCard action={{ ...ACTION, to: "an@hust.edu.vn" }} ctx={ctx} />);
    fireEvent.click(screen.getByRole("button", { name: "Xem trước email" }));
    fireEvent.click(screen.getByRole("button", { name: "Sửa nội dung" }));
    expect(screen.queryByRole("link", { name: "Mở ứng dụng email" })).toBeNull();
    expect((screen.getByLabelText("Tiêu đề *") as HTMLInputElement).value).toBe("Xin hẹn gặp");
  });

  it("checks addresses like the server", () => {
    expect(plainAddress("ban@gmail.com") && !plainAddress("ban@gmail") && !plainAddress("a b@x.com")).toBe(true);
    expect(schoolAddress("a@hust.edu.vn") && schoolAddress("a@sis.hust.edu.vn")).toBe(true);
    expect(schoolAddress("a@hust.edu.vn.evil.com") || schoolAddress("a@nothust.edu.vn") || schoolAddress("A <a@hust.edu.vn>")).toBe(false);
  });
});
