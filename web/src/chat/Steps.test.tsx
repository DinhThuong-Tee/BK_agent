import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SavedSteps, stepLabel, stepTime } from "./Steps";

describe("stepLabel", () => {
  it("names a running tool step with Đang and a done one plainly", () => {
    const step = { id: 1, kind: "tool_call" as const, title: "Đọc lịch 01/12–07/12", state: "running" as const };
    expect(stepLabel(step)).toBe("Đang đọc lịch 01/12–07/12…");
    expect(stepLabel({ ...step, state: "done" })).toBe("Đọc lịch 01/12–07/12");
  });

  it("shows the agent's plan as it is", () => {
    const plan = { id: 1, kind: "plan" as const, title: "Kế hoạch: Đọc lịch → Tìm giờ trống", state: "running" as const };
    expect(stepLabel(plan)).toBe("Kế hoạch: Đọc lịch → Tìm giờ trống");
  });
});

describe("SavedSteps", () => {
  it("counts the tool steps only, and lists the plan with them", () => {
    render(<SavedSteps steps={[
      { id: 1, kind: "plan", title: "Kế hoạch: Đọc lịch → Lập bản nháp", state: "done" },
      { id: 2, kind: "tool_call", title: "Đọc lịch 01/12–07/12", state: "done" },
    ]} />);
    expect(screen.getByText("Đã làm 1 bước")).toBeTruthy();
    expect(screen.getByText("Kế hoạch: Đọc lịch → Lập bản nháp")).toBeTruthy();
  });
});

describe("failed steps, times and the trace link (2026-12-18)", () => {
  it("shows a failed step with the tool's reason, its time, and counts it in the summary", () => {
    render(<SavedSteps traceUrl="http://localhost:3000/project/p1/traces/t1" steps={[
      { id: 1, kind: "tool_call", title: "Đọc lịch Google", state: "failed", detail: "Google chưa kết nối", ms: 2300 },
      { id: 2, kind: "tool_call", title: "Đọc lịch 01/12–07/12", state: "done" },
    ]} />);
    expect(screen.getByText(/Đã làm 2 bước/).textContent).toContain("1 bước không thành công");
    expect(screen.getByText("Google chưa kết nối")).toBeTruthy();
    expect(screen.getAllByText(/2,3 giây/).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Mở trace ↗" }).getAttribute("href")).toBe("http://localhost:3000/project/p1/traces/t1");
  });

  it("opens at once in this visit, with the page that puts it right, or asking again when none is known", () => {
    const onAgain = vi.fn();
    const failed = (detail: string) => [{ id: 1, kind: "tool_call" as const, title: "Đọc lịch Google", state: "failed" as const, detail }];
    const { container, rerender } = render(<SavedSteps live onAgain={onAgain} steps={failed("Google Calendar chưa kết nối")} />);
    expect(container.querySelector("details")!.open).toBe(true);
    expect(screen.getByRole("link", { name: "Mở trang Kết nối" }).getAttribute("href")).toBe("/connections");
    fireEvent.click(screen.getByRole("button", { name: "Hỏi lại câu này" }));
    expect(onAgain).toHaveBeenCalled();
    rerender(<SavedSteps steps={failed("Không đọc được dữ liệu này")} />);  // from the history
    expect(container.querySelector("details")!.open).toBe(false);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("hides the detail of a step that did not fail, and gives no trace link without one", () => {
    render(<SavedSteps steps={[{ id: 1, kind: "tool_call", title: "Tìm trong quy chế", state: "done", detail: "5 đoạn" }]} />);
    expect(screen.queryByText("5 đoạn")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("writes times of a second or more only", () => {
    const step = { id: 1, kind: "tool_call" as const, title: "x", state: "done" as const };
    expect(stepTime({ ...step, ms: 400 })).toBe("");
    expect(stepTime({ ...step, ms: 1400 })).toBe("1,4 giây");
    expect(stepTime({ ...step, ms: 125_000 })).toBe("2 phút");
  });
});
