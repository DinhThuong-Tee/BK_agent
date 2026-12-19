import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { surfacePath } from "../desktop";
import { resetPopups } from "./popup";
import { BRIDGE_WAIT_MS, SurfaceSwitch } from "./SurfaceSwitch";

const DISPLAY = { theme: "dark", text: "large", density: "compact", motion: "off" };

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  delete window.pywebview;
  localStorage.clear();
  resetPopups();
  window.history.replaceState(null, "", "/");
});

describe("surfacePath", () => {
  it("keeps the page and its project, drops one-time results, adds the conversation and the display", () => {
    const path = surfacePath({ pathname: "/", search: "?project_id=p1&google=connected&new=1" }, "s1", DISPLAY);
    expect(path).toBe("/?project_id=p1&session_id=s1&theme=dark&text=large&density=compact&motion=off");
    expect(surfacePath({ pathname: "/skills", search: "" }, null, {})).toBe("/skills");
  });
});

describe("SurfaceSwitch", () => {
  it("in the desktop window opens this page in the browser, the window staying", async () => {
    const open = vi.fn().mockResolvedValue(true);
    window.pywebview = { api: { open_external: open, save_text: vi.fn() } };
    localStorage.setItem("bk-theme", "dark");
    window.history.replaceState(null, "", "/settings/personal");
    render(<SurfaceSwitch />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Mở trên web/ })); });
    expect(open).toHaveBeenCalledWith(
      `${window.location.origin}/settings/personal?theme=dark&text=normal&density=comfortable&motion=on`);
    expect(document.querySelector(".bk-toast")?.textContent).toContain("trong trình duyệt");
  });

  it("lets the shell pick the browser address when it can (bk-agent.localhost)", async () => {
    const api = { open_external: vi.fn(), save_text: vi.fn(), open_web: vi.fn().mockResolvedValue(true) };
    window.pywebview = { api };
    window.history.replaceState(null, "", "/skills");
    render(<SurfaceSwitch />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Mở trên web/ })); });
    expect(api.open_web).toHaveBeenCalledWith("/skills?theme=auto&text=normal&density=comfortable&motion=on");
    expect(api.open_external).not.toHaveBeenCalled();
  });

  it("in a browser offers the app only when it runs, and asks the server to show the page", async () => {
    vi.useFakeTimers();
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async input => String(input).endsWith("/status")
      ? new Response('{"in_app": true}') : new Response('{"shown": true}'));
    render(<SurfaceSwitch sessionId="s1" />);
    await act(async () => { await vi.advanceTimersByTimeAsync(BRIDGE_WAIT_MS - 100); });
    expect(screen.queryByRole("button")).toBeNull();  // could still be the window, its bridge not there yet
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Mở trong app/ })); });
    const [url, init] = fetch.mock.calls[1];
    expect(url).toBe("/v1/desktop/show");
    expect(JSON.parse(String(init?.body))).toEqual({
      path: "/?session_id=s1&theme=auto&text=normal&density=comfortable&motion=on" });
  });

  it("shows nothing in a browser when the server runs alone, and waits while a turn runs", async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"in_app": false}'));
    const { unmount } = render(<SurfaceSwitch />);
    await act(async () => { await vi.advanceTimersByTimeAsync(BRIDGE_WAIT_MS * 2); });
    expect(screen.queryByRole("button")).toBeNull();
    unmount();
    window.pywebview = { api: { open_external: vi.fn(), save_text: vi.fn() } };
    render(<SurfaceSwitch busy />);
    expect((screen.getByRole("button", { name: /Mở trên web/ }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("index.html carries the display settings", () => {
  const html = readFileSync(resolve(__dirname, "../../index.html"), "utf-8");
  const carry = [...html.matchAll(/<script>(.*?)<\/script>/gs)].map(match => match[1]).find(code => code.includes("URLSearchParams"))!;

  it("saves the valid ones, ignores the rest and takes them out of the address", () => {
    window.history.replaceState(null, "", "/?session_id=s1&theme=dark&text=huge&density=compact&motion=off");
    new Function(carry)();
    expect(localStorage.getItem("bk-theme")).toBe("dark");
    expect(localStorage.getItem("bk-text-size")).toBeNull();  // "huge" is not a size
    expect(localStorage.getItem("bk-density")).toBe("compact");
    expect(localStorage.getItem("bk-motion")).toBe("off");
    expect(window.location.search).toBe("?session_id=s1");  // the chat page still reads the conversation
  });
});
