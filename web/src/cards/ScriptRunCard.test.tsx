import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), openTelegram: vi.fn(), ...extra });
const action = {
  type: "script_run" as const, plan_id: "p1", nonce: "n1", skill_id: "cpa-calc", skill_name: "Tính CPA",
  script: "tinh-cpa", description: "Tính CPA từ điểm chữ.", input: { mon: [{ ma: "IT1110", diem: "A" }] },
  scripts_hash: "a".repeat(64), timeout_seconds: 10, expires_at: new Date(Date.now() + 600_000).toISOString(),
};
afterEach(() => { vi.restoreAllMocks(); });

describe("ScriptRunCard", () => {
  it("shows the exact input and runs only when allowed, once, with the plan's nonce", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(
      { status: "ok", status_text: "chạy xong", exit_code: 0, seconds: 0.4, answer: "CPA của bạn là **4.0**." })));
    render(<ActionCard action={action} ctx={ctx()} />);
    expect(screen.getByLabelText("Dữ liệu đưa vào script").textContent).toContain("IT1110");
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    await waitFor(() => expect(screen.getByText(/Script chạy xong/)).toBeTruthy());
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/v1/skills/script-runs/p1/run");
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({ nonce: "n1", session_id: "s1" });
    expect(screen.queryByRole("button", { name: "Cho phép một lần" })).toBeNull();
    expect(screen.queryByText(/luôn cho phép/i)).toBeNull();
  });

  it("declines and sends the feedback as the next message", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"declined": true}'));
    const context = ctx();
    render(<ActionCard action={action} ctx={context} />);
    fireEvent.click(screen.getByRole("button", { name: "Từ chối và góp ý" }));
    fireEvent.change(screen.getByLabelText("Góp ý cho skill"), { target: { value: "Chỉ tính kỳ 20261" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi góp ý" }));
    await waitFor(() => expect(screen.getByText(/script không chạy/)).toBeTruthy());
    expect(fetch.mock.calls[0][0]).toBe("/v1/skills/script-runs/p1/decline");
    expect(context.ask).toHaveBeenCalledWith("Chỉ tính kỳ 20261");
  });

  it("has no buttons when replayed from history or expired", () => {
    const { unmount } = render(<ActionCard action={action} ctx={ctx({ live: false })} />);
    expect(screen.queryByRole("button", { name: "Cho phép một lần" })).toBeNull();
    unmount();
    render(<ActionCard action={{ ...action, expires_at: new Date(Date.now() - 1000).toISOString() }} ctx={ctx()} />);
    expect(screen.queryByRole("button", { name: "Cho phép một lần" })).toBeNull();
  });
});
