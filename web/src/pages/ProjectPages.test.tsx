import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { openProjectChat } from "../api/projects";
import { resetPopups } from "../layout/popup";
import { ProjectHomePage } from "./ProjectHomePage";
import { ProjectsPage } from "./ProjectsPage";

const PROJECT = { id: "p1", name: "Giải tích 1", subject: "Toán", level: "", student_goal: "Ôn thi cuối kỳ", deadlines: "",
                  custom_instructions: "", student_notes: "" };

function server(routes: Record<string, unknown>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({ url, init });
    const key = `${init?.method ?? "GET"} ${url}`;
    return key in routes ? new Response(JSON.stringify(routes[key]), { status: 200 })
      : new Response('{"detail": "Không có"}', { status: 404 });
  });
  return calls;
}

const assign = vi.fn();
afterEach(() => { resetPopups(); vi.restoreAllMocks(); vi.unstubAllGlobals(); assign.mockReset(); sessionStorage.clear(); });
const stubLocation = (search = "") => vi.stubGlobal("location", { ...window.location, search, assign });

describe("ProjectsPage", () => {
  it("creates a project and opens its overview", async () => {
    stubLocation();
    server({ "GET /v1/projects": { projects: [] }, "POST /v1/projects": { ...PROJECT, id: "new" } });
    render(<ProjectsPage />);
    expect(await screen.findByText(/Chưa có dự án/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "＋ Dự án mới" }));
    fireEvent.change(screen.getByLabelText("Tên dự án"), { target: { value: "Vật lý 2" } });
    fireEvent.click(screen.getByRole("button", { name: "Tạo" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/projects/new"));
  });

  it("creates the project once even when Tạo is pressed twice (F075)", async () => {
    stubLocation();
    const calls = server({ "GET /v1/projects": { projects: [] }, "POST /v1/projects": { ...PROJECT, id: "new" } });
    render(<ProjectsPage />);
    await screen.findByText(/Chưa có dự án/);
    fireEvent.click(screen.getByRole("button", { name: "＋ Dự án mới" }));
    fireEvent.change(screen.getByLabelText("Tên dự án"), { target: { value: "Vật lý 2" } });
    fireEvent.click(screen.getByRole("button", { name: "Tạo" }));
    fireEvent.click(screen.getByRole("button", { name: /Đang tạo|Tạo/ }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/projects/new"));
    expect(calls.filter(call => call.init?.method === "POST")).toHaveLength(1);
  });

  it("edits a project from ?edit= and deletes a document only on the second click", async () => {
    stubLocation("?edit=p1");
    const calls = server({ "GET /v1/projects": { projects: [PROJECT] },
      "GET /v1/projects/p1/documents": { documents: [{ id: "d1", filename: "slide.pdf" }] },
      "DELETE /v1/projects/p1/documents/d1": {} });
    render(<ProjectsPage />);
    const remove = await screen.findByRole("button", { name: "Xóa slide.pdf" });
    fireEvent.click(remove);
    expect(calls.some(call => call.init?.method === "DELETE")).toBe(false);
    expect(remove.textContent).toBe("Xác nhận xóa");
    fireEvent.click(remove);
    await waitFor(() => expect(calls.some(call => call.init?.method === "DELETE")).toBe(true));
  });
});

describe("ProjectsPage: what the student is told", () => {
  it("says a list that did not load and loads it again on «Thử lại»", async () => {
    stubLocation();
    const routes: Record<string, unknown> = {};
    server(routes);
    render(<ProjectsPage />);
    expect((await screen.findByRole("alert")).textContent).toContain("Chưa tải được dự án");
    expect(screen.queryByText("Đang tải dự án…")).toBeNull();
    routes["GET /v1/projects"] = { projects: [PROJECT] };
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Giải tích 1")).toBeTruthy();
  });

  it("tells that the project was saved in a toast, which a long page cannot hide", async () => {
    stubLocation("?edit=p1");
    server({ "GET /v1/projects": { projects: [PROJECT] }, "GET /v1/projects/p1/documents": { documents: [] }, "PATCH /v1/projects/p1": PROJECT });
    render(<ProjectsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Lưu dự án" }));
    expect((await screen.findByText("Đã lưu thông tin dự án.")).closest(".bk-toasts")).toBeTruthy();
  });

  it("uploads one document at a time and says so while it runs", async () => {
    stubLocation("?edit=p1");
    let finish: (value: Response) => void = () => {};
    let posts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "POST") { posts += 1; return new Promise<Response>(resolve => { finish = resolve; }); }
      return new Response(JSON.stringify(String(input) === "/v1/projects" ? { projects: [PROJECT] } : { documents: [] }));
    });
    render(<ProjectsPage />);
    const input = await screen.findByLabelText("Chọn tài liệu cho dự án") as HTMLInputElement;
    const file = new File(["x"], "a.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByText("Đang tải lên…")).toBeTruthy();
    expect(input.disabled).toBe(true);
    fireEvent.change(input, { target: { files: [file] } });
    expect(posts).toBe(1);
    finish(new Response(JSON.stringify({ id: "d1", filename: "goc.pdf", duplicate: true })));
    expect(await screen.findByText(/Dự án đã có tài liệu này \(goc\.pdf\)/)).toBeTruthy();
    expect(input.disabled).toBe(false);
  });
});

describe("deleting a project", () => {
  it("is possible only with the project's name typed again", async () => {
    stubLocation("?edit=p1");
    const calls = server({ "GET /v1/projects": { projects: [PROJECT] }, "GET /v1/projects/p1/documents": { documents: [] },
                           "POST /v1/projects/p1/delete": { deleted: true, documents: 2, conversations: 1 } });
    render(<ProjectsPage />);
    const button = await screen.findByRole("button", { name: "Xóa vĩnh viễn" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Nhập lại tên dự án để xóa"), { target: { value: "Giải tích" } });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Nhập lại tên dự án để xóa"), { target: { value: "Giải tích 1" } });
    fireEvent.click(button);
    expect(await screen.findByText(/Đã xóa dự án Giải tích 1 và 2 tài liệu. 1 cuộc trò chuyện vẫn được giữ/)).toBeTruthy();
    const deleted = calls.find(call => call.url === "/v1/projects/p1/delete");
    expect(JSON.parse(String(deleted?.init?.body))).toEqual({ name: "Giải tích 1" });
  });
});

describe("ProjectHomePage", () => {
  const renderHome = () => render(
    <MemoryRouter initialEntries={["/projects/p1"]}><Routes><Route path="/projects/:projectId" element={<ProjectHomePage />} /></Routes></MemoryRouter>);

  it("starts a project chat with the question for the chat page", async () => {
    stubLocation();
    server({ "GET /v1/projects/p1": PROJECT, "GET /v1/chat/sessions?project_id=p1": { sessions: [] },
             "GET /v1/projects/p1/documents": { documents: [] } });
    renderHome();
    expect(await screen.findByRole("heading", { name: "Giải tích 1" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Bắt đầu trò chuyện trong dự án"), { target: { value: "Đạo hàm là gì?" } });
    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu trò chuyện" }));
    expect(sessionStorage.getItem("project-p1-launch-question")).toBe("Đạo hàm là gì?");
    expect(assign).toHaveBeenCalledWith("/?project_id=p1");
  });

  it("says that a deleted project is gone instead of loading for ever", async () => {
    stubLocation();
    server({});
    renderHome();
    expect(await screen.findByRole("heading", { level: 1, name: "Không tìm thấy dự án" })).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("có thể đã bị xóa");
    expect(screen.queryByText("Đang tải dự án…")).toBeNull();
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    expect(screen.getByRole("link", { name: "Về danh sách dự án" }).getAttribute("href")).toBe("/projects");
  });

  it("offers «Thử lại» when the project did not load", async () => {
    stubLocation();
    let down = true;
    vi.spyOn(globalThis, "fetch").mockImplementation(async input => down ? new Response("{}", { status: 500 })
      : new Response(JSON.stringify(String(input) === "/v1/projects/p1" ? PROJECT : { sessions: [], documents: [] })));
    renderHome();
    const again = await screen.findByRole("button", { name: "Thử lại" });
    down = false;
    fireEvent.click(again);
    expect(await screen.findByRole("heading", { name: "Giải tích 1" })).toBeTruthy();
  });

  it("brings the conversations after the first page with «Xem thêm»", async () => {
    stubLocation();
    server({ "GET /v1/projects/p1": PROJECT, "GET /v1/projects/p1/documents": { documents: [] },
             "GET /v1/chat/sessions?project_id=p1": { sessions: [{ id: "s1", title: "Câu mới" }], has_more: true, next_offset: 50 },
             "GET /v1/chat/sessions?project_id=p1&offset=50": { sessions: [{ id: "s2", title: "Câu cũ" }], has_more: false } });
    renderHome();
    fireEvent.click(await screen.findByRole("button", { name: "Xem thêm" }));
    expect(await screen.findByText("Câu cũ")).toBeTruthy();
    expect(screen.getByText("Câu mới")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Xem thêm" })).toBeNull();
  });

  it("refuses a document over 20 MB before uploading", async () => {
    stubLocation();
    const calls = server({ "GET /v1/projects/p1": PROJECT, "GET /v1/chat/sessions?project_id=p1": { sessions: [] },
                           "GET /v1/projects/p1/documents": { documents: [] } });
    renderHome();
    await screen.findByRole("heading", { name: "Giải tích 1" });
    const big = new File([new Uint8Array(20 * 1024 * 1024 + 1)], "big.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("Chọn tài liệu dự án"), { target: { files: [big] } });
    expect(await screen.findByText("Tài liệu tối đa 20 MB.")).toBeTruthy();
    expect(calls.some(call => call.init?.method === "POST")).toBe(false);
  });

  it("uploads one document at a time (F123)", async () => {
    stubLocation();
    let finish: (value: Response) => void = () => {};
    const posts: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST") { posts.push(url); return new Promise<Response>(resolve => { finish = resolve; }); }
      if (url === "/v1/projects/p1") return new Response(JSON.stringify(PROJECT));
      if (url.startsWith("/v1/chat/sessions")) return new Response('{"sessions": []}');
      return new Response('{"documents": []}');
    });
    renderHome();
    await screen.findByRole("heading", { name: "Giải tích 1" });
    const file = new File(["x"], "a.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("Chọn tài liệu dự án"), { target: { files: [file] } });
    expect(await screen.findByText("Đang tải a.pdf lên…")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Thêm tài liệu dự án" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Chọn tài liệu dự án"), { target: { files: [file] } });
    expect(posts).toHaveLength(1);
    finish(new Response("{}"));
    expect(await screen.findByText("Đã thêm a.pdf vào tài liệu dự án.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Thêm tài liệu dự án" }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("openProjectChat", () => {
  it("carries the question in the address when the browser blocks storage (F124)", () => {
    stubLocation();
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => { throw new Error("blocked"); });
    openProjectChat("p1", "s1", "Đạo hàm là gì?");
    expect(assign).toHaveBeenCalledWith("/?project_id=p1&session_id=s1&question=%C4%90%E1%BA%A1o+h%C3%A0m+l%C3%A0+g%C3%AC%3F");
  });
});
