import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SchoolUpdatesPage } from "./SchoolUpdatesPage";

const URL_ = "https://hust.edu.vn/vi/sinh-vien/a-1.html";
const state = {
  auto: true, checked_at: null, errors: [], dropped: [], added: [], jobs: [],
  items: [{ url: URL_, title: "Thông báo học bổng", source: "Sinh viên", date: "2026-12-28", status: "", id: null, new: true },
    { url: "https://ctsv.hust.edu.vn/so-tay-sv/1/a", title: "Quy chế", source: "Công tác Sinh viên", date: "2026-12-01", status: "official", id: null, new: false }],
};
const preview = { url: URL_, title: "Thông báo học bổng", date: "2026-12-28", is_pdf: false, text: "Hạn nộp 15/01", added: false, chosen: ["https://hust.edu.vn/a.pdf"],
  attachments: [{ url: "https://hust.edu.vn/a.pdf", name: "Quyết định" }] };

function server(shown: object = state) {
  const calls: { path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, body: init?.body ? JSON.parse(init.body as string) : null });
    const found = path.startsWith("/v1/sources/") ? { passages: [], after: 0 } : path.startsWith("/v1/ocr-tool") ? { phase: "missing", message: "", done_mb: 0, total_mb: 20 }
      : path === "/v1/school-updates/preview" ? preview : path.startsWith("/v1/school-updates") ? shown : {};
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

  it("ticks every attachment, and adds the document without the one the student left out, only after the click", async () => {
    const calls = server();
    render(<SchoolUpdatesPage />);
    expect(await screen.findByText("Đã có trong quy chế")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xem: Thông báo học bổng" }));
    const file = await screen.findByRole<HTMLInputElement>("checkbox", { name: /Quyết định/ });
    expect(file.checked).toBe(true);
    fireEvent.click(file);
    expect(calls.some(call => call.path === "/v1/school-updates/add")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Thêm vào kho của tôi" }));
    await waitFor(() => expect(calls.find(call => call.path === "/v1/school-updates/add")?.body)
      .toEqual({ url: URL_, title: "Thông báo học bổng", attachments: [] }));
  });

  it("adds one item from its row, and all of them only after the confirmation, with every attachment", async () => {
    const calls = server();
    render(<SchoolUpdatesPage />);
    const added = () => calls.filter(call => call.path === "/v1/school-updates/add").map(call => call.body);
    const one = { url: URL_, title: "Thông báo học bổng" };  // no list: every file
    fireEvent.click(await screen.findByRole("button", { name: "Thêm: Thông báo học bổng" }));
    await waitFor(() => expect(added()).toEqual([one]));
    fireEvent.click(screen.getByRole("button", { name: "Thêm tất cả (1)" }));
    expect(added()).toHaveLength(1);
    fireEvent.click(await screen.findByRole("button", { name: "Thêm", hidden: true }));
    await waitFor(() => expect(added()).toEqual([one, one]));
  });

  it("adds only what the last check brought with «Thêm bài mới»", async () => {
    const old = { url: "https://hust.edu.vn/cu", title: "Bài cũ", source: "Sinh viên", date: "2026-11-01", status: "", id: null, new: false };
    const calls = server({ ...state, items: [...state.items, old] });
    render(<SchoolUpdatesPage />);
    expect(await screen.findByRole("button", { name: "Thêm tất cả (2)" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Thêm bài mới (1)" }));
    fireEvent.click(await screen.findByRole("button", { name: "Thêm", hidden: true }));
    await waitFor(() => expect(calls.filter(call => call.path === "/v1/school-updates/add").map(call => (call.body as { url: string }).url))
      .toEqual([URL_]));
  });

  it("reads a document of the corpus in a popup, with the original as a link", async () => {
    const added = { id: "u-0123456789abcdef", url: URL_, title: "Học bổng đã thêm", date: "2026-12-28", added: "2026-12-31", scanned: false, attachments: ["Quyết định"],
      unread: [{ name: "Danh sách", url: "https://hust.edu.vn/b.pdf", why: "Tệp có thể cần đăng nhập." }] };
    const calls = server({ ...state, added: [added] });
    render(<SchoolUpdatesPage />);
    fireEvent.click(await screen.findByRole("button", { name: /^Học bổng đã thêm.*1 tệp đính kèm · 1 tệp chưa đọc được/ }));
    expect(screen.getByText(/Tệp có thể cần đăng nhập/)).toBeTruthy();
    await waitFor(() => expect(calls.some(call => call.path.startsWith("/v1/sources/document?source=kb_user__u-0123456789abcdef_01.md"))).toBe(true));
    expect(screen.getByRole("link", { name: "Bản gốc ↗", hidden: true }).getAttribute("href")).toBe(URL_);
  });

  it("lists and adds only the chosen source", async () => {
    const other = { url: "https://hust.edu.vn/cu", title: "Bài đào tạo", source: "Đào tạo", date: "2026-11-01", status: "", id: null, new: false };
    server({ ...state, items: [...state.items, other] });
    render(<SchoolUpdatesPage />);
    expect(await screen.findByRole("button", { name: "Thêm tất cả (2)" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Đào tạo 1" })).toBeNull();
    const find = screen.getByRole("button", { name: "Tìm và lọc bài mới đăng" });
    fireEvent.click(find);
    fireEvent.click(screen.getByRole("button", { name: "Đào tạo 1" }));
    expect(screen.getByRole("button", { name: "Thêm tất cả (1)" })).toBeTruthy();
    expect(screen.queryByText("Thông báo học bổng")).toBeNull();
    fireEvent.click(find);  // closed: nothing hidden filters the list
    expect(screen.getByRole("button", { name: "Thêm tất cả (2)" })).toBeTruthy();
  });

  it("filters the student's own documents by title and source", async () => {
    const mine = (id: string, title: string) => ({ id, url: URL_, title, date: "2026-12-28", added: "2026-12-31", scanned: false, attachments: [], unread: [] });
    server({ ...state, added: [mine("u-1", "Học bổng của tôi"), mine("u-2", "Bài ngoài danh sách")],
      items: [{ ...state.items[0], status: "added", id: "u-1" }, state.items[1]] });
    render(<SchoolUpdatesPage />);
    const row = () => [screen.queryByRole("button", { name: /^Học bổng của tôi/ }), screen.queryByRole("button", { name: /^Bài ngoài danh sách/ })].map(Boolean);
    fireEvent.click(await screen.findByRole("button", { name: "Tìm và lọc trong kho" }));
    fireEvent.click(screen.getByRole("button", { name: "Khác 1" }));
    expect(row()).toEqual([false, true]);
    fireEvent.click(screen.getAllByRole("button", { name: "Tất cả 2" })[0]);
    fireEvent.change(screen.getByRole("searchbox", { name: "Lọc trong kho theo tiêu đề" }), { target: { value: "hoc bong" } });
    expect(row()).toEqual([true, false]);
  });

  it("reads the files of the documents added before, only after the confirmation", async () => {
    const mine = (id: string, title: string, old: boolean) => ({ id, url: `https://hust.edu.vn/${id}`, title, date: "2026-12-28", added: "2026-12-31", scanned: false, attachments: [], unread: [], old });
    const calls = server({ ...state, added: [mine("u-1", "Bài cũ", true), mine("u-2", "Bài đã đọc tệp", false), mine("u-3", "Bài đang đọc", true)],
      jobs: [{ url: "https://hust.edu.vn/u-3", title: "Bài đang đọc", state: "reading", message: "" }] });
    render(<SchoolUpdatesPage />);
    const added = () => calls.filter(call => call.path === "/v1/school-updates/add").map(call => call.body);
    fireEvent.click(await screen.findByRole("button", { name: "Đọc tệp đính kèm (1)" }));
    expect(added()).toEqual([]);
    fireEvent.click(await screen.findByRole("button", { name: "Đọc", hidden: true }));
    await waitFor(() => expect(added()).toEqual([{ url: "https://hust.edu.vn/u-1", title: "Bài cũ" }]));
  });

  it("names the next document while the queue rests between two", async () => {
    server({ ...state, jobs: [{ url: URL_, title: "Bài đang đợi", state: "waiting", message: "Đang chờ…" },
      { url: "https://hust.edu.vn/b", title: "Bài sau nữa", state: "waiting", message: "Đang chờ…" }] });
    render(<SchoolUpdatesPage />);
    expect(await screen.findByText("Bài đang đợi")).toBeTruthy();
    expect(screen.queryByText("Bài sau nữa")).toBeNull();
  });
});
