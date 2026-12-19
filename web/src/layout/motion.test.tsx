import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Skeleton } from "./EmptyState";
import { withViewTransition } from "./motion";

const setStart = (value: unknown) => Object.defineProperty(document, "startViewTransition", { value, configurable: true });

afterEach(() => {
  Reflect.deleteProperty(document, "startViewTransition");
  delete document.documentElement.dataset.motion;
  delete document.documentElement.dataset.vt;
});

describe("withViewTransition", () => {
  it("runs the change at once where the browser has no View Transitions", () => {
    const update = vi.fn();
    withViewTransition(update, "theme");
    expect(update).toHaveBeenCalledTimes(1);
    expect(document.documentElement.dataset.vt).toBeUndefined();
  });

  it("runs it inside one, named on <html> until it ends, when the motion is on", async () => {
    let finish!: () => void;
    const start = vi.fn((callback: () => void) => {
      callback();
      return { finished: new Promise<void>(resolve => { finish = resolve; }) };
    });
    setStart(start);
    const update = vi.fn();
    withViewTransition(update, "tabs");
    expect(start).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledTimes(1);
    expect(document.documentElement.dataset.vt).toBe("tabs");
    finish();
    await Promise.resolve(); await Promise.resolve();
    expect(document.documentElement.dataset.vt).toBeUndefined();
  });

  it("does not animate when the motion is off", () => {
    const start = vi.fn();
    setStart(start);
    document.documentElement.dataset.motion = "off";
    const update = vi.fn();
    withViewTransition(update, "theme");
    expect(start).not.toHaveBeenCalled();
    expect(update).toHaveBeenCalledTimes(1);
  });
});

describe("Skeleton", () => {
  it("draws grey rows and keeps the words for screen readers", () => {
    const { container } = render(<Skeleton text="Đang tải skills…" rows={4} />);
    expect(screen.getByRole("status").textContent).toBe("Đang tải skills…");
    expect(container.querySelectorAll(".skeleton-row")).toHaveLength(4);
    render(<Skeleton text="Đang tải…" rows={2} kind="line" />);
    expect(document.querySelectorAll(".skeleton-line")).toHaveLength(2);
  });
});
