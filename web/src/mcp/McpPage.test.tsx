import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { McpPage } from "./McpPage";

const SERVERS = { servers: [{
  name: "bk_agent", title: "BK-Agent", description: "Công cụ đọc", url: "http://127.0.0.1:8000/mcp/bk_agent",
  folder: "mcp_servers/bk_agent/", errors: [], external: false, skill: "student-qa",
  prompts: [{ name: "hoi", description: "Như lệnh /hoi", arguments: [] }],
  tools: [{ name: "search_regulations", full_name: "mcp__bk_agent__search_regulations", description: "Tra cứu quy chế",
            method: "POST", path: "/retrieval", read_only: true,
            params: [{ name: "query", type: "string", required: true, description: "Câu hỏi" }] }],
}] };
const ENDPOINTS = { endpoints: [
  { method: "POST", path: "/retrieval", summary: "Retrieval", read_only: true, path_params: [] },
  { method: "GET", path: "/v1/projects/{project_id}", summary: "Get Project", read_only: true, path_params: ["project_id"] },
] };
const CALL = { id: "c1", full_name: "mcp__bk_agent__create_project", method: "POST", path: "/v1/projects",
               arguments: { name: "Đồ án" }, expires: 2_000_000_000 };

type Seen = { url: string; init?: RequestInit };

function server(routes: Record<string, () => unknown>) {
  const seen: Seen[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    seen.push({ url, init });
    const handler = routes[`${init?.method ?? "GET"} ${url}`];
    if (!handler) return new Response('{"detail": "Không có"}', { status: 404 });
    return new Response(JSON.stringify(handler()), { status: 200 });
  });
  return seen;
}

afterEach(() => vi.restoreAllMocks());

