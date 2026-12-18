import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ActionCard } from "./registry";
import { command, pointAt } from "./RouteOriginPicker";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), openTelegram: vi.fn(), ...extra });

const action = {
  type: "route_origin_picker" as const,
  image_url: "/v1/wayfinding/image/8a83e8c0a936a017f2ff",
  south: 21.0, west: 105.84, north: 21.01, east: 105.85,
  destination: "D9",
  target_label: "tòa D9",
  target_lat: 21.0038, target_lon: 105.8442,
};

const map = () => screen.getByRole("group", { name: /Bản đồ phường Bách Khoa/ });

function pressAt(x: number, y: number) {
  const element = map();
  element.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 750, right: 1000, bottom: 750, x: 0, y: 0, toJSON: () => ({}) });
  fireEvent.click(element, { clientX: x, clientY: y });
}

afterEach(() => { vi.unstubAllGlobals(); });

describe("RouteOriginPicker", () => {
  it("turns a press on the map into «Chỉ đường đến … từ lat,lon»", () => {
    const ask = vi.fn();
    render(<ActionCard action={action} ctx={ctx({ ask })} />);
    const send = screen.getByRole("button", { name: "Chỉ đường từ điểm đã chọn" });
    expect((send as HTMLButtonElement).disabled).toBe(true);
    pressAt(500, 375);  // the middle of the image
    expect(screen.getByTestId("picked-point")).toBeTruthy();
    fireEvent.click(send);
    expect(ask).toHaveBeenCalledWith("Chỉ đường đến D9 từ 21.005000,105.845000");
  });

  it("moves the point with the arrow keys and sends it with Enter", () => {
    const ask = vi.fn();
    render(<ActionCard action={action} ctx={ctx({ ask })} />);
    fireEvent.keyDown(map(), { key: "ArrowUp" });
    fireEvent.keyDown(map(), { key: "Enter" });
    expect(ask).toHaveBeenCalledTimes(1);
    const sent = ask.mock.calls[0][0] as string;
    expect(sent.startsWith("Chỉ đường đến D9 từ 21.00")).toBe(true);
  });

  it("sends the device position from «Vị trí của tôi»", () => {
    const ask = vi.fn();
    vi.stubGlobal("navigator", { ...navigator, geolocation: {
      getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: 21.0051, longitude: 105.8417 } } as GeolocationPosition) } });
    render(<ActionCard action={action} ctx={ctx({ ask })} />);
    fireEvent.click(screen.getByRole("button", { name: "Vị trí của tôi" }));
    expect(ask).toHaveBeenCalledWith("Chỉ đường đến D9 từ 21.005100,105.841700");
  });

  it("says so when the position is refused", () => {
    vi.stubGlobal("navigator", { ...navigator, geolocation: {
      getCurrentPosition: (_ok: PositionCallback, fail: PositionErrorCallback) => fail({ code: 1 } as GeolocationPositionError) } });
    render(<ActionCard action={action} ctx={ctx()} />);
    fireEvent.click(screen.getByRole("button", { name: "Vị trí của tôi" }));
    expect(screen.getByRole("status").textContent).toContain("Không lấy được vị trí");
  });

  it("waits for Mở lại when replayed from history", () => {
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("Bản đồ chọn nơi đang đứng (đã đóng)")).toBeTruthy();
  });

  it("maps image fractions to coordinates linearly", () => {
    expect(pointAt(action, 0, 0)).toEqual({ lat: 21.01, lon: 105.84 });
    expect(command("TC-208", { lat: 21.0, lon: 105.85 })).toBe("Chỉ đường đến TC-208 từ 21.000000,105.850000");
  });
});
