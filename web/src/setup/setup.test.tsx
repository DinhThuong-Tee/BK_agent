import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { installNavigation } from "../layout/navigate";
import { WelcomePage } from "../pages/WelcomePage";
import { ProviderList } from "./Providers";
import { SearchModelDownload } from "./SearchModel";

const card = (id: string, name: string, extra: object = {}) => ({
  id, name, free: true, recommended: false, price: `Giá của ${name}`, limits: `Giới hạn của ${name}`, privacy: `Dữ liệu ở ${name}`,
  steps: ["Mở trang.", "Dán key."], key_url: `https://${id}.example/keys`, links: [{ text: "Điều khoản", url: `https://${id}.example/terms` }],
  key_hint: null, in_use: false, ...extra,
});
const CARDS = [card("gemini", "Gemini", { recommended: true }), card("deepseek", "DeepSeek", { free: false })];
const search = (phase: string, done_mb = 0, message = "") => ({ phase, message, done_mb, total_mb: 487 });
const IDLE = { phase: "idle", message: "", percent: null };

/** Each route answers its value, or the next of a list while more than one is left; POSTs are recorded. */
function server(routes: Record<string, unknown>) {
  const posts: { path: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input);
    if (init?.method === "POST") posts.push({ path, body: JSON.parse(String(init.body)) });
    const key = `${init?.method ?? "GET"} ${path}`;
    if (!(key in routes)) return new Response("{}", { status: 404 });
    const found = routes[key];
    const value = found instanceof Array && found[0] instanceof Response ? (found.length > 1 ? found.shift() : found[0]) : found;
    return value instanceof Response ? value.clone() : new Response(JSON.stringify(value));
  });
  return posts;
}
const inTurn = (...values: unknown[]) => values.map(value => new Response(JSON.stringify(value)));
const line = (name: string) => screen.getByText(name, { selector: ".choice-title" }).closest("details")!;

afterEach(() => { vi.restoreAllMocks(); window.history.replaceState(null, "", "/"); });

describe("ProviderList", () => {
  it("opens the recommended provider and tells its limits and where the text goes before the key", async () => {
    server({ "GET /v1/models/presets": CARDS });
    render(<ProviderList openFirst />);
    await screen.findByText("Khuyên dùng");
    expect(line("Gemini").open).toBe(true);
    expect(line("DeepSeek").open).toBe(false);
    const words = line("Gemini").textContent!;
    expect(words.indexOf("Dữ liệu ở Gemini")).toBeLessThan(words.indexOf("API key của Gemini"));
    const open = within(line("Gemini")).getByRole("link", { name: "Mở trang lấy key" });
    expect([open.getAttribute("href"), open.getAttribute("target")]).toEqual(["https://gemini.example/keys", "_blank"]);
  });

  it("sends the key once, says which model answers and keeps the line open", async () => {
    const posts = server({
      "GET /v1/models/presets": inTurn(CARDS, [card("gemini", "Gemini", { recommended: true, key_hint: "…5678", in_use: true }), CARDS[1]]),
      "POST /v1/models/presets/gemini": { ready: true, message: "Gemini trả lời được (gemini-helium) và là model mặc định." },
    });
    const onSaved = vi.fn();
    render(<ProviderList openFirst onSaved={onSaved} />);
    const field = await screen.findByLabelText("API key của Gemini") as HTMLInputElement;
    const send = within(line("Gemini")).getByRole("button", { name: "Lưu và dùng" }) as HTMLButtonElement;
    expect(field.type).toBe("password");
    expect(send.disabled).toBe(true);
    fireEvent.change(field, { target: { value: "  test-key-5678 " } });
    fireEvent.click(send);
    expect(await screen.findByText(/gemini-helium/)).toBeTruthy();
    expect(posts).toEqual([{ path: "/v1/models/presets/gemini", body: { api_key: "test-key-5678" } }]);
    expect(await screen.findByText("Đang dùng")).toBeTruthy();
    expect([field.value, field.placeholder]).toEqual(["", "Đã lưu …5678; dán key mới để thay"]);
    expect(line("Gemini").open).toBe(true);
    expect(onSaved).toHaveBeenCalledTimes(1);
  });

  it("shows why a key was refused and keeps it in the field", async () => {
    server({ "GET /v1/models/presets": CARDS,
             "POST /v1/models/presets/gemini": new Response('{"detail": "Gemini không nhận key này: API key bị từ chối (401)."}', { status: 422 }) });
    render(<ProviderList openFirst />);
    fireEvent.change(await screen.findByLabelText("API key của Gemini"), { target: { value: "sai-key-5678" } });
    fireEvent.click(within(line("Gemini")).getByRole("button", { name: "Lưu và dùng" }));
    expect((await screen.findByRole("alert")).textContent).toContain("không nhận key này");
    expect((screen.getByLabelText("API key của Gemini") as HTMLInputElement).value).toBe("sai-key-5678");
  });
});

