import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { forgetFiles } from "../files/computerFiles";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(),
  ...extra });
const ID = "bcdfghjkmnpq";
const action = { type: "file_copy" as const, copy_id: ID, name: "de (bản sửa).docx", source: "D:/Bài tập/de.docx", summary: "Đổi hạn nộp.", kind: "word" as const, added: 1, removed: 1 };
const details = { id: ID, at: 1_798_000_000, name: action.name, source: action.source, summary: action.summary, kind: "word", added: 1, removed: 1, size: 9000, cut: false,
                  lines: [{ kind: "del", text: "Hạn: thứ hai", old: 1, new: null }, { kind: "add", text: "Hạn: <b>thứ sáu</b>", old: null, new: 1 }] };

function server(answers: Record<string, unknown>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async input => {
    const found = answers[String(input)];
    return found === undefined ? new Response(JSON.stringify({ detail: "App không còn giữ bản sửa này." }), { status: 404 }) : new Response(JSON.stringify(found));
  });
}

afterEach(() => { vi.restoreAllMocks(); forgetFiles(); delete window.pywebview; });

describe("FileCopyCard", () => {
  it("loads nothing until it is opened, then shows the pages of both sides and the changed lines", async () => {
    const fetch = server({ [`/v1/files/copies/${ID}`]: details, [`/v1/files/copies/${ID}/view?side=new`]: { pages: 2, text: "", note: "" },
                           [`/v1/files/copies/${ID}/view?side=old`]: { pages: 0, text: "Hạn: thứ hai\r\nHết\u202e", note: "Máy không có Word." } });
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.getByText("D:/Bài tập/de.docx").closest("p")?.textContent).toContain("giữ nguyên");
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Xem bản sửa" }));
    const dialog = await screen.findByRole("dialog", { name: action.name });
    const pages = await within(dialog).findAllByRole("img");
    expect(pages.map(page => page.getAttribute("src"))).toEqual([0, 1].map(page => `/v1/files/copies/${ID}/pages/${page}?side=new&width=1400`));
    expect(pages[1].getAttribute("alt")).toBe("Trang 2/2");
    fireEvent.click(within(dialog).getByRole("tab", { name: "Bản gốc" }));
    expect((await within(dialog).findByText(/Hạn: thứ hai/)).textContent).toBe("Hạn: thứ hai\nHết⟦U+202E⟧");
    expect(within(dialog).getByText("Máy không có Word.")).toBeTruthy();
    fireEvent.keyDown(within(dialog).getByRole("tab", { name: "Bản gốc" }), { key: "ArrowRight" });
    expect(within(dialog).getByRole("tab", { name: "Chỗ đã đổi" }).getAttribute("aria-selected")).toBe("true");
    expect(dialog.querySelector(".is-add code")?.textContent).toBe("Thêm: Hạn: <b>thứ sáu</b>");
    expect(dialog.querySelector("b")).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Đóng" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("saves through the window by the copy's id, and says why it was refused", async () => {
    const save_copy = vi.fn().mockResolvedValueOnce({ path: "D:/de (bản sửa).docx", error: "" }).mockResolvedValueOnce({ path: "", error: "Chưa lưu: đó là tệp gốc." });
    window.pywebview = { api: { open_external: vi.fn(), save_text: vi.fn(), save_copy } };
    render(<ActionCard action={action} ctx={ctx()} />);
    const button = screen.getByRole("button", { name: `Tải về: ${action.name}` });
    fireEvent.click(button);
    await screen.findByText(/Đã lưu bản sửa: D:/);
    await waitFor(() => expect(button).toHaveProperty("disabled", false));
    fireEvent.click(button);
    await screen.findByText(/đó là tệp gốc/);
    expect(save_copy.mock.calls).toEqual([[ID], [ID]]);
  });

  it("says so when the app no longer has the copy", async () => {
    server({});
    render(<ActionCard action={{ ...action, source: "" }} ctx={ctx()} />);
    fireEvent.click(screen.getByRole("button", { name: "Xem tệp" }));
    expect((await screen.findByRole("alert")).textContent).toContain("không còn giữ");
  });
});

describe("AllowFilesCard", () => {
  const allow = { type: "allow_files" as const, question: "trong máy tôi có tài liệu về xác suất không?" };

  it("turns the switch on and asks again", async () => {
    const fetch = server({ "/v1/files/on": { on: true, drives: [], changes: [], copies: [] } });
    const context = ctx();
    render(<ActionCard action={allow} ctx={context} />);
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cho phép xem tệp" }));
    await waitFor(() => expect(context.ask).toHaveBeenCalledWith(allow.question));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("asks nothing when it could not be turned on, and only links when replayed", async () => {
    server({});
    const context = ctx();
    const { unmount } = render(<ActionCard action={allow} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Cho phép xem tệp" }));
    await screen.findByRole("alert");
    expect(context.ask).not.toHaveBeenCalled();
    unmount();
    render(<ActionCard action={allow} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("link").getAttribute("href")).toBe("/settings/files");
  });
});
