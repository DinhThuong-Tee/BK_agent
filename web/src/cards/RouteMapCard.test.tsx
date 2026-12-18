import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ActionCard } from "./registry";
import { metres } from "./RouteMapCard";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), openTelegram: vi.fn(), ...extra });

const action = {
  type: "route_map" as const,
  image_url: "/v1/wayfinding/image/0123456789abcdef0123",
  alt: "Bản đồ đường đi bộ từ Cổng Parabol đến tòa D3-5, phòng 301 (tầng 3)",
  distance_m: 463,
  minutes: 7,
  maps_url: "https://www.google.com/maps/dir/?api=1&origin=21.005060%2C105.841615&destination=21.004627%2C105.845357&travelmode=walking",
};

describe("RouteMapCard", () => {
  it("shows the image, the distance and the Google Maps link", () => {
    render(<ActionCard action={action} ctx={ctx()} />);
    const image = screen.getByRole("img", { name: action.alt }) as HTMLImageElement;
    expect(image.getAttribute("src")).toBe(action.image_url);
    expect(screen.getByText("460 m · khoảng 7 phút đi bộ")).toBeTruthy();
    const link = screen.getByRole("link", { name: "Mở trong Google Maps" }) as HTMLAnchorElement;
    expect(link.href).toBe(action.maps_url);
    expect(link.rel).toContain("noopener");
  });

  it("opens the image full size and closes it with Escape", () => {
    render(<ActionCard action={action} ctx={ctx()} />);
    fireEvent.click(screen.getByRole("button", { name: "Xem ảnh bản đồ cỡ lớn" }));
    expect(screen.getByRole("dialog", { name: action.alt })).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("puts focus on Đóng while open and gives it back to the image after", () => {
    render(<ActionCard action={action} ctx={ctx()} />);
    const opener = screen.getByRole("button", { name: "Xem ảnh bản đồ cỡ lớn" });
    opener.focus();
    fireEvent.click(opener);
    const close = screen.getByRole("button", { name: "Đóng" });
    expect(document.activeElement).toBe(close);
    expect(close.closest("figure")).toBeNull();  // in <body>, outside the card
    fireEvent.keyDown(window, { key: "Tab" });
    expect(document.activeElement).toBe(close);
    fireEvent.click(close);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(opener);
  });

  it("says so when the image cannot load, keeping the link", () => {
    render(<ActionCard action={action} ctx={ctx()} />);
    fireEvent.error(screen.getByRole("img", { name: action.alt }));
    expect(screen.getByRole("status").textContent).toContain("Không tải được ảnh bản đồ");
    expect(screen.getByRole("link", { name: "Mở trong Google Maps" })).toBeTruthy();
  });

  it("is replayed from history without loading the image until Mở lại", () => {
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("Bản đồ dẫn đường (đã đóng)")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Mở lại" }));
    expect(screen.getByRole("img", { name: action.alt })).toBeTruthy();
  });

  it("rounds distances like the text answer", () => {
    expect(metres(42)).toBe("40 m");
    expect(metres(463)).toBe("460 m");
    expect(metres(1260)).toBe("1,3 km");
  });
});