describe("SearchModelDownload", () => {
  it("downloads only when pressed, follows the progress and stops asking when it is there", async () => {
    const posts = server({ "GET /v1/search-model": inTurn(search("missing"), search("downloading", 200), search("checking", 487), search("ready", 487)),
                           "POST /v1/search-model/download": search("downloading", 1) });
    render(<SearchModelDownload pollMs={1} />);
    const start = await screen.findByRole("button", { name: "Tải về (487 MB)" });
    expect(posts).toEqual([]);
    fireEvent.click(start);
    expect(await screen.findByText("Đã có mô hình tìm kiếm.")).toBeTruthy();
    const asked = vi.mocked(fetch).mock.calls.length;
    await act(() => new Promise(resolve => setTimeout(resolve, 20)));
    expect(vi.mocked(fetch).mock.calls.length).toBe(asked);
  });

  it("says it goes on by itself without a network, and can be paused", async () => {
    const posts = server({ "GET /v1/search-model": search("waiting", 120, "Có mạng lại là app tự tải tiếp."), "POST /v1/search-model/pause": search("missing", 120) });
    render(<SearchModelDownload pollMs={60_000} />);
    expect(await screen.findByText("Có mạng lại là app tự tải tiếp. Đã tải 120/487 MB.")).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("120");
    fireEvent.click(screen.getByRole("button", { name: "Tạm dừng" }));
    expect(await screen.findByRole("button", { name: "Tải tiếp" })).toBeTruthy();
    expect(posts.map(post => post.path)).toEqual(["/v1/search-model/pause"]);
  });

  it("goes on by itself after the app did not answer", async () => {
    server({ "GET /v1/search-model": [new Response("{}", { status: 503 }), ...inTurn(search("downloading", 200), search("ready", 487))] });
    render(<SearchModelDownload pollMs={1} />);
    expect(await screen.findByText("Đã có mô hình tìm kiếm.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("offers Thử lại after a failure, with the reason", async () => {
    server({ "GET /v1/search-model": search("failed", 0, "Ổ đĩa chỉ còn 50 MB.") });
    render(<SearchModelDownload />);
    expect((await screen.findByRole("alert")).textContent).toBe("Ổ đĩa chỉ còn 50 MB.");
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeTruthy();
  });
});

describe("WelcomePage", () => {
  const base = {
    "GET /v1/models/presets": CARDS, "GET /v1/models/ollama/setup": IDLE, "GET /v1/search-model": search("missing"),
    "GET /v1/models/status": { router: true, ready: false, default_is_ollama: false, ollama: null },
    "GET /v1/models/settings": { ollama: { state: "missing", models: [], machine: { level: "no", why: "Máy này không có card đồ họa rời." } } },
    "GET /v1/google/status": { configured: true, connected: false }, "POST /v1/app/welcomed": new Response(null, { status: 204 }),
  };
  const part = (name: string) => screen.getByRole("region", { name });

  it("can be left with nothing done, saying what is missing, and is not shown again", async () => {
    const posts = server(base);
    const went: string[] = [];
    const remove = installNavigation(to => went.push(to));
    render(<WelcomePage />);
    expect(await screen.findByText(/Chưa có model nên chưa hỏi hay nhờ việc được/)).toBeTruthy();
    expect(screen.getByText(/không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội/)).toBeTruthy();
    const leave = screen.getByRole("button", { name: "Để sau, vào app" });
    expect(leave.className).not.toContain("primary");
    fireEvent.click(leave);
    await waitFor(() => expect(went).toEqual(["/?new=1"]));
    expect(posts).toEqual([{ path: "/v1/app/welcomed", body: {} }]);  // nothing was downloaded or connected on the way
    remove();
  });

  it("is ready once a model answers, whatever else is skipped", async () => {
    server({ ...base, "GET /v1/models/status": { router: true, ready: true, default_is_ollama: false, ollama: null } });
    render(<WelcomePage />);
    expect((await screen.findByRole("button", { name: "Bắt đầu dùng" })).className).toContain("primary");
    expect(await screen.findByText(/tìm quy chế theo từ khóa/)).toBeTruthy();
  });

  it("tells a computer too weak for Ollama before its button", async () => {
    server(base);
    render(<WelcomePage />);
    expect(await screen.findByText("Máy này không có card đồ họa rời.")).toBeTruthy();
    expect(line("Ollama trên máy này").textContent).toContain("Tải về Ollama");
  });

  it("connects Google Calendar and comes back here", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, search: "", pathname: "/welcome", origin: window.location.origin });
    const posts = server({ ...base, "POST /v1/google/connect": { url: "https://accounts.example/o" } });
    render(<WelcomePage />);
    fireEvent.click(await within(await screen.findByRole("region", { name: "Google Calendar" })).findByRole("button", { name: "Kết nối" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://accounts.example/o"));
    expect(posts).toEqual([{ path: "/v1/google/connect", body: { return_to: "/welcome" } }]);
    vi.unstubAllGlobals();
  });

  it("says a refused sign-in, and shows the connection when it worked", async () => {
    window.history.replaceState(null, "", "/welcome?google=denied");
    server(base);
    const { unmount } = render(<WelcomePage />);
    expect(await screen.findByText("Bạn chưa cấp quyền nên chưa kết nối.")).toBeTruthy();
    expect(window.location.search).toBe("");
    unmount();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/welcome?google=connected");
    server({ ...base, "GET /v1/google/status": { configured: true, connected: true } });
    render(<WelcomePage />);
    expect(await within(part("Google Calendar")).findByText("Đã kết nối Google Calendar.")).toBeTruthy();
    expect(within(part("Google Calendar")).queryByRole("alert")).toBeNull();
  });
});
