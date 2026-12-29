import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { McpServerPanel } from "./McpServerPanel";

const tool = (name: string, server: string, drafts = false, served: boolean | null = true, always = false,
              outside = drafts ? "none" : "shared", outside_schema: object | null = null) => ({
  name, full_name: `mcp__${server}__${name}`, title: name, description: `Mô tả ${name}`, skills: [], server, always,
  runs: "local", drafts, read_only: !drafts, served, outside, outside_schema,
  version: "1.0.0", timeout_s: 300,
  input_schema: { type: "object", properties: drafts ? {
    kind: { type: "string", enum: ["class", "course"], default: "class", description: "Loại đăng ký" },
    items: { type: "array", items: { type: "object" } } } : {}, required: drafts ? ["items"] : [] },
  output_schema: { type: "object", properties: { text: { type: "string", description: "Kết quả" } }, required: ["text"] } });
const sub = (name: string, title: string, external: boolean, description = "") => ({
  name, title, description, external, url: `http://127.0.0.1:8001/mcp/${name}` });
const STATE = {
  name: "mcp_servers", url: "http://127.0.0.1:8001/mcp",
  status: { running: true, ready: true, version: "1.0.0", served: 3, rejected: [], app_upstream: null },
  tools: [tool("ping", "system", false, true, true), tool("get_gpa", "academic", false, true, false, "sign_in"),
          tool("draft_registration", "timetable", true)],
  servers: [sub("academic", "Điểm và tiến độ học tập", false, "Đọc GPA"), sub("timetable", "Thời khóa biểu", true),
            sub("system", "Lõi BK-Agent", false)],
};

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

