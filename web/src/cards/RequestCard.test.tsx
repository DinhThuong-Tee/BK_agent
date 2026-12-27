import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RequestCard } from "./RequestCard";
import type { CardContext } from "./types";

const TEMPLATE = {
  id: "phuc-tra", title: "Đơn phúc tra", kind: "email", recipient_name: "Phòng Đào tạo", recipient_email: "dt@hust.edu.vn",
  fields: [{ name: "student_id", label: "MSSV", required: true }],
  source: { title: "Bảng thủ tục", url: "https://ctt.hust.edu.vn/thu-tuc" },
};
const DRAFT = { kind: "email", to: "dt@hust.edu.vn", recipient_name: "Phòng Đào tạo", subject: "Xin phúc tra", body: "Kính gửi" };
const PLAN = { plan_id: "p1", nonce: "n1", from: "sv@sis.hust.edu.vn", provider: "Gmail", to: "dt@hust.edu.vn",
               subject: "Xin phúc tra", body: "Kính gửi", attachments: [], summary: "Gửi 1 thư", expires_in: 600 };
const ctx = { live: true, liveDraftId: null, busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn() } satisfies CardContext;

type Reply = unknown | ((init?: RequestInit) => Response);
function server(routes: Record<string, Reply>) {
  const calls: { key: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const key = `${init?.method ?? "GET"} ${String(input)}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const reply = routes[key];
    if (typeof reply === "function") return (reply as (init?: RequestInit) => Response)(init);
    return reply === undefined ? new Response('{"detail": "Không có"}', { status: 404 }) : new Response(JSON.stringify(reply));
  });
  return calls;
}
afterEach(() => vi.restoreAllMocks());

async function previewDraft() {
  render(<RequestCard action={{ type: "student_request_form", template_id: "phuc-tra" }} ctx={ctx} />);
  fireEvent.change(await screen.findByLabelText("MSSV *"), { target: { value: "20221234" } });
  fireEvent.click(screen.getByRole("button", { name: "Xem trước email" }));
  return screen.findByText("Kính gửi");
}

describe("RequestCard", () => {
  it("drafts on the server and offers the mail app with the server's text", async () => {
    const calls = server({ "GET /v1/student-requests": { templates: [TEMPLATE] }, "POST /v1/student-requests/draft": DRAFT,
                           "GET /v1/student-requests/mail/status": { enabled: false, providers: [], limits: {} } });
    await previewDraft();
    expect(calls.find(call => call.key === "POST /v1/student-requests/draft")?.body)
      .toEqual({ template_id: "phuc-tra", fields: { student_id: "20221234" } });
    expect(screen.getByRole("link", { name: "Mở ứng dụng email" }).getAttribute("href"))
      .toBe("mailto:dt@hust.edu.vn?subject=Xin%20ph%C3%BAc%20tra&body=K%C3%ADnh%20g%E1%BB%ADi");
    fireEvent.click(screen.getByRole("button", { name: "Sửa nội dung" }));
    expect((screen.getByLabelText("MSSV *") as HTMLInputElement).value).toBe("20221234");  // the typed values stay
    expect(screen.getByRole("link", { name: "Bảng thủ tục" }).getAttribute("href")).toBe("https://ctt.hust.edu.vn/thu-tuc");
  });

  it("sends only after Xác nhận gửi on the reviewed plan, and lets the student retry a failed prepare", async () => {
    let prepareFails = true;
    const calls = server({
      "GET /v1/student-requests": { templates: [TEMPLATE] }, "POST /v1/student-requests/draft": DRAFT,
      "GET /v1/student-requests/mail/status": { enabled: true, limits: { max_files: 3, max_total_bytes: 5_000_000 },
        providers: [{ id: "gmail", label: "Gmail", configured: true, connected: true, account: "sv@sis.hust.edu.vn", school_account: true }] },
      "POST /v1/student-requests/mail/prepare": () => (prepareFails
        ? new Response('{"detail": "Hộp thư tạm thời không phản hồi."}', { status: 502 }) : new Response(JSON.stringify(PLAN))),
      "POST /v1/student-requests/mail/confirm": { sent_at: "10:00 18/11/2026", from: PLAN.from, to: PLAN.to },
    });
    await previewDraft();
    const prepare = await screen.findByRole("button", { name: "Chuẩn bị gửi" });
    fireEvent.click(prepare);
    expect(await screen.findByText("Hộp thư tạm thời không phản hồi.")).toBeTruthy();
    await waitFor(() => expect((prepare as HTMLButtonElement).disabled).toBe(false));
    prepareFails = false;
    fireEvent.click(prepare);
    const send = await screen.findByRole("button", { name: "Xác nhận gửi tới dt@hust.edu.vn" });
    const primary = () => [...document.querySelectorAll("form:not([hidden]) .chat-action.primary, .chat-request-preview .chat-action.primary")];
    expect(primary()).toEqual([send]);  // «Chuẩn bị gửi», «Hủy», «Ngắt kết nối» step back once the plan is there
    expect(calls.some(call => call.key.endsWith("/mail/confirm"))).toBe(false);
    fireEvent.click(send);
    expect(await screen.findByText(/Đã gửi lúc 10:00 18\/11\/2026/)).toBeTruthy();
    expect(calls.find(call => call.key.endsWith("/mail/confirm"))?.body).toEqual({ plan_id: "p1", nonce: "n1" });
  });

  it("drops a plan whose sending failed: it is single-use, so Xác nhận gửi does not come back (F050)", async () => {
    server({
      "GET /v1/student-requests": { templates: [TEMPLATE] }, "POST /v1/student-requests/draft": DRAFT,
      "GET /v1/student-requests/mail/status": { enabled: true, limits: { max_files: 3, max_total_bytes: 5_000_000 },
        providers: [{ id: "gmail", label: "Gmail", configured: true, connected: true, account: "sv@sis.hust.edu.vn", school_account: true }] },
      "POST /v1/student-requests/mail/prepare": PLAN,
      "POST /v1/student-requests/mail/confirm": () => new Response('{"detail": "Có thể thư đã được gửi."}', { status: 502 }),
    });
    await previewDraft();
    fireEvent.click(await screen.findByRole("button", { name: "Chuẩn bị gửi" }));
    fireEvent.click(await screen.findByRole("button", { name: "Xác nhận gửi tới dt@hust.edu.vn" }));
    expect(await screen.findByText(/Có thể thư đã được gửi\. Bản xác nhận này đã dùng/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Xác nhận gửi tới dt@hust.edu.vn" })).toBeNull();
  });
});
