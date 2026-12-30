import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemorySection, type MemoryState } from "./MemorySection";

const STATE: MemoryState = {
  enabled: true, review_every: 10,
  stores: {
    user: { entries: ["Tên gọi: Thượng"], usage: "1% — 15/1,400 ký tự", limit: 1400 },
    memory: { entries: [], usage: "0% — 0/2,200 ký tự", limit: 2200 },
  },
  pending: [{ id: "p1", target: "user", operation: { action: "remove", old_text: "Thượng" }, matched_entry: "Tên gọi: Thượng" }],
};

function server() {
  const calls: { url: string; method: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url: String(input), method: init?.method ?? "GET", body });
    if (String(input).endsWith("/v1/memory/user")) {
      const entries = (body as { entries: string[] }).entries;
      return new Response(JSON.stringify({ ...STATE, stores: { ...STATE.stores, user: { ...STATE.stores.user, entries } } }));
    }
    return new Response(JSON.stringify(STATE));
  });
  return calls;
}

afterEach(() => { vi.restoreAllMocks(); });

describe("MemorySection", () => {
  it("lists what is remembered, adds and removes entries, and decides a proposal", async () => {
    const calls = server();
    render(<MemorySection />);
    expect(await screen.findByText("Tên gọi: Thượng", { selector: "li > span" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Thêm vào Về bạn"), { target: { value: "Học K68" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Thêm" })[0]);
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/user", method: "PUT", body: { entries: ["Tên gọi: Thượng", "Học K68"] } }));
    fireEvent.click(await screen.findByRole("button", { name: "Xóa: Tên gọi: Thượng" }));
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ entries: ["Học K68"] }));
    fireEvent.click(screen.getByRole("button", { name: "Bỏ" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/pending/p1", method: "POST", body: { approve: false } }));
  });

  it("shows an addition that waits (a turn with a file) by its text, and approves it", async () => {
    const calls: { url: string; body?: unknown }[] = [];
    const state = { ...STATE, pending: [{ id: "p2", target: "user", operation: { action: "add", content: "Học K68" }, matched_entry: null }] };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(state));
    });
    render(<MemorySection />);
    expect(await screen.findByText("Thêm: «Học K68»")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Áp dụng" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/pending/p2", body: { approve: true } }));
  });

  it("shows the changes proposed for one lesson as choices of one card", async () => {
    const calls: { url: string; body?: unknown }[] = [];
    const item = (id: string, content: string, matched_entry = "Tổng giờ phải khớp.") =>
      ({ id, skill: "exam-planning", name: "Kế hoạch ôn thi", operation: { action: "patch", content }, matched_entry });
    const state = { ...STATE, pending: [], skills: { lessons: [], pending: [item("a", "Tối đa 3 giờ."), item("b", "Có buổi dự phòng."), item("c", "Nghỉ 15 phút.", "Nghỉ 10 phút.")] } };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(state));
    });
    render(<MemorySection />);
    expect(await screen.findByText(/Có 2 đề xuất, chọn một/)).toBeTruthy();
    expect(screen.getByText(/«Nghỉ 10 phút\.»/)).toBeTruthy();
    const group = within(screen.getByRole("list", { name: "Đề xuất cho bài học của Kế hoạch ôn thi" }));
    fireEvent.click(group.getAllByRole("button", { name: "Áp dụng" })[1]);
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/skills/pending/b", body: { approve: true } }));
  });

  it("lists a project's own notes and saves them to that project", async () => {
    const calls: { url: string; method: string; body?: unknown }[] = [];
    const state = { ...STATE, pending: [], projects: [{ id: "p-1", name: "giải tích 1", entries: ["[Học tập] 04/12/2026: đã hỏi triết học"],
                                                       usage: "1% — 37/2,200 ký tự", limit: 2200 }] };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(state));
    });
    render(<MemorySection />);
    expect(await screen.findByRole("heading", { name: /Dự án «giải tích 1»/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xóa: [Học tập] 04/12/2026: đã hỏi triết học" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/project/p-1", method: "PUT", body: { entries: [] } }));
  });

  it("shows the skills' lessons, the dream diary and the blocks, and dreams on request", async () => {
    const calls: { url: string; method: string; body?: unknown }[] = [];
    const state = { ...STATE, pending: [], skill_learning: true, dreaming: true,
      skills: { lessons: [{ skill: "student-qa", name: "Hỏi đáp quy chế", entries: ["Khi trả lời, nêu kết luận trước."], usage: "32/1,200" }], pending: [] },
      dreams: { last_run_at: 1_797_000_000, last_outcome: "done", diary: "## 18/12/2026\nĐã gộp ghi chú." },
      guardrails: [{ at: 1_797_000_000, kind: "untrusted:read_file", categories: ["prompt_injection"] }] };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(String(input).endsWith("/dream") ? { ...state, dream: { status: "empty" } } : state));
    });
    render(<MemorySection />);
    expect(await screen.findByText(/Đã gộp ghi chú/)).toBeTruthy();
    expect(screen.getByText(/Dữ liệu đọc vào có chèn lệnh/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xóa: Khi trả lời, nêu kết luận trước." }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/skills/student-qa", method: "PUT", body: { entries: [] } }));
    fireEvent.click(screen.getByRole("button", { name: "Mơ ngay" }));
    expect(await screen.findByText("Không có tin nhắn mới để mơ.")).toBeTruthy();
  });

  it("puts the newest notes on top, and saves them in the order they were written", async () => {
    const calls: { url: string; body?: unknown }[] = [];
    const entries = ["n1", "n2", "n3", "n4", "n5", "n6", "n7"];
    const state = { ...STATE, stores: { ...STATE.stores, memory: { ...STATE.stores.memory, entries } } };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(state));
    });
    render(<MemorySection />);
    const list = await screen.findByRole("list", { name: "Ghi chú của BK-Agent" });
    const shown = () => within(list).getAllByRole("listitem").map(item => item.querySelector("span")!.textContent);
    expect(shown()).toEqual(["n7", "n6", "n5", "n4", "n3", "n2"]);
    fireEvent.click(screen.getByRole("button", { name: "Xem tất cả 7 mục" }));
    expect(shown()).toEqual(["n7", "n6", "n5", "n4", "n3", "n2", "n1"]);
    fireEvent.click(screen.getByRole("button", { name: "Xóa: n7" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/memory", body: { entries: ["n1", "n2", "n3", "n4", "n5", "n6"] } }));
  });

  it("starts closed, and says there that proposals wait", async () => {
    server();
    const { container } = render(<MemorySection />);
    expect(await screen.findByText("1 đề xuất chờ bạn duyệt")).toBeTruthy();
    expect(container.querySelectorAll("details.fold").length).toBeGreaterThan(3);
    expect(container.querySelectorAll("details.fold[open]").length).toBe(0);
  });

  it("turns the memory off", async () => {
    const calls = server();
    render(<MemorySection />);
    fireEvent.click(await screen.findByRole("checkbox", { name: /Bật bộ nhớ/ }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/settings", method: "PUT", body: { enabled: false, review_every: 10 } }));
  });
});
