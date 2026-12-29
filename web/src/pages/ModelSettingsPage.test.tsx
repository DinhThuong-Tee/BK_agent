import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ModelSettingsPage, type Model, type ModelState } from "./ModelSettingsPage";

const model = (id: string, type: Model["type"], model_id: string, extra: Partial<Model> = {}): Model => ({
  id, type, name: id === "ollama" ? "Ollama" : model_id, model_id, base_url: id === "ollama" ? "http://127.0.0.1:11434/v1" : "https://api.xah.io/v1",
  enabled: true, local: id === "ollama", has_key: id !== "ollama", key_hint: id === "ollama" ? null : "…1234", options: {}, ...extra,
});
const STATE: ModelState = {
  active: true,
  models: [model("ollama", "llm", "qwen2.5:7b"), model("m-xah", "llm", "deepseek-v4.1-flash"), model("m-ocr", "ocr", "qwen2.5vl:7b")],
  default: "ollama", tasks: { agent: null, answer: "m-xah", ocr: null },
  task_labels: { agent: "Agent: phân tích yêu cầu, tác vụ, dự án", answer: "Trả lời câu hỏi quy chế", ocr: "Đọc ảnh (OCR)" },
  using: { agent: "Ollama", answer: "deepseek-v4.1-flash", ocr: null },
  ollama: { state: "ready", models: ["qwen2.5:7b"] },
};

function server(routes: Record<string, unknown> = {}) {
  const calls: { url: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const key = `${init?.method ?? "GET"} ${url}`;
    if (key in routes) {
      const value = routes[key];
      return value instanceof Response ? value : new Response(JSON.stringify(value));
    }
    if (key === "GET /v1/models/settings") return new Response(JSON.stringify(STATE));
    if (key === "GET /v1/models/presets") return new Response("[]");  // setup/setup.test.tsx
    if (init?.method === "POST") return new Response(JSON.stringify(STATE));
    return new Response('{"phase": "idle", "message": "", "percent": null}');
  });
  return calls;
}

afterEach(() => { vi.restoreAllMocks(); });

/** Open the dropdown named `name` and click the option `option` (layout/Select.tsx). */
function pick(name: string | RegExp, option: string, within_: HTMLElement = document.body) {
  fireEvent.click(within(within_).getByRole("combobox", { name, hidden: true }));
  fireEvent.click(screen.getByRole("option", { name: option, hidden: true }));
}

