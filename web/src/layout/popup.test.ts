import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import { afterExit, askConfirm, showToast } from "./popup";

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

describe("a toast with an action", () => {
  it("runs it once and goes away", () => {
    const run = vi.fn();
    showToast("Đã thay chữ.", "info", { label: "Hoàn tác", run });
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    expect(run).toHaveBeenCalledTimes(1);
    expect(document.querySelector(".bk-toasts")).toBeNull();
  });
});

describe("afterExit", () => {
  afterEach(() => vi.restoreAllMocks());

  it("goes on at once when the node has no leaving animation (motion off, tests)", () => {
    const node = document.createElement("div");
    const done = vi.fn();
    afterExit(node, "is-leaving", done);
    expect(node.classList.contains("is-leaving")).toBe(true);
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("waits for its own animation, not a child's or the countdown bar's, with a timer behind it", () => {
    vi.useFakeTimers();
    const node = document.createElement("div");
    const child = document.createElement("span");
    node.append(child);
    vi.spyOn(window, "getComputedStyle").mockReturnValue({ animationName: "bk-toast-out" } as CSSStyleDeclaration);
    const done = vi.fn();
    afterExit(node, "is-leaving", done);
    const ended = (target: Element, animationName: string, pseudoElement = "") => {
      const event = new Event("animationend", { bubbles: true });
      Object.assign(event, { animationName, pseudoElement });
      target.dispatchEvent(event);
    };
    ended(child, "bk-toast-out");
    ended(node, "bk-countdown", "::after");
    expect(done).not.toHaveBeenCalled();
    ended(node, "bk-toast-out");
    expect(done).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(1000);
    expect(done).toHaveBeenCalledTimes(1);  // the timer does not run it twice

    const late = vi.fn();
    afterExit(document.createElement("div"), "is-leaving", late);
    vi.advanceTimersByTime(600);
    expect(late).toHaveBeenCalledTimes(1);  // no animationend came
    vi.useRealTimers();
  });
});
