import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { McpServerPanel } from "./McpServerPanel";

const tool = (name: string, group: string, drafts = false, served: boolean | null = true) => ({
  name, full_name: `mcp__mcp_servers__${name}`, title: name, description: `Mô tả ${name}`, skills: [], group,
  runs: "local", drafts, read_only: !drafts, served });
const STATE = {
  name: "mcp_servers", url: "http://127.0.0.1:8001/mcp", always: "Luôn gọi được",
  status: { running: true, ready: true, version: "1.0.0", served: 3, rejected: [], app_upstream: null },
  tools: [tool("ping", ""), tool("get_gpa", "academic_progress"), tool("draft_registration", "academic_registration", true)],
  groups: [{ name: "academic_progress", title: "Tiến độ học tập", description: "Đọc GPA", external: false },
           { name: "academic_registration", title: "Đăng ký học HUST", description: "", external: true }],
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
  it("shows that the server runs and lists its tools by switch group", async () => {
    server({ "GET /v1/mcp/server": () => STATE });
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByText("Đang chạy · 3/3 tool được phục vụ · phiên bản 1.0.0")).toBeTruthy();
    expect(screen.getByText("3 tool")).toBeTruthy();
    const progress = screen.getByRole("region", { name: "Nhóm academic_progress" });
    expect(within(progress).getByText("mcp__mcp_servers__get_gpa")).toBeTruthy();
    expect(within(progress).getByText("chỉ đọc")).toBeTruthy();
    expect((within(progress).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    const registration = screen.getByRole("region", { name: "Nhóm academic_registration" });
    expect(within(registration).getByText("nháp · cần duyệt")).toBeTruthy();
    expect((within(registration).getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
    const always = screen.getByRole("region", { name: "Nhóm luôn gọi được" });
    expect(within(always).getByText("mcp__mcp_servers__ping")).toBeTruthy();
    expect(within(always).queryByRole("checkbox")).toBeNull();
    expect(screen.queryByText("Mô tả get_gpa")).toBeNull();  // the list shows only the tool's name, as the page does
  });

  it("says when the server does not run and names a tool it left out", async () => {
    server({ "GET /v1/mcp/server": () => ({ ...STATE,
      status: { ...STATE.status, running: false, served: 0, version: null },
      tools: STATE.tools.map(item => ({ ...item, served: null })) }) });
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByText("Chưa chạy: app BK-Agent mở server này cùng cửa sổ desktop (cổng 8001).")).toBeTruthy();
    vi.restoreAllMocks();
    server({ "GET /v1/mcp/server": () => ({ ...STATE,
      status: { ...STATE.status, served: 2, rejected: [{ tool: "get_gpa", reasons: ["inputSchema sai"] }] },
      tools: STATE.tools.map(item => ({ ...item, served: item.name !== "get_gpa" })) }) });
    fireEvent.click(screen.getByRole("button", { name: "Làm mới" }));
    expect(await screen.findByText("không được phục vụ")).toBeTruthy();
    expect(screen.getByText(/inputSchema sai/)).toBeTruthy();
  });

  it("turns a group's switch on and copies the connect command", async () => {
    const said: string[] = [];
    const seen = server({ "GET /v1/mcp/server": () => STATE,
      "PUT /v1/mcp/server/switches/academic_progress": () => STATE.groups[0] });
    const writeText = vi.fn();
    Object.assign(navigator, { clipboard: { writeText } });
    render(<McpServerPanel onMessage={text => said.push(text)} />);
    const progress = await screen.findByRole("region", { name: "Nhóm academic_progress" });
    fireEvent.click(within(progress).getByRole("checkbox"));
    await waitFor(() => expect(said).toContain("Agent ngoài đã gọi được nhóm academic_progress."));
    const put = seen.find(item => item.init?.method === "PUT");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ external: true });
    fireEvent.click(screen.getByRole("button", { name: "Sao chép lệnh kết nối" }));
    expect(writeText).toHaveBeenCalledWith("claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp");
  });

  it("says when the page cannot read the server", async () => {
    server({});
    render(<McpServerPanel onMessage={() => {}} />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