describe("ModelSettingsPage", () => {
  it("shows the default model, the model of each task and the LLM list", async () => {
    server();
    render(<ModelSettingsPage />);
    expect((await screen.findByRole("combobox", { name: "Model mặc định" })).textContent).toBe("Ollama");
    expect(screen.getByRole("combobox", { name: "Trả lời câu hỏi quy chế" }).textContent).toBe("deepseek-v4.1-flash");
    expect(screen.getByText("Đang dùng: Tesseract")).toBeTruthy();
    const list = screen.getByRole("article", { name: "Ollama" });
    expect(within(list).getByText("qwen2.5:7b · 127.0.0.1:11434")).toBeTruthy();   // the model ID under the name
    expect(list.textContent).not.toMatch(/trên máy/);
    expect(within(list).getByText("Mặc định")).toBeTruthy();
    expect(screen.queryByRole("article", { name: "qwen2.5vl:7b" })).toBeNull();     // OCR is another tab
    fireEvent.click(screen.getByRole("tab", { name: /OCR/ }));
    expect(screen.getByRole("article", { name: "qwen2.5vl:7b" })).toBeTruthy();
  });

  it("changes the default, a task's model and switches a model off", async () => {
    const calls = server();
    render(<ModelSettingsPage />);
    await screen.findByRole("combobox", { name: "Model mặc định" });
    pick("Model mặc định", "deepseek-v4.1-flash");
    pick("Agent: phân tích yêu cầu, tác vụ, dự án", "deepseek-v4.1-flash");
    fireEvent.click(screen.getByRole("checkbox", { name: "Bật deepseek-v4.1-flash" }));
    await waitFor(() => expect(calls.filter(call => call.body !== undefined)).toEqual([
      { url: "/v1/models/default", body: { model_id: "m-xah" } },
      { url: "/v1/models/tasks", body: { agent: "m-xah", answer: "m-xah", ocr: null } },
      { url: "/v1/models/items/m-xah", body: { enabled: false } },
    ]));
  });

  it("adds a model through the modal after checking the connection", async () => {
    const calls = server({ "POST /v1/models/test": { ok: true, message: "Kết nối được, máy chủ có 2 model.", models: ["gpt-4o-mini", "gpt-4o"] } });
    render(<ModelSettingsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "+ Thêm model" }));
    const dialog = screen.getByRole("dialog", { name: "Thêm model", hidden: true });
    fireEvent.click(within(dialog).getByRole("radio", { name: /OCR/, hidden: true }));
    fireEvent.change(within(dialog).getByRole("textbox", { name: "Base URL", hidden: true }), { target: { value: "https://api.openai.com/v1" } });
    fireEvent.change(within(dialog).getByLabelText("API key"), { target: { value: "sk-new-1234" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Kiểm tra kết nối", hidden: true }));
    expect(await within(dialog).findByText("Kết nối được, máy chủ có 2 model.")).toBeTruthy();
    pick(/Chọn từ danh sách/, "gpt-4o", dialog);
    fireEvent.change(within(dialog).getByRole("textbox", { name: "Tên model (hiển thị)", hidden: true }), { target: { value: "GPT-4o" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Thêm model", hidden: true }));
    await waitFor(() => expect(calls.find(call => call.url === "/v1/models/items")?.body).toEqual({
      type: "ocr", name: "GPT-4o", model_id: "gpt-4o", base_url: "https://api.openai.com/v1", api_key: "sk-new-1234" }));
    expect(calls.find(call => call.url === "/v1/models/test")?.body).toEqual({
      base_url: "https://api.openai.com/v1", api_key: "sk-new-1234" });
  });

  it("saves the advanced options of one model, leaving empty fields out", async () => {
    const calls = server();
    render(<ModelSettingsPage />);
    const row = await screen.findByRole("article", { name: "deepseek-v4.1-flash" });
    fireEvent.click(within(row).getByRole("button", { name: "Nâng cao" }));
    fireEvent.change(within(row).getByRole("spinbutton", { name: /Temperature/ }), { target: { value: "0.7" } });
    pick("Thinking", "Tắt", row);
    pick("Reasoning effort", "Cao", row);
    fireEvent.click(within(row).getByRole("button", { name: "Lưu nâng cao" }));
    await waitFor(() => expect(calls.find(call => call.url === "/v1/models/items/m-xah")?.body).toEqual({
      options: { temperature: 0.7, reasoning_effort: "high", thinking: "disabled" } }));
  });

  it("keeps and changes «chờ khi hết lượt» of a free model", async () => {
    const free = model("gemini", "llm", "gemini-helium", { options: { max_tokens: 8000, wait_for_quota: true } });
    const state = { ...STATE, models: [free] };
    const calls = server({ "GET /v1/models/settings": state, "POST /v1/models/items/gemini": state });
    render(<ModelSettingsPage />);
    const row = await screen.findByRole("article", { name: "gemini-helium" });
    fireEvent.click(within(row).getByRole("button", { name: "Nâng cao" }));
    const waits = within(row).getByRole("checkbox", { name: /Hết lượt miễn phí thì chờ/ }) as HTMLInputElement;
    expect(waits.checked).toBe(true);
    fireEvent.click(within(row).getByRole("button", { name: "Lưu nâng cao" }));
    await waitFor(() => expect(calls.at(-1)!.body).toEqual({ options: { max_tokens: 8000, wait_for_quota: true } }));
    fireEvent.click(waits);
    fireEvent.click(within(row).getByRole("button", { name: "Lưu nâng cao" }));
    await waitFor(() => expect(calls.at(-1)!.body).toEqual({ options: { max_tokens: 8000 } }));
  });

  it("asks before a model that may train on what it gets reads the Google calendar", async () => {
    const free = model("gemini", "llm", "gemini-helium", { may_train: true });
    const state = { ...STATE, models: [free, model("m-xah", "llm", "deepseek-v4.1-flash")] };
    const calls = server({ "GET /v1/models/settings": state, "POST /v1/models/items/gemini": state });
    render(<ModelSettingsPage />);
    const row = await screen.findByRole("article", { name: "gemini-helium" });
    fireEvent.click(within(row).getByRole("button", { name: "Nâng cao" }));
    const google = within(row).getByRole("checkbox", { name: /đọc lịch Google/ }) as HTMLInputElement;
    expect(google.checked).toBe(false);
    fireEvent.click(google);
    fireEvent.click(within(row).getByRole("button", { name: "Lưu nâng cao" }));
    await waitFor(() => expect(calls.at(-1)!.body).toEqual({ options: { google_calendar: true } }));
    const other = screen.getByRole("article", { name: "deepseek-v4.1-flash" });
    fireEvent.click(within(other).getByRole("button", { name: "Nâng cao" }));
    expect(within(other).queryByRole("checkbox", { name: /đọc lịch Google/ })).toBeNull();
  });

  it("removes a model after a confirm", async () => {
    const calls = server();
    render(<ModelSettingsPage />);
    const row = await screen.findByRole("article", { name: "deepseek-v4.1-flash" });
    fireEvent.click(within(row).getByRole("button", { name: "Xóa" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Xóa model?" })).getByRole("button", { name: "Xóa" }));
    await waitFor(() => expect(calls.some(call => call.url === "/v1/models/items/m-xah/remove")).toBe(true));
  });
});

describe("Ollama trên máy này", () => {
  const EMPTY: ModelState = { ...STATE, models: [], default: null, tasks: { agent: null, answer: null, ocr: null },
                              using: { agent: null, answer: null, ocr: null }, ollama: { state: "missing", models: [] } };

  it("downloads Ollama only when the student presses «Tải về Ollama»", async () => {
    const calls = server({ "GET /v1/models/settings": EMPTY,
                           "POST /v1/models/ollama/setup": { phase: "installing", message: "Đang tải Ollama…", percent: 3 } });
    render(<ModelSettingsPage />);
    const card = await screen.findByRole("region", { name: "Ollama trên máy này" });
    expect(card.textContent).toContain("6,5 GB");
    await waitFor(() => expect(calls.some(call => call.url === "/v1/models/ollama/setup")).toBe(true));
    expect(calls.filter(call => call.url === "/v1/models/ollama/setup" && call.body !== undefined)).toEqual([]);
    fireEvent.click(within(card).getByRole("button", { name: "Tải về Ollama" }));
    await waitFor(() => expect(calls.filter(call => call.url === "/v1/models/ollama/setup" && call.body !== undefined))
      .toEqual([{ url: "/v1/models/ollama/setup", body: {} }]));
  });

  it("says beside the button that this computer is too weak", async () => {
    server({ "GET /v1/models/settings": { ...EMPTY, ollama: { state: "missing", models: [], machine: { level: "no", why: "Máy này không có card đồ họa rời." } } } });
    render(<ModelSettingsPage />);
    expect((await screen.findByRole("region", { name: "Ollama trên máy này" })).textContent).toContain("Máy này không có card đồ họa rời.");
  });

  it("says Ollama is ready when it is", async () => {
    server();
    render(<ModelSettingsPage />);
    const card = await screen.findByRole("region", { name: "Ollama trên máy này" });
    await waitFor(() => expect(card.textContent).toContain("Ollama đã sẵn sàng."));
    expect(within(card).queryByRole("button")).toBeNull();
  });
});
