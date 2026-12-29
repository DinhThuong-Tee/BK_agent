import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { visible } from "./ChangedLines";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(),
  ...extra });
const action = {
  type: "file_changes" as const, call_id: "c1", nonce: "n".repeat(64), folder: "D:\\Học tập\\Giải tích", summary: "Sửa tiêu đề",
  expires_at: new Date(Date.now() + 600_000).toISOString(),
  files: [
    { path: "bai1.md", action: "edit" as const, is_folder: false, added: 1, removed: 1, size: null, lines: [
      { kind: "same" as const, text: "đầu", old: 1, new: 1 }, { kind: "del" as const, text: "# Bài 1", old: 2, new: null },
      { kind: "add" as const, text: "# <b>Bài một</b>\u202e", old: null, new: 2 }, { kind: "gap" as const, text: "", old: null, new: null }] },
    { path: "cu/nhap.txt", action: "delete" as const, is_folder: false, added: 0, removed: 0, size: "2 KB", lines: [] },
  ],
};
const done = { type: "file_changes_done" as const, change_id: "0123456789abcdef", folder: "D:\\Học tập\\Giải tích",
               files: [{ path: "bai1.md", action: "edit" as const, is_folder: false, added: 1, removed: 1 }] };

afterEach(() => vi.restoreAllMocks());

describe("FileChangesCard", () => {
  it("shows every changed line as text and answers once with the card's nonce", () => {
    const context = ctx();
    const { container } = render(<ActionCard action={action} ctx={context} />);
    const lines = screen.getByRole("region", { name: "Thay đổi của bai1.md" });
    expect(lines.querySelector(".is-del code")?.textContent).toBe("Bớt: # Bài 1");
    expect(lines.querySelector(".is-add code")?.textContent).toBe("Thêm: # <b>Bài một</b>⟦U+202E⟧");
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByText(/Cả tệp \(2 KB\)/)).toBeTruthy();
    expect([...container.querySelectorAll("details")].every(item => item.open)).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    expect(context.answerCall).toHaveBeenCalledWith({ call_id: "c1", nonce: action.nonce, allow: true }, "Cho phép một lần");
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText(/luôn cho phép/i)).toBeNull();
  });

  it("declines with the feedback, and has no buttons when expired or replayed", () => {
    const context = ctx();
    const { unmount } = render(<ActionCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Từ chối và góp ý" }));
    fireEvent.change(screen.getByLabelText("Góp ý cho agent"), { target: { value: "Đừng xóa tệp" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi góp ý" }));
    expect(context.answerCall).toHaveBeenCalledWith({ call_id: "c1", nonce: action.nonce, allow: false }, "Đừng xóa tệp");
    unmount();
    const expired = render(<ActionCard action={{ ...action, expires_at: new Date(0).toISOString() }} ctx={ctx()} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/hết hạn/)).toBeTruthy();
    expired.unmount();
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows the old and the new place of a moved file, hidden characters written out", () => {
    const moved = [{ path: "de thi.pdf", to: "Đề thi/de thi.pdf", action: "move" as const, is_folder: false, added: 0, removed: 0, size: null, lines: [] },
                   { path: "Cũ/a.md", to: "Cũ/b\u202e.md", action: "move" as const, is_folder: false, added: 0, removed: 0, size: null, lines: [] },
                   { path: "Cũ", to: "Kỳ 1/Cũ", action: "move" as const, is_folder: true, added: 0, removed: 0, size: "12 tệp, 3 MB", lines: [] }];
    const { container } = render(<ActionCard action={{ ...action, files: moved }} ctx={ctx()} />);
    expect([...container.querySelectorAll(".file-change-move")].map(item => item.textContent)).toEqual([
      "Chuyển de thi.pdf →thành Đề thi/de thi.pdf", "Đổi tên Cũ/a.md →thành Cũ/b⟦U+202E⟧.md",
      "Chuyển thư mục Cũ →thành Kỳ 1/Cũ (cả thư mục: 12 tệp, 3 MB)"]);
    expect(container.querySelector("details")).toBeNull();
    expect(screen.getByRole("button", { name: "Cho phép một lần" })).toBeTruthy();
  });

  it("names no folder when the files are anywhere on the computer", () => {
    render(<ActionCard action={{ ...action, folder: "", files: [{ ...action.files[1], path: "D:/cu/nhap.txt" }] }} ctx={ctx()} />);
    expect(screen.getByText("1 tệp trên máy này")).toBeTruthy();
    expect(screen.getByText("D:/cu/nhap.txt")).toBeTruthy();
  });

  it("writes out what cannot be seen", () => {
    expect(visible("a\u200bb\u2066c\ufeff\u0007")).toBe("a⟦U+200B⟧b⟦U+2066⟧c⟦U+FEFF⟧⟦U+0007⟧");
    expect(visible("Điểm\tgiữa kỳ")).toBe("Điểm\tgiữa kỳ");
  });
});

describe("FileChangesDoneCard", () => {
  it("undoes, and says why when it cannot", async () => {
    const answers = [new Response(JSON.stringify({ detail: "Chưa hoàn tác: «bai1.md» đã được sửa sau đó." }), { status: 409 }),
                     new Response(JSON.stringify({ id: done.change_id, state: "undone" }))];
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => answers.shift()!);
    render(<ActionCard action={done} ctx={ctx()} />);
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    await screen.findByText(/đã được sửa sau đó/);
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    await screen.findByText(/Đã hoàn tác/);
    expect(fetch.mock.calls.every(([url]) => url === `/v1/files/changes/${done.change_id}/undo`)).toBe(true);
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
  });

  it("points to the settings page when replayed", () => {
    render(<ActionCard action={done} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("link", { name: "Cài đặt → Tệp trên máy" }).getAttribute("href")).toBe("/settings/files");
  });
});
