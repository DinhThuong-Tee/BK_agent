import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Shell } from "./Shell";

describe("Shell", () => {
  it("pins the menu on the left, marks the active page and keeps the page class names", () => {
    const { container } = render(<Shell active="/skills" className="connections-shell"><p>nội dung</p></Shell>);
    expect(container.querySelector("div.shell.connections-shell > aside.app-menu + main > p")?.textContent).toBe("nội dung");
    expect(container.querySelector("header.app-header")).toBeNull();
    const menu = container.querySelector<HTMLElement>("aside.app-menu")!;
    expect(menu.hasAttribute("inert")).toBe(false);
    expect(within(menu).getByRole("link", { current: true }).getAttribute("href")).toBe("/settings/personal");
    expect(within(menu).getAllByRole("link").map(link => link.getAttribute("href"))).toEqual(["/", "/", "/projects", "/settings/personal",
      "/settings/personal", "/settings/models", "/skills", "/mcp", "/settings/school", "/settings/files", "/connections", "/settings/app", "/settings/personal"]);
    expect(within(menu).getByRole("link", { current: "page" }).getAttribute("href")).toBe("/skills");
    // the settings pages unfold under «Cài đặt» (settings.tsx), not in a second column
    expect(container.querySelector(".settings-nav")).toBeNull();
  });

  it("starts with a way past the sidebar", () => {
    const { rerender } = render(<Shell active="/projects"><p>nội dung</p></Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Bỏ qua menu" }));
    expect(document.activeElement?.textContent).toBe("nội dung");
    const run = vi.fn();
    rerender(<Shell active="/" skip={{ label: "Tới tin nhắn mới nhất", run }}><p>nội dung</p></Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Tới tin nhắn mới nhất" }));
    expect(run).toHaveBeenCalled();
  });

  it("opens the page's list as a drawer beside the icon rail; Esc or a choice closes it", () => {
    render(<Shell active="/" sidebarExtra={<button className="conversation-item">Học phí</button>}><p /></Shell>);
    const button = screen.getByRole("button", { name: "Các cuộc trò chuyện" });
    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement?.textContent).toBe("Học phí");
    const stop = vi.fn();
    const onKey = (event: KeyboardEvent) => { if (!event.defaultPrevented) stop(); };  // as the chat page's Esc = Dừng
    window.addEventListener("keydown", onKey);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    window.removeEventListener("keydown", onKey);
    expect(stop).not.toHaveBeenCalled();
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(button);
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("button", { name: "Học phí" }));
    expect(button.getAttribute("aria-expanded")).toBe("false");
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
