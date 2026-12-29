import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Composer, type ComposerHandle } from "../chat/Composer";
import { appPage } from "../layout/navigate";
import { forgetWorkFolder, type WorkFolderState } from "../setup/workFolder";
import { WorkFolderPage } from "./WorkFolderPage";

const FOLDER = "D:\\Học tập\\Giải tích";
const change = { id: "0123456789abcdef", at: 1_798_000_000, folder: FOLDER, summary: "Sửa tiêu đề", state: "done" as const,
                 files: [{ path: "bai1.md", action: "edit" as const, is_folder: false, added: 1, removed: 1 }] };

/** The app's answers; ``chosen`` is what its dialog gives. */
function server(state: WorkFolderState, chosen = { path: FOLDER, error: "" }) {
  const calls: string[] = [];
  let now = state;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (init?.method === "POST") calls.push(`${url} ${init.body}`);
    if (url === "/v1/work-folder/choose") { now = { ...now, folder: chosen.path || now.folder }; return new Response(JSON.stringify(chosen)); }
    if (url === "/v1/work-folder/clear") now = { ...now, folder: null };
    if (url.endsWith("/undo")) return new Response(JSON.stringify({ ...change, state: "undone" }));
    return new Response(JSON.stringify(url.startsWith("/v1/work-folder") ? now : {}));
  });
  return calls;
}
const EMPTY: WorkFolderState = { folder: null, problem: null, can_choose: true, changes: [] };

afterEach(() => { vi.restoreAllMocks(); forgetWorkFolder(); delete window.pywebview; });

describe("WorkFolderPage", () => {
  it("chooses through the app's dialog, sending no path, and gives the folder up", async () => {
    const calls = server(EMPTY);
    render(<WorkFolderPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Chọn thư mục" }));
    expect(await screen.findByText(FOLDER)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Bỏ thư mục" }));
    await screen.findByRole("button", { name: "Chọn thư mục" });
    expect(calls).toEqual(["/v1/work-folder/choose {}", "/v1/work-folder/clear {}"]);
    expect(appPage("/settings/folder")).toBe("/settings/folder");
  });

  it("uses the window's bridge when there is one, and says why a folder was refused", async () => {
    const calls = server(EMPTY);
    window.pywebview = { api: { pick_folder: async () => ({ path: "", error: "Không chọn cả ổ đĩa được." }) } };
    render(<WorkFolderPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Chọn thư mục" }));
    expect((await screen.findByRole("alert")).textContent).toContain("cả ổ đĩa");
    expect(calls).toEqual([]);
  });

  it("cannot choose without the app's window", async () => {
    server({ ...EMPTY, can_choose: false });
    render(<WorkFolderPage />);
    expect(await screen.findByRole("button", { name: "Chọn thư mục" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/chạy dưới dạng app/)).toBeTruthy();
  });

  it("undoes an earlier change", async () => {
    server({ ...EMPTY, folder: FOLDER, changes: [change] });
    render(<WorkFolderPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Hoàn tác: Sửa tiêu đề" }));
    expect(await screen.findByText("Đã hoàn tác")).toBeTruthy();
  });
});

describe("the folder in the message box", () => {
  const box = (projectId: string | null = null) =>
    render(<Composer ref={createRef<ComposerHandle>()} projectId={projectId} sessionId="s" busy={false} placeholder="" onSend={vi.fn()} onNotice={vi.fn()} />);

  it("shows its name and offers another one", async () => {
    server({ ...EMPTY, folder: FOLDER });
    box();
    const link = await screen.findByRole("link", { name: "Giải tích" });
    expect(link.getAttribute("href")).toBe("/settings/folder");
    fireEvent.click(screen.getByRole("button", { name: "Thêm tác vụ hoặc đính kèm" }));
    expect(within(screen.getByRole("menu")).getByRole("menuitem", { name: /Đổi thư mục làm việc/ })).toBeTruthy();
  });

  it("is not in a project's chat, which does not use the agent's tools", async () => {
    server({ ...EMPTY, folder: FOLDER });
    box("p1");
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)); });
    expect(screen.queryByRole("link", { name: "Giải tích" })).toBeNull();
  });
});
