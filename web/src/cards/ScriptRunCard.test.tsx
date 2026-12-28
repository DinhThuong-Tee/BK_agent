import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ActionCard } from "./registry";
import type { CardContext } from "./types";

const ctx = (extra: Partial<CardContext> = {}): CardContext => ({
  live: true, liveDraftId: null, sessionId: "s1", busy: false, control: vi.fn(), answerCall: vi.fn(), liveQuestion: null, answeredQuestions: {}, answerQuestion: vi.fn(), ask: vi.fn(), ...extra });
const action = {
  type: "script_run" as const, plan_id: "p1", nonce: "n1", skill_id: "cpa-calc", skill_name: "Tính CPA",
  script: "tinh-cpa", description: "Tính CPA từ điểm chữ.", input: { mon: [{ ma: "IT1110", diem: "A" }] },
  step: 1, max_steps: 5, carried: [] as string[], outside: [{ tool: "exchange_rate", where: "faceabot.com", text: "1 USD = 25.417 VND" }], scripts_hash: "a".repeat(64), timeout_seconds: 10, expires_at: new Date(Date.now() + 600_000).toISOString(),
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

  it("shows the command and the files of a command-line script", () => {
    const input = { args: ["a.csv"], stdin: "", files: [
      { name: "a.csv", characters: 31000, origin: "tệp bạn đính kèm", cut: true, content: "ten,diem" },
      { name: "b.json", characters: 2, origin: null, cut: false, content: "{}" }] };
    render(<ActionCard action={{ ...action, input, command: "python scripts/total.py a.csv" }} ctx={ctx()} />);
    expect(screen.getByLabelText("Lệnh sẽ chạy").textContent).toBe("python scripts/total.py a.csv");
    expect(screen.getByText(/tệp bạn đính kèm/).textContent).toContain("a.csv");
    expect(screen.getByText(/do model viết ra/).textContent).toContain("b.json");
    expect(screen.getByText(/ten,diem/).textContent).toContain("…");
    expect(screen.getByText(/script chỉ nhận phần đầu/)).toBeTruthy();
    expect(screen.queryByLabelText("Dữ liệu đưa vào script")).toBeNull();
    expect(screen.getByText(/Skill đã nhận kết quả tool/).textContent).toContain("exchange_rate của faceabot.com");
    expect(screen.getByText("1 USD = 25.417 VND")).toBeTruthy();
  });

  it("asks again for the next run, with its own nonce, and shows the files the script wrote", async () => {
    const next = { ...action, plan_id: "p2", nonce: "n2", script: "kiem-tra", step: 2, carried: ["sach.csv"] };
    const replies = [
      { status: "ok", status_text: "chạy xong", exit_code: 0, seconds: 0.1, answer: "Thẻ tiếp", next,
        files: [{ name: "sach.csv", size: 3, content: "a,b", cut: false }, { name: "x.bin", size: 9, content: null, cut: false }] },
      { status: "ok", status_text: "chạy xong", exit_code: 0, seconds: 0.1, answer: "Đủ cả.", next: null, files: [] }];
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify(replies.shift())));
    render(<ActionCard action={action} ctx={ctx()} />);
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    expect(await screen.findByText(/lần 2\/5/)).toBeTruthy();
    expect(screen.getByText("a,b")).toBeTruthy();
    expect(screen.getByText(/Không phải tệp chữ/)).toBeTruthy();
    expect(screen.getByText(/Dùng tiếp tệp của lần chạy trước: sach\.csv/)).toBeTruthy();
    expect(fetch).toHaveBeenCalledTimes(1);  // the second waits for its own click
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    expect(await screen.findByText("Đủ cả.")).toBeTruthy();
    expect(fetch.mock.calls[1][0]).toBe("/v1/skills/script-runs/p2/run");
    expect(JSON.parse(String((fetch.mock.calls[1][1] as RequestInit).body)).nonce).toBe("n2");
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
