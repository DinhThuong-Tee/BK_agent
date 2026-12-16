import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

afterEach(() => { vi.restoreAllMocks(); window.history.pushState(null, "", "/"); });

describe("App routes (web goal 10)", () => {
  it("loads a settings page from its own chunk when it is opened", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response('{"detail": "Không có"}', { status: 404 }));
    window.history.pushState(null, "", "/skills");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Skills", level: 1 })).toBeTruthy();
  });

  it("shows the not-found page for an unknown address", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response('{"detail": "Không có"}', { status: 404 }));
    window.history.pushState(null, "", "/khong-co");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Không tìm thấy trang" })).toBeTruthy();
  });
});
