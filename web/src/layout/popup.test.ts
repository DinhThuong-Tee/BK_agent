import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import { askConfirm, showToast } from "./popup";

describe("askConfirm", () => {
  it("answers yes only from the confirm button, then removes the box", async () => {
    const answer = askConfirm("Xóa tệp “a.txt”?", { title: "Xóa tệp?", confirmLabel: "Xóa", danger: true });
    const box = screen.getByRole("dialog", { name: "Xóa tệp?" });
    expect(box.textContent).toContain("Xóa tệp “a.txt”?");
    expect(document.activeElement).toBe(within(box).getByRole("button", { name: "Hủy" }));  // danger: Hủy has the focus
    fireEvent.click(within(box).getByRole("button", { name: "Xóa" }));
    await expect(answer).resolves.toBe(true);
    expect(document.querySelector(".bk-confirm")).toBeNull();
  });

  it("answers no from Hủy, × and Esc", async () => {
    for (const close of [
      (box: HTMLElement) => fireEvent.click(within(box).getByRole("button", { name: "Hủy" })),
      (box: HTMLElement) => fireEvent.click(within(box).getByRole("button", { name: "Đóng" })),
      (box: HTMLElement) => fireEvent(box, new Event("cancel", { cancelable: true })),
    ]) {
      const answer = askConfirm("Tiếp tục?");
      close(screen.getByRole("dialog", { name: "Xác nhận" }));
      await expect(answer).resolves.toBe(false);
    }
    expect(document.querySelector(".bk-confirm")).toBeNull();
  });

  it("never puts the text in as HTML", async () => {
    const answer = askConfirm("<img src=x onerror=alert(1)>");
    const box = screen.getByRole("dialog");
    expect(box.querySelector("img")).toBeNull();
    fireEvent.click(within(box).getByRole("button", { name: "Hủy" }));
    await answer;
  });
});

describe("showToast", () => {
  afterEach(() => vi.useRealTimers());

  it("stacks notices at the top right and drops them after a while or on ×", () => {
    vi.useFakeTimers();
    showToast("Đã lưu tệp.", "success");
    showToast("Không lưu được tệp.", "error");
    const stack = document.querySelector(".bk-toasts")!;
    expect(stack.children).toHaveLength(2);
    expect(screen.getByRole("alert").textContent).toContain("Không lưu được tệp.");
    fireEvent.click(within(screen.getByRole("alert")).getByRole("button", { name: "Đóng thông báo" }));
    expect(stack.children).toHaveLength(1);
    vi.advanceTimersByTime(5000);
    expect(document.querySelector(".bk-toasts")).toBeNull();
  });
});
