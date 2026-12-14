import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Shell } from "./Shell";

describe("Shell", () => {
  it("marks the active page and keeps the old class names", () => {
    const { container } = render(<Shell active="/skills" className="connections-shell"><p>nội dung</p></Shell>);
    expect(container.querySelector("main.shell.connections-shell > aside.sidebar")).not.toBeNull();
    const current = screen.getByRole("link", { current: "page" });
    expect(current.getAttribute("href")).toBe("/skills");
    expect(screen.getByText("nội dung")).toBeTruthy();
  });

  it("starts a real new conversation (the old link reopened the last chat)", () => {
    localStorage.setItem("chat-session-id", "old-session");
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    render(<Shell active="/skills"><p /></Shell>);
    fireEvent.click(screen.getByRole("button", { name: /Cuộc trò chuyện mới/ }));
    expect(localStorage.getItem("chat-session-id")).toBeNull();
    expect(assign).toHaveBeenCalledWith("/");
    vi.unstubAllGlobals();
  });

  it("switches and remembers the theme", () => {
    render(<Shell active="/"><p /></Shell>);
    fireEvent.click(screen.getByRole("button", { name: /Sinh viên/ }));
    fireEvent.click(screen.getByRole("button", { name: "Tối" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("bk-theme")).toBe("dark");
  });

  it("collapses the desktop sidebar and remembers it", () => {
    const { container } = render(<Shell active="/"><p /></Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Thu gọn / mở thanh bên" }));
    expect(container.querySelector("main")!.classList.contains("sidebar-collapsed")).toBe(true);
    expect(localStorage.getItem("bk-sidebar-collapsed")).toBe("1");
  });

  it("makes the page behind the open drawer unreachable on a narrow screen (F080)", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: true, media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
    const { container } = render(<Shell active="/"><p>nội dung</p></Shell>);
    const page = screen.getByText("nội dung");
    const sidebar = container.querySelector("aside.sidebar")!;
    expect(sidebar.hasAttribute("inert")).toBe(true);
    expect(page.hasAttribute("inert")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Mở thanh bên" }));
    expect(sidebar.hasAttribute("inert")).toBe(false);
    expect(page.hasAttribute("inert")).toBe(true);
    vi.unstubAllGlobals();
  });
});
