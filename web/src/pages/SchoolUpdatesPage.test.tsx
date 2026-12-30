import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SchoolUpdatesPage } from "./SchoolUpdatesPage";

const URL_ = "https://hust.edu.vn/vi/sinh-vien/a-1.html";
const state = {
  auto: true, checked_at: null, errors: [], dropped: [], added: [], jobs: [],
  items: [{ url: URL_, title: "Thông báo học bổng", source: "Sinh viên", date: "2026-12-28", status: "", id: null, new: true },
    { url: "https://ctsv.hust.edu.vn/so-tay-sv/1/a", title: "Quy chế", source: "Công tác Sinh viên", date: "2026-12-01", status: "official", id: null, new: false }],
};
const preview = { url: URL_, title: "Thông báo học bổng", date: "2026-12-28", is_pdf: false, text: "Hạn nộp 15/01", added: false, chosen: [],
  attachments: [{ url: "https://hust.edu.vn/a.pdf", name: "Quyết định" }] };

function server() {
  const calls: { path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, body: init?.body ? JSON.parse(init.body as string) : null });
    const found = path.startsWith("/v1/ocr-tool") ? { phase: "missing", message: "", done_mb: 0, total_mb: 20 }
      : path === "/v1/school-updates/preview" ? preview : path.startsWith("/v1/school-updates") ? state : {};
    return new Response(JSON.stringify(found), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("SchoolUpdatesPage", () => {
  it("downloads the reading tool only from its button", async () => {
    const calls = server();
    render(<SchoolUpdatesPage />);
    const button = await screen.findByRole("button", { name: "Tải công cụ đọc ảnh (20 MB)" });
    expect(calls.some(call => call.path === "/v1/ocr-tool/download")).toBe(false);
    fireEvent.click(button);
    await waitFor(() => expect(calls.some(call => call.path === "/v1/ocr-tool/download")).toBe(true));
  });

  it("adds a document with the attachment the student picked, only after the click", async () => {
    const calls = server();
    render(<SchoolUpdatesPage />);
    expect(await screen.findByText("Đã có trong quy chế")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xem: Thông báo học bổng" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Quyết định/ }));
    expect(calls.some(call => call.path === "/v1/school-updates/add")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Thêm vào kho của tôi" }));
    await waitFor(() => expect(calls.find(call => call.path === "/v1/school-updates/add")?.body)
      .toEqual({ url: URL_, title: "Thông báo học bổng", attachments: ["https://hust.edu.vn/a.pdf"] }));
  });
});
