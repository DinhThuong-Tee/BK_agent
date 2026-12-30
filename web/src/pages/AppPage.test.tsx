import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { compareVersions } from "../api/about";
import { AppPage } from "./AppPage";

const ABOUT = { packaged: true, version: "0.1.0", corpus: "2026.12.29", update: null };
const UPDATES = {
  here: true, auto: true, phase: "idle", message: "", trouble: "", ready: false, version: null as string | null, notes: "", news: "- Trang «Ứng dụng»",
  done_mb: 0, total_mb: 0, next_corpus: null as string | null, checked_at: "2026-12-29T08:00:00+07:00" as string | null,
};
const COPY = { name: "bk-agent-2026-12-28-090000.zip", made_at: "2026-12-28T09:00:00+07:00", app: "0.1.0", why: "trước khi lên bản 0.2.0", files: 12, mb: 3.4 };
const DATA = { here: true, folder: "C:\\Users\\sv\\AppData\\Local\\BK-Agent", mb: { yours: 5.2, ollama: 3300, other: 0 }, copies: [COPY] };
const SOURCE = { version: "0.1.1", corpus: "2026.12.29", commit: "abc1234", committed_at: "2026-12-30T13:20:00+07:00", news: "- Trí nhớ gọn hơn" };
type Call = { method: string; path: string; body: unknown };

/** The app's answers by path; a function gives the next one. ``refuse``: paths answered with 409 and that sentence. */
function server(answers: { updates?: object | (() => object); data?: object; about?: object; published?: object; refuse?: Record<string, string> } = {}) {
  const calls: Call[] = [];
  const updates = answers.updates ?? {};
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input);
    calls.push({ method: init?.method ?? "GET", path, body: typeof init?.body === "string" ? JSON.parse(init.body) : init?.body });
    const refused = answers.refuse?.[path];
    if (refused) return new Response(JSON.stringify({ detail: refused }), { status: 409 });
    if (path === "/v1/app") return new Response(JSON.stringify({ ...ABOUT, ...answers.about }));
    if (path === "/v1/app/source") return new Response(JSON.stringify(SOURCE));
    if (path === "/v1/app/source/check") return new Response(JSON.stringify(answers.published ?? { version: "0.1.1", newer: false, notes: "" }));
    if (path === "/v1/checkup") return new Response("[]");
    if (path.startsWith("/v1/updates")) return new Response(JSON.stringify({ ...UPDATES, ...(typeof updates === "function" ? updates() : updates) }));
    if (path === "/v1/data/upload") return new Response(JSON.stringify({ ...COPY, name: "tu-tep.zip" }));
    if (path === "/v1/data") return new Response(JSON.stringify({ ...DATA, ...answers.data }));
    return new Response("{}", { status: 202 });
  });
  const sent = (path: string) => calls.filter(call => call.path === path && call.method !== "GET");
  return { calls, sent };
}
const answer = async (label: string) => fireEvent.click(await within(await screen.findByRole("dialog")).findByRole("button", { name: label }));

afterEach(() => {
  vi.restoreAllMocks();
  delete (window as { pywebview?: unknown }).pywebview;
});

