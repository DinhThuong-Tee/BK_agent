import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Shell } from "./Shell";

describe("Shell", () => {
  it("pins the menu on the left, marks the active page and keeps the page class names", () => {
    const { container } = render(<Shell active="/skills" className="connections-shell"><p>nội dung</p></Shell>);
    expect(container.querySelector("main.shell.connections-shell > aside.app-menu + p")?.textContent).toBe("nội dung");
    expect(container.querySelector("header.app-header")).toBeNull();
    const menu = container.querySelector<HTMLElement>("aside.app-menu")!;
    expect(menu.hasAttribute("inert")).toBe(false);
    expect(within(menu).getByRole("link", { current: true }).getAttribute("href")).toBe("/settings/personal");
    expect(within(menu).getAllByRole("link").map(link => link.getAttribute("href"))).toEqual(["/", "/", "/projects", "/settings/personal", "/settings/personal"]);
    // the settings pages are tabs of their own (SettingsTabs.tsx), not a second column
    expect(container.querySelector(".settings-nav")).toBeNull();
  });

  it("puts the avatar, name and status at the bottom, linking to Cá nhân hóa", () => {
    const { container } = render(<Shell active="/" status="Đã sẵn sàng" sidebarExtra={<p>danh sách</p>}><p /></Shell>);
    const menu = container.querySelector<HTMLElement>("aside.app-menu")!;
    const account = menu.lastElementChild as HTMLAnchorElement;
    expect(account.matches("a.app-menu-account")).toBe(true);
    expect(account.getAttribute("href")).toBe("/settings/personal");
    expect(account.querySelector(".app-avatar")?.textContent).toBe("SV");
    expect(account.textContent).toContain("Đã sẵn sàng");
    expect(within(menu).getByText("danh sách")).toBeTruthy();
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
    fireEvent.click(screen.getByRole("button", { name: "Tối" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("bk-theme")).toBe("dark");
  });
});