describe("McpServerPanel", () => {
  it("shows that the server runs and lists its tools by sub-server", async () => {
    server({ "GET /v1/mcp/server": () => STATE });
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByText("Đang chạy · 3 server con · 3/3 tool được phục vụ · phiên bản 1.0.0")).toBeTruthy();
    const academic = screen.getByRole("region", { name: "Server con academic" });
    expect(within(academic).getByText("Đọc GPA")).toBeTruthy();
    expect(within(academic).getByText("http://127.0.0.1:8001/mcp/academic")).toBeTruthy();
    expect(within(academic).getByText("1 tool")).toBeTruthy();
    expect(within(academic).getByText("mcp__academic__get_gpa")).toBeTruthy();
    expect(within(academic).getByText("chỉ đọc")).toBeTruthy();
    expect((within(academic).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    const timetable = screen.getByRole("region", { name: "Server con timetable" });
    expect(within(timetable).getByText("nháp · cần duyệt")).toBeTruthy();
    expect((within(timetable).getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
    const system = screen.getByRole("region", { name: "Server con system" });
    expect(within(system).getByText("mcp__system__ping")).toBeTruthy();
    expect(within(system).getByText("luôn gọi được")).toBeTruthy();
    expect(screen.queryByText("Mô tả get_gpa")).toBeNull();  // the list shows only the tool's name, as the page does
  });

  it("says what an agent outside the app gets of each tool", async () => {
    const events = { type: "object", required: ["events"], properties: { events: { type: "array", description: "Lịch của họ" } } };
    server({ "GET /v1/mcp/server": () => ({ ...STATE,
      tools: [...STATE.tools, tool("classes_on", "timetable", false, true, false, "arguments", events)] }) });
    render(<McpServerPanel onMessage={() => {}} />);
    const timetable = await screen.findByRole("region", { name: "Server con timetable" });
    expect(within(timetable).getByText("chỉ BK-Agent")).toBeTruthy();
    expect(within(timetable).getByText("agent ngoài tự gửi dữ liệu")).toBeTruthy();
    expect(within(timetable).getByText("Bật công tắc thì agent ngoài gọi được 1/2 tool, không tool nào đọc dữ liệu của bạn.")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Server con academic" })).getByText("agent ngoài tự đăng nhập")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Server con system" })).getByText("agent ngoài dùng được")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xem chi tiết mcp__timetable__classes_on", hidden: true }));
    expect(screen.getByText("Tham số khi agent ngoài gọi")).toBeTruthy();
    expect(screen.getByText("Lịch của họ")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Đóng", hidden: true }));
    fireEvent.click(screen.getByRole("button", { name: "Xem chi tiết mcp__timetable__draft_registration", hidden: true }));
    expect(screen.getByText("Không thấy và không gọi được, vì tool dùng dữ liệu hay tài khoản của bạn")).toBeTruthy();
    expect(screen.queryByText("Tham số khi agent ngoài gọi")).toBeNull();
  });

  it("offers no switch and no command for a sub-server no outside agent may call", async () => {
    server({ "GET /v1/mcp/server": () => ({ ...STATE, tools: STATE.tools.map(item => ({ ...item, outside: "none" })) }) });
    render(<McpServerPanel onMessage={() => {}} />);
    const academic = await screen.findByRole("region", { name: "Server con academic" });
    expect(within(academic).queryByRole("checkbox")).toBeNull();
    expect(within(academic).queryByRole("button", { name: "Sao chép lệnh" })).toBeNull();
    expect(within(academic).getByText(/Chỉ BK-Agent gọi được/)).toBeTruthy();
  });

  it("says when the server does not run and names a tool it left out", async () => {
    server({ "GET /v1/mcp/server": () => ({ ...STATE,
      status: { ...STATE.status, running: false, served: 0, version: null },
      tools: STATE.tools.map(item => ({ ...item, served: null })) }) });
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByText("Chưa chạy: app BK-Agent mở server này cùng cửa sổ desktop.")).toBeTruthy();
    vi.restoreAllMocks();
    server({ "GET /v1/mcp/server": () => ({ ...STATE,
      status: { ...STATE.status, served: 2, rejected: [{ tool: "get_gpa", reasons: ["inputSchema sai"] }] },
      tools: STATE.tools.map(item => ({ ...item, served: item.name !== "get_gpa" })) }) });
    fireEvent.click(screen.getByRole("button", { name: "Làm mới" }));
    expect(await screen.findByText("không được phục vụ")).toBeTruthy();
    expect(screen.getByText(/inputSchema sai/)).toBeTruthy();
  });

  it("turns a sub-server's switch on and copies the connect commands", async () => {
    const said: string[] = [];
    const seen = server({ "GET /v1/mcp/server": () => STATE,
      "PUT /v1/mcp/server/switches/academic": () => STATE.servers[0] });
    const writeText = vi.fn();
    Object.assign(navigator, { clipboard: { writeText } });
    render(<McpServerPanel onMessage={text => said.push(text)} />);
    const academic = await screen.findByRole("region", { name: "Server con academic" });
    fireEvent.click(within(academic).getByRole("checkbox"));
    await waitFor(() => expect(said).toContain("Agent ngoài đã gọi được server con academic."));
    const put = seen.find(item => item.init?.method === "PUT");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ external: true });
    fireEvent.click(within(academic).getByRole("button", { name: "Sao chép lệnh" }));
    expect(writeText).toHaveBeenCalledWith("claude mcp add --transport http academic http://127.0.0.1:8001/mcp/academic");
    fireEvent.click(screen.getByRole("button", { name: "Sao chép lệnh kết nối" }));
    expect(writeText).toHaveBeenLastCalledWith([
      "claude mcp add --transport http academic http://127.0.0.1:8001/mcp/academic",
      "claude mcp add --transport http timetable http://127.0.0.1:8001/mcp/timetable",
      "claude mcp add --transport http system http://127.0.0.1:8001/mcp/system",
    ].join("\n"));
  });

  it("opens a tool's details with «Xem» and closes them", async () => {
    server({ "GET /v1/mcp/server": () => STATE });
    render(<McpServerPanel onMessage={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem chi tiết mcp__timetable__draft_registration", hidden: true }));
    expect(screen.getByText("Mô tả draft_registration")).toBeTruthy();
    expect(screen.getByText("string (class|course)")).toBeTruthy();
    expect(screen.getByText("Loại đăng ký")).toBeTruthy();
    expect(screen.getByText('mặc định "class"')).toBeTruthy();
    expect(screen.getByText("array<object>")).toBeTruthy();
    expect(screen.getByText("bắt buộc")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Đóng", hidden: true }));
    expect(screen.queryByText("Mô tả draft_registration")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Xem chi tiết mcp__academic__get_gpa", hidden: true }));
    expect(screen.getByText("Tool không có tham số.")).toBeTruthy();
  });

  it("says when the page cannot read the server", async () => {
    server({});
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