describe("«Phiên bản»", () => {
  it("says which version is in use and looks for a new one when asked", async () => {
    const { sent } = server();
    render(<AppPage />);
    expect(await screen.findByText("Mới nhất")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm tra bản mới" }));
    await waitFor(() => expect(sent("/v1/updates/check")).toHaveLength(1));
    expect(screen.getByText("Trang «Ứng dụng»")).toBeTruthy();
  });

  it("follows a download until it is ready, then installs", async () => {
    const steps = [{ phase: "downloading", version: "0.2.0", done_mb: 40, total_mb: 110 }, { phase: "idle", version: "0.2.0", ready: true, notes: "- Sửa lịch" }];
    const { sent } = server({ updates: () => (steps.length > 1 ? steps.shift()! : steps[0]) });
    render(<AppPage pollMs={20} />);
    expect((await screen.findByRole("progressbar")).getAttribute("aria-valuenow")).toBe("40");
    fireEvent.click(await screen.findByRole("button", { name: "Cài và mở lại" }));
    expect(screen.getByText("Sửa lịch")).toBeTruthy();
    await waitFor(() => expect(sent("/v1/updates/install")).toHaveLength(1));
  });

  it("shows why an update did not work, and why a button was refused", async () => {
    server({ updates: { trouble: "Tệp tải về không đúng chữ ký nên app đã bỏ." }, refuse: { "/v1/updates/check": "App đang trả lời, hãy chờ." } });
    render(<AppPage pollMs={10_000} />);
    expect((await screen.findByRole("alert")).textContent).toContain("không đúng chữ ký");
    expect(screen.queryByText("Mới nhất")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm tra bản mới" }));
    expect(await screen.findByText("App đang trả lời, hãy chờ.")).toBeTruthy();
  });

  it("turns «Tự cập nhật» off", async () => {
    const { sent } = server();
    render(<AppPage />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Tự cập nhật" }));
    await waitFor(() => expect(sent("/v1/updates")[0]).toMatchObject({ method: "PUT", body: { auto: false } }));
  });

  it("warns about regulations older than six months", async () => {
    server();
    render(<AppPage now={new Date(2027, 7, 1)} />);
    expect(await screen.findByText(/đã hơn 6 tháng/)).toBeTruthy();
  });

  it("shows the version of a copy run from the repo, which does not update itself", async () => {
    server({ updates: { here: false }, about: { packaged: false, version: null }, data: { here: false } });
    render(<AppPage />);
    expect(await screen.findByText(/chạy từ mã nguồn nên không tự cập nhật/)).toBeTruthy();
    expect(await screen.findByText(/Xuất, khôi phục và xóa hết chỉ có ở bản đã cài/)).toBeTruthy();
    expect(await screen.findByText("abc1234")).toBeTruthy();
    expect(screen.getByText("Trí nhớ gọn hơn")).toBeTruthy();
    expect(screen.queryByRole("checkbox", { name: "Tự cập nhật" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Xóa hết dữ liệu" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm tra bản mới" }));
    expect(await screen.findByText("Mới nhất")).toBeTruthy();
  });

  it("tells a copy run from the repo what to run when a newer version is published", async () => {
    server({ updates: { here: false }, about: { packaged: false, version: null }, published: { version: "0.2.0", newer: true, notes: "- Sửa lịch" } });
    render(<AppPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Kiểm tra bản mới" }));
    expect(await screen.findByText("Có bản 0.2.0")).toBeTruthy();
    expect(screen.getByText("Sửa lịch")).toBeTruthy();
    expect(screen.getByText("git pull --ff-only github main")).toBeTruthy();
  });
});

describe("«Dữ liệu của bạn»", () => {
  it("shows what takes space, without the empty kinds", async () => {
    server();
    render(<AppPage />);
    expect(await screen.findByText("3,3 GB", { selector: "dd" })).toBeTruthy();
    expect(screen.getByText("5,2 MB")).toBeTruthy();
    expect(screen.getByText("Trước khi lên bản 0.2.0, 3,4 MB")).toBeTruthy();
    expect(screen.queryByText("Nhật ký và tệp khác")).toBeNull();
    expect(screen.getByRole("link", { name: "Xuất ra tệp ZIP" }).getAttribute("href")).toBe("/v1/data/export");
  });

  it("puts a kept copy back only after a yes", async () => {
    const { sent } = server();
    render(<AppPage />);
    fireEvent.click(await screen.findByRole("button", { name: /^Khôi phục bản lúc/ }));
    await answer("Hủy");
    expect(sent("/v1/data/restore")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: /^Khôi phục bản lúc/ }));
    await answer("Khôi phục và mở lại");
    await waitFor(() => expect(sent("/v1/data/restore")[0]?.body).toEqual({ name: COPY.name }));
    expect(await screen.findByText(/đang đóng rồi tự mở lại/)).toBeTruthy();
  });

  it("reads a chosen file before asking", async () => {
    const { sent } = server();
    render(<AppPage />);
    const file = new File(["PK"], "BK-Agent-2026-12-28.zip", { type: "application/zip" });
    fireEvent.change(await screen.findByLabelText("Tệp sao lưu"), { target: { files: [file] } });
    await answer("Khôi phục và mở lại");
    await waitFor(() => expect(sent("/v1/data/restore")[0]?.body).toEqual({ name: "tu-tep.zip" }));
    expect(sent("/v1/data/upload")[0].body).toBe(file);
  });

  it("does not ask about a file that is not a copy", async () => {
    const { sent } = server({ refuse: { "/v1/data/upload": "Tệp này không phải bản sao lưu của BK-Agent." } });
    render(<AppPage />);
    fireEvent.change(await screen.findByLabelText("Tệp sao lưu"), { target: { files: [new File(["x"], "anh.zip")] } });
    expect(await screen.findByText("Tệp này không phải bản sao lưu của BK-Agent.")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(sent("/v1/data/restore")).toHaveLength(0);
  });

  it("deletes everything only after a yes, and says why it could not", async () => {
    const { sent } = server({ refuse: { "/v1/data/erase": "App đang trả lời một câu hỏi." } });
    render(<AppPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xóa hết dữ liệu" }));
    expect(sent("/v1/data/erase")).toHaveLength(0);
    await answer("Xóa hết và mở lại");
    expect(await screen.findByText("App đang trả lời một câu hỏi.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Xóa hết dữ liệu" })).toHaveProperty("disabled", false);
  });

  it("saves through the window's own dialog in the desktop app", async () => {
    const save_backup = vi.fn(async () => ({ path: "", error: "Ổ đĩa đã đầy." }));
    (window as { pywebview?: unknown }).pywebview = { api: { open_external: vi.fn(), save_text: vi.fn(), save_backup } };
    server();
    render(<AppPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xuất ra tệp ZIP" }));
    expect(await screen.findByText("Ổ đĩa đã đầy.")).toBeTruthy();
    expect(save_backup).toHaveBeenCalledOnce();
  });
});

describe("compareVersions", () => {
  it("compares numbers, not text", () => {
    expect(compareVersions("0.10.0", "0.9.0")).toBeGreaterThan(0);
    expect(compareVersions("0.2.0", "0.2.0")).toBe(0);
    expect(compareVersions("1.0", "1.0.1")).toBeLessThan(0);
  });
});
