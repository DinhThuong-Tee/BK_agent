import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SavedSteps, stepLabel } from "./Steps";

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