describe("McpPage", () => {
  it("explains MCP and lists the servers the student made in mcp_servers/ with their tools", async () => {
    server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS, "GET /v1/mcp/calls": () => ({ calls: [] }) });
    render(<McpPage />);
    expect(screen.getByText("MCP là gì?")).toBeTruthy();
    expect(await screen.findByText("mcp__bk_agent__search_regulations")).toBeTruthy();
    expect(screen.getByText("chỉ đọc")).toBeTruthy();
    expect(screen.queryByText("Tra cứu quy chế")).toBeNull();  // the list shows only the tool's name
    expect(screen.queryByText("http://127.0.0.1:8000/mcp/bk_agent")).toBeNull();  // the address: only in «Sửa»
    expect(screen.getByText("/hoi")).toBeTruthy();
    expect(screen.getByText("student-qa")).toBeTruthy();
    expect(screen.queryByText("có sẵn")).toBeNull();  // no server comes with the app since đợt 2 (D30)
    const head = screen.getByRole("article", { name: "MCP server bk_agent" }).querySelector("header") as HTMLElement;
    expect(within(head).getByRole("button", { name: "Xóa" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Xóa" }).length).toBe(2);  // the server and its tool
    expect(screen.getByRole("button", { name: "＋ Thêm tool" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Sửa" }).length).toBe(2);
    expect(screen.queryByText("Đang chờ bạn duyệt")).toBeNull();
  });

  it("reads the MCP server mcp_servers: its state and its tools (đợt 2)", async () => {
    const central = { name: "mcp_servers", url: "http://127.0.0.1:8001/mcp",
      status: { running: true, ready: true, version: "1.0.0", served: 1, rejected: [], app_upstream: null },
      tools: [{ name: "get_gpa", full_name: "mcp__academic__get_gpa", title: "GPA", description: "", skills: [],
                server: "academic", always: false, outside: "sign_in", outside_schema: null, runs: "app", drafts: false, read_only: true, served: true }],
      servers: [{ name: "academic", title: "Điểm và tiến độ học tập", description: "", external: false,
                  url: "http://127.0.0.1:8001/mcp/academic" }] };
    server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS,
             "GET /v1/mcp/calls": () => ({ calls: [] }), "GET /v1/mcp/server": () => central });
    render(<McpPage />);
    const panel = await screen.findByRole("article", { name: "MCP server mcp_servers" });
    expect(within(panel).getByText("Đang chạy · 1 server con · 1/1 tool được phục vụ · phiên bản 1.0.0")).toBeTruthy();
    expect(within(panel).getByText("mcp__academic__get_gpa")).toBeTruthy();
  });

  it("opens the whole tool in a popup from «Sửa» and closes it with «Hủy»", async () => {
    server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS, "GET /v1/mcp/calls": () => ({ calls: [] }) });
    render(<McpPage />);
    const item = (await screen.findByText("mcp__bk_agent__search_regulations")).closest("li") as HTMLElement;
    fireEvent.click(within(item).getByRole("button", { name: "Sửa" }));
    const dialog = screen.getByRole("dialog", { name: "Sửa tool mcp__bk_agent__search_regulations" });
    expect((within(dialog).getByPlaceholderText("Lấy bảng điểm sinh viên") as HTMLTextAreaElement).value).toBe("Tra cứu quy chế");
    expect((within(dialog).getByRole("combobox", { name: /Endpoint/ }) as HTMLSelectElement).value).toBe("POST /retrieval");
    expect(within(dialog).getByText("http://127.0.0.1:8000/retrieval · chỉ đọc: agent gọi được ngay")).toBeTruthy();
    expect((within(dialog).getByLabelText("Tên tham số 1") as HTMLInputElement).value).toBe("query");
    fireEvent.click(within(dialog).getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says why a tool of an outside server is kept from the agent", async () => {
    const outside = { name: "weather", title: "Thời tiết", description: "", url: "http://127.0.0.1:8000/mcp/weather",
      folder: "mcp_servers/weather/", errors: [], external: false, tools: [], remote_url: "https://weather.example.com/mcp",
      remote_tools: [{ name: "forecast", description: "…", input_schema: { type: "object" }, read_only_hint: true,
        blocked: "Mô tả có dấu hiệu chèn lệnh (prompt_injection)." }] };
    server({ "GET /v1/mcp/servers": () => ({ servers: [outside] }), "GET /v1/mcp/endpoints": () => ENDPOINTS,
      "GET /v1/mcp/calls": () => ({ calls: [] }) });
    render(<McpPage />);
    expect(await screen.findByText(/có dấu hiệu chèn lệnh/)).toBeTruthy();
    expect(screen.getByText("bị chặn · agent không thấy")).toBeTruthy();
    expect(screen.queryByText("ngoài app · cần duyệt")).toBeNull();
  });

  it("shows a server outside the app with its listed tools and refreshes it", async () => {
    const outside = { name: "weather", title: "Thời tiết", description: "", url: "http://127.0.0.1:8000/mcp/weather",
      folder: "mcp_servers/weather/", errors: [], external: false, tools: [], remote_url: "https://weather.example.com/mcp",
      remote_tools: [{ name: "forecast", description: "Dự báo", input_schema: { type: "object" }, read_only_hint: true, blocked: null }] };
    const seen = server({ "GET /v1/mcp/servers": () => ({ servers: [outside] }), "GET /v1/mcp/endpoints": () => ENDPOINTS,
      "GET /v1/mcp/calls": () => ({ calls: [] }), "POST /v1/mcp/servers/weather/refresh": () => ({ ...outside, refresh_error: null }) });
    render(<McpPage />);
    expect(await screen.findByText("mcp__weather__forecast")).toBeTruthy();
    expect(screen.getByText("ngoài app · cần duyệt")).toBeTruthy();
    expect(screen.queryByText("Dự báo")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Xem" }));
    const dialog = screen.getByRole("dialog", { name: "mcp__weather__forecast" });
    expect(within(dialog).getByText("Dự báo")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Đóng" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText("Cho agent ngoài gọi")).toBeNull();
    expect(screen.queryByRole("button", { name: "＋ Thêm tool" })).toBeNull();
    expect(screen.getByRole("button", { name: "Xóa" })).toBeTruthy();  // added by the student: deletable
    fireEvent.click(screen.getByRole("button", { name: "Làm mới" }));
    await waitFor(() => expect(screen.getByText("Đã đọc lại tool của weather: 1 tool.")).toBeTruthy());
    expect(seen.some(item => item.url === "/v1/mcp/servers/weather/refresh" && item.init?.method === "POST")).toBe(true);
  });

  it("says which server the agent found itself and which of its tools the agent sees", async () => {
    const tool = (name: string) => ({ name, description: "", input_schema: { type: "object" }, read_only_hint: false, blocked: null });
    const found = { name: "fx_rates", title: "FX Rates", description: "", url: "http://127.0.0.1:8000/mcp/fx_rates",
      folder: "mcp_servers/fx_rates/", errors: [], external: false, tools: [], remote_url: "https://fx.example.com/mcp",
      registry: "com.example/fx-rates", offer: ["convert_currency"], remote_tools: [tool("convert_currency"), tool("make_coffee")] };
    server({ "GET /v1/mcp/servers": () => ({ servers: [found] }), "GET /v1/mcp/endpoints": () => ENDPOINTS,
             "GET /v1/mcp/calls": () => ({ calls: [] }) });
    render(<McpPage />);
    expect(await screen.findByText("com.example/fx-rates")).toBeTruthy();
    expect(screen.getAllByText("ngoài app · cần duyệt")).toHaveLength(1);
    expect(screen.getByText("agent không dùng")).toBeTruthy();
  });

  it("adds a tool: a path param of the chosen endpoint becomes a required param", async () => {
    const mine = SERVERS;  // a server the student made
    const seen = server({ "GET /v1/mcp/servers": () => mine, "GET /v1/mcp/endpoints": () => ENDPOINTS,
                          "GET /v1/mcp/calls": () => ({ calls: [] }),
                          "PUT /v1/mcp/servers/bk_agent/tools/get_project": () => ({}) });
    render(<McpPage />);
    fireEvent.click(await screen.findByText("＋ Thêm tool"));
    const form = screen.getByRole("form", { name: "Thêm tool" });
    fireEvent.change(within(form).getByPlaceholderText("get_gpa"), { target: { value: "get_project" } });
    fireEvent.change(within(form).getByPlaceholderText("Lấy bảng điểm sinh viên"), { target: { value: "Đọc một dự án" } });
    fireEvent.change(within(form).getByRole("combobox", { name: /Endpoint/ }), { target: { value: "GET /v1/projects/{project_id}" } });
    expect((within(form).getByLabelText("Tên tham số 1") as HTMLInputElement).value).toBe("project_id");
    fireEvent.click(within(form).getByText("Lưu tool"));
    await waitFor(() => expect(seen.some(call => call.init?.method === "PUT")).toBe(true));
    const body = JSON.parse(String(seen.find(call => call.init?.method === "PUT")!.init!.body));
    expect(body).toEqual({ description: "Đọc một dự án", method: "GET", endpoint: "/v1/projects/{project_id}",
                           params: [{ name: "project_id", type: "string", required: true, description: "" }] });
  });

  it("shows a waiting write call and approves it once", async () => {
    const seen = server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS,
                          "GET /v1/mcp/calls": () => ({ calls: [CALL] }), "POST /v1/mcp/calls/c1/approve": () => CALL });
    render(<McpPage />);
    expect(await screen.findByText("Đang chờ bạn duyệt")).toBeTruthy();
    expect(screen.getByText(/"name": "Đồ án"/)).toBeTruthy();
    fireEvent.click(screen.getByText("Cho phép một lần"));
    await waitFor(() => expect(seen.some(call => call.url === "/v1/mcp/calls/c1/approve")).toBe(true));
    expect(await screen.findByText("Đã cho phép mcp__bk_agent__create_project một lần.")).toBeTruthy();
  });

  it("switches «Cho agent ngoài gọi» on, keeping the server's title and description", async () => {
    const seen = server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS,
                          "GET /v1/mcp/calls": () => ({ calls: [] }), "PUT /v1/mcp/servers/bk_agent": () => ({}) });
    render(<McpPage />);
    const article = await screen.findByRole("article", { name: "MCP server bk_agent" });
    const toggle = within(article).getByRole("checkbox", { name: "Cho agent ngoài gọi" }) as HTMLInputElement;
    expect(toggle.checked).toBe(false);
    fireEvent.click(toggle);
    await waitFor(() => expect(seen.some(call => call.init?.method === "PUT")).toBe(true));
    expect(JSON.parse(String(seen.find(call => call.init?.method === "PUT")!.init!.body)))
      .toEqual({ title: "BK-Agent", description: "Công cụ đọc", external: true });
    expect(await screen.findByText("Agent ngoài đã gọi được server bk_agent.")).toBeTruthy();
  });

  it("shows a draft's preview and, once allowed, its receipt", async () => {
    const draft = { ...CALL, id: "d1", full_name: "mcp__calendar__draft_calendar_change", drafts: true,
                    preview: "| Nội dung | Giờ |\n|---|---|\n| Họp nhóm | 14:00–15:00 |", status: "pending" };
    const seen = server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS,
                          "GET /v1/mcp/calls": () => ({ calls: [draft] }),
                          "POST /v1/mcp/calls/d1/approve": () => ({ ...draft, outcome: { text: "Đã lưu lịch cá nhân trên máy.", status: "done" } }) });
    render(<McpPage />);
    expect(await screen.findByText(/lập bản nháp; chưa có gì được lưu hay gửi/)).toBeTruthy();
    expect(screen.getByText("Họp nhóm")).toBeTruthy();  // the preview's table, not the raw arguments
    fireEvent.click(screen.getByText("Cho phép một lần"));
    await waitFor(() => expect(seen.some(call => call.url === "/v1/mcp/calls/d1/approve")).toBe(true));
    expect(await screen.findByText("Đã lưu lịch cá nhân trên máy.")).toBeTruthy();
  });

  it("asks for «Tiếp tục» while a registration waits for the student on QLĐT", async () => {
    const waiting = { ...CALL, id: "r1", full_name: "mcp__timetable__draft_registration", drafts: true,
                      preview: "Các lớp sẽ đăng ký", status: "continue",
                      outcome: { text: "Tích ô reCAPTCHA trong cửa sổ Chrome", status: "waiting" } };
    const seen = server({ "GET /v1/mcp/servers": () => SERVERS, "GET /v1/mcp/endpoints": () => ENDPOINTS,
                          "GET /v1/mcp/calls": () => ({ calls: [waiting] }),
                          "POST /v1/mcp/calls/r1/continue": () => ({ ...waiting, status: "approved", outcome: { text: "162558: đăng ký thành công", status: "done" } }) });
    render(<McpPage />);
    expect(await screen.findByText("Tích ô reCAPTCHA trong cửa sổ Chrome")).toBeTruthy();
    expect(screen.queryByText("Cho phép một lần")).toBeNull();
    fireEvent.click(screen.getByText("Tiếp tục"));
    await waitFor(() => expect(seen.some(call => call.url === "/v1/mcp/calls/r1/continue")).toBe(true));
    expect(await screen.findByText("162558: đăng ký thành công")).toBeTruthy();
  });
});
