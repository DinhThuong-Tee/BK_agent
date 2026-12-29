import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Composer, type ComposerHandle } from "../chat/Composer";
import { forgetFiles, type ComputerFiles } from "../files/computerFiles";
import { appPage } from "../layout/navigate";
import { FilesPage } from "./FilesPage";

const change = { id: "0123456789abcdef", at: 1_798_000_000, summary: "Xóa nháp", state: "done" as const,
                 files: [{ path: "D:/Bài tập/nhap.txt", action: "delete" as const, is_folder: false, added: 0, removed: 0 }] };
const copy = { id: "bcdfghjkmnpq", at: 1_798_000_000, name: "de (bản sửa).docx", source: "D:/Bài tập/de.docx", summary: "Đổi hạn nộp",
               kind: "word" as const, added: 1, removed: 1, size: 9000 };
const OFF: ComputerFiles = { on: false, drives: ["C", "D"], changes: [], copies: [] };

function server(state: ComputerFiles) {
  const calls: string[] = [];
  let now = state;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (init?.method === "POST") calls.push(`${url} ${init.body}`);
    if (url === "/v1/files/on" || url === "/v1/files/off") now = { ...now, on: url.endsWith("on") };
    if (url.endsWith("/discard")) now = { ...now, copies: [] };
    if (url.endsWith("/undo")) return new Response(JSON.stringify({ ...change, state: "undone" }));
    return new Response(JSON.stringify(url.startsWith("/v1/files") ? now : {}));
  });
  return calls;
}

afterEach(() => { vi.restoreAllMocks(); forgetFiles(); document.body.replaceChildren(); });

describe("FilesPage", () => {
  it("turns the switch on and off, sending no path", async () => {
    const calls = server(OFF);
    render(<FilesPage />);
    const box = await screen.findByRole("checkbox", { name: "Cho BK-Agent xem tệp trên máy này" });
    expect(box).toHaveProperty("checked", false);
    fireEvent.click(box);
    await screen.findByText(/Đang bật, gồm các ổ C:, D:/);
    fireEvent.click(box);
    await screen.findByText(/Đang tắt/);
    expect(calls).toEqual(["/v1/files/on {}", "/v1/files/off {}"]);
    expect(appPage("/settings/files")).toBe("/settings/files");
  });

  it("undoes a change and drops a copy after a question", async () => {
    const calls = server({ ...OFF, on: true, changes: [change], copies: [copy] });
    render(<FilesPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Hoàn tác: Xóa nháp" }));
    expect(await screen.findByText("Đã hoàn tác")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Bỏ: de (bản sửa).docx" }));
    const question = document.querySelector<HTMLElement>(".bk-confirm")!;
    expect(question.textContent).toContain("Tệp gốc và bản bạn đã tải về vẫn còn");
    fireEvent.click(within(question).getByText("Bỏ"));
    await vi.waitFor(() => expect(screen.queryByText("de (bản sửa).docx")).toBeNull());
    expect(calls).toEqual([`/v1/files/changes/${change.id}/undo {}`, `/v1/files/copies/${copy.id}/discard {}`]);
  });
});

describe("the files of the computer in the message box", () => {
  const box = (projectId: string | null = null) =>
    render(<Composer ref={createRef<ComposerHandle>()} projectId={projectId} sessionId="s" busy={false} placeholder="" onSend={vi.fn()} onNotice={vi.fn()} />);

  it("says that the agent may look at them, and starts a request", async () => {
    server({ ...OFF, on: true });
    box();
    expect((await screen.findByRole("link", { name: "Tệp trên máy" })).getAttribute("href")).toBe("/settings/files");
    fireEvent.click(screen.getByRole("button", { name: "Thêm tác vụ hoặc đính kèm" }));
    fireEvent.click(within(screen.getByRole("menu")).getByRole("menuitem", { name: /Tìm tài liệu trên máy/ }));
    expect(screen.getByRole("textbox")).toHaveProperty("value", "Tìm trong máy tài liệu về: ");
  });

  it("is not in a project's chat, which does not use the agent's tools, nor shown while it is off", async () => {
    server({ ...OFF, on: true });
    const { unmount } = box("p1");
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)); });
    expect(screen.queryByRole("link", { name: "Tệp trên máy" })).toBeNull();
    unmount();
    forgetFiles();
    vi.restoreAllMocks();
    server(OFF);
    box();
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)); });
    expect(screen.queryByRole("link", { name: "Tệp trên máy" })).toBeNull();
  });
});
