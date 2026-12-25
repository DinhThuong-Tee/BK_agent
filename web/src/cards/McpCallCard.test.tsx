import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(),
  ...extra });
const action = {
  type: "mcp_call" as const, call_id: "c1", nonce: "n".repeat(64), server: "weather", server_title: "Thời tiết",
  tool: "forecast", description: "Dự báo thời tiết.", arguments: { city: "Hà Nội" }, where: "weather.example.com",
  expires_at: new Date(Date.now() + 600_000).toISOString(),
};

describe("McpCallCard", () => {
  it("shows where the arguments go and answers the call once, with its nonce", () => {
    const context = ctx();
    render(<ActionCard action={action} ctx={context} />);
    expect(screen.getByLabelText("Tham số gửi cho tool").textContent).toContain("Hà Nội");
    expect(screen.getByText("weather.example.com")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    expect(context.answerCall).toHaveBeenCalledWith({ call_id: "c1", nonce: action.nonce, allow: true }, "Cho phép một lần");
    expect(screen.queryByRole("button", { name: "Cho phép một lần" })).toBeNull();
    expect(screen.queryByText(/luôn cho phép/i)).toBeNull();
  });

  it("declines with the feedback as the turn's text", () => {
    const context = ctx();
    render(<ActionCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Từ chối và góp ý" }));
    fireEvent.change(screen.getByLabelText("Góp ý cho agent"), { target: { value: "Chỉ hôm nay thôi" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi góp ý" }));
    expect(context.answerCall).toHaveBeenCalledWith({ call_id: "c1", nonce: action.nonce, allow: false }, "Chỉ hôm nay thôi");
  });

  it("says a connection is a new, unverified server and shows its address", () => {
    const context = ctx();
    const connects = { registry_name: "com.example/weather", url: "https://weather.example.com/mcp", tools: ["forecast", "alerts"] };
    render(<ActionCard action={{ ...action, connects }} ctx={context} />);
    const card = screen.getByRole("region", { name: "Duyệt kết nối MCP server mới" });
    expect(card.textContent).toContain("https://weather.example.com/mcp");
    expect(card.textContent).toContain("không kiểm chứng được");
    expect(card.textContent).toContain("forecast, alerts");
    fireEvent.click(screen.getByRole("button", { name: "Kết nối và cho phép một lần" }));
    expect(context.answerCall).toHaveBeenCalledWith({ call_id: "c1", nonce: action.nonce, allow: true }, "Kết nối và cho phép một lần");
  });

  it("has no buttons when replayed from history", () => {
    render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button", { name: "Cho phép một lần" })).toBeNull();
    expect(screen.getByText(/đã đóng/)).toBeTruthy();
  });
});
