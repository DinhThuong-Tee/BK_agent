import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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

  it("turns the memory off", async () => {
    const calls = server();
    render(<MemorySection />);
    fireEvent.click(await screen.findByRole("checkbox", { name: /Bật bộ nhớ/ }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/v1/memory/settings", method: "PUT", body: { enabled: false, review_every: 10 } }));
  });
});
