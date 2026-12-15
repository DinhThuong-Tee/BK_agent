import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Shell } from "./Shell";

describe("Shell", () => {
  it("marks the active page in the avatar menu and keeps the page class names", () => {
    const { container } = render(<Shell active="/skills" className="connections-shell"><p>nội dung</p></Shell>);
    expect(container.querySelector("main.shell.connections-shell > header.app-header")).not.toBeNull();
    expect(container.querySelector("main.shell > aside.app-menu")).not.toBeNull();
    const current = within(container.querySelector<HTMLElement>("aside.app-menu")!).getByRole("link", { current: "page" });
    expect(current.getAttribute("href")).toBe("/skills");
    expect(screen.getByText("nội dung")).toBeTruthy();
  });

  it("shows the left settings column only on a settings page", () => {
    const { container, unmount } = render(<Shell active="/settings/models" className="connections-shell"><p>nội dung</p></Shell>);
    const column = within(container.querySelector<HTMLElement>("nav.settings-nav")!);
    expect(column.getAllByRole("link").map(link => link.getAttribute("href")))
      .toEqual(["/connections", "/skills", "/mcp", "/settings/models", "/settings/personal"]);
    expect(column.getByRole("link", { current: "page" }).textContent).toBe("Cài đặt model");
    expect(container.querySelector(".settings-layout > nav.settings-nav + p")?.textContent).toBe("nội dung");
    unmount();
    for (const page of ["/", "/projects"] as const) {
      const other = render(<Shell active={page}><p /></Shell>);
      expect(other.container.querySelector(".settings-nav")).toBeNull();
      other.unmount();
    }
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

  it("opens the menu from the avatar and closes it with Esc, a click outside or a picked link", () => {
    const { container } = render(<Shell active="/" sidebarExtra={<p>danh sách</p>}><p>nội dung</p></Shell>);
    const menu = container.querySelector("aside.app-menu")!;
    const avatar = screen.getByRole("button", { name: /Mở menu/ });
    expect(menu.hasAttribute("inert")).toBe(true);
    expect(screen.getByText("danh sách")).toBeTruthy();

    fireEvent.click(avatar);
    expect(avatar.getAttribute("aria-expanded")).toBe("true");
    expect(menu.hasAttribute("inert")).toBe(false);
    fireEvent.click(screen.getByText("danh sách"));  // inside: stays open
    expect(avatar.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(avatar.getAttribute("aria-expanded")).toBe("false");
    expect(menu.hasAttribute("inert")).toBe(true);

    fireEvent.click(avatar);
    fireEvent.click(screen.getByText("nội dung"));
    expect(avatar.getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(avatar);
    const link = screen.getByRole("link", { name: "Dự án" });
    link.addEventListener("click", event => event.preventDefault());  // jsdom does not navigate
    fireEvent.click(link);
    expect(avatar.getAttribute("aria-expanded")).toBe("false");
  });
});
