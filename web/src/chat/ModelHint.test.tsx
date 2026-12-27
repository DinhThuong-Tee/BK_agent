import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ModelHint, setupLabel, type Readiness } from "./ModelHint";

const readiness = (value: Partial<Readiness>): Readiness => ({ router: true, ready: false, default_is_ollama: true, ollama: null, ...value });
const idle = { phase: "idle", message: "", percent: null };

/** GET /v1/models/status answers ``status``; the setup job answers ``jobs`` in turn. */
function server(status: Readiness, jobs: unknown[] = [idle]) {
  const posts: unknown[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url === "/v1/models/status") return new Response(JSON.stringify(status));
    if (url === "/v1/models/ollama/setup" && init?.method === "POST") {
      posts.push(JSON.parse(String(init.body)));
      return new Response(JSON.stringify({ phase: "starting", message: "Đang kiểm tra Ollama…", percent: null }));
    }
    if (url === "/v1/models/ollama/setup") return new Response(JSON.stringify(jobs.length > 1 ? jobs.shift() : jobs[0]));
    return new Response("{}", { status: 404 });
  });
  return posts;
}

afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); });

describe("ModelHint", () => {
  it("says nothing when a model can answer", async () => {
    server(readiness({ ready: true }));
    const { container } = render(<ModelHint />);
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });

  it("shows the progress of an Ollama download the student started, with no button while it runs", async () => {
    server(readiness({ ollama: { state: "missing", models: [] } }),
           [{ phase: "pulling", message: "Đang tải model qwen2.5:7b…", percent: 42 }]);
    render(<ModelHint />);
    expect(await screen.findByText("Ollama chưa sẵn sàng")).toBeTruthy();
    expect(await screen.findByText(/Đang tải model qwen2.5:7b… 42%/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tải về Ollama" })).toBeNull();
  });

  it("downloads nothing by itself: on a fresh install it asks for a key or Ollama in the settings", async () => {
    const posts = server(readiness({ default_is_ollama: false }));
    render(<ModelHint />);
    expect(await screen.findByText(/thêm key API của một model, hoặc tải Ollama về máy/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tải về Ollama" })).toBeNull();
    expect(posts).toEqual([]);
  });

  it("offers Thử lại after a failed install, without a confirm", async () => {
    const posts = server(readiness({ ollama: { state: "missing", models: [] } }),
                         [{ phase: "failed", message: "Chưa cài được Ollama.", percent: null }]);
    render(<ModelHint />);
    fireEvent.click(await screen.findByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(posts).toEqual([{}]));
    expect(document.querySelector(".bk-confirm")).toBeNull();
  });

  it("points to the settings page when the default is another model that cannot answer", async () => {
    server(readiness({ default_is_ollama: false }));
    render(<ModelHint />);
    expect(await screen.findByText("Chưa có model AI để trả lời")).toBeTruthy();
    const open = screen.getByRole("link", { name: "Mở Cài đặt model" });
    expect(open.getAttribute("href")).toBe("/settings/models");
    expect(open.className).toContain("primary");
  });

  it("tells the page the status also when the hint was hidden", async () => {
    localStorage.setItem("bk-model-hint-hidden", "1");
    server(readiness({ default_is_ollama: false }));
    const onStatus = vi.fn();
    const { container } = render(<ModelHint onStatus={onStatus} />);
    await waitFor(() => expect(onStatus).toHaveBeenCalledWith(expect.objectContaining({ ready: false })));
    expect(container.textContent).toBe("");
  });

  it("names the button for each Ollama state", () => {
    expect(setupLabel({ state: "missing", models: [] })).toBe("Tải về Ollama");
    expect(setupLabel({ state: "not_running", models: [] })).toBe("Mở Ollama");
    expect(setupLabel({ state: "no_model", models: [] })).toBe("Tải model");
    expect(setupLabel(null, true)).toBe("Thử lại");
  });
});
