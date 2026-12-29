import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CheckupCard } from "./CheckupCard";

const PARTS = [
  { id: "model", name: "Model AI", state: "bad", text: "Chưa có model nào dùng được.", fix: { label: "Mở trang Model", href: "/settings/models" } },
  { id: "tools", name: "Công cụ của agent", state: "bad", text: "Không chạy.", fix: { label: "Mở lại", href: null } },
  { id: "google", name: "Google Calendar", state: "off", text: "Chưa nối.", fix: null },
  { id: "disk", name: "Ổ đĩa", state: "ok", text: "Còn 90,0 GB trống.", fix: null },
];

function server(fixed: object | null) {
  const calls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    calls.push(`${init?.method ?? "GET"} ${input}`);
    if (String(input).endsWith("/report")) return new Response("BK-Agent, gói chẩn đoán");
    if (init?.method === "POST") return fixed ? new Response(JSON.stringify(fixed)) : new Response("{}", { status: 500 });
    return new Response(JSON.stringify(PARTS));
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("CheckupCard", () => {
  it("counts what needs a look, not what is only switched off", async () => {
    server(null);
    render(<CheckupCard />);
    expect(await screen.findByText("2 mục cần xem")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Mở trang Model" }).getAttribute("href")).toBe("/settings/models");
    expect(screen.getByText("Chưa bật")).toBeTruthy();
  });

  it("mends one part and shows it as it is now", async () => {
    const calls = server({ ...PARTS[1], state: "ok", text: "37 công cụ đang chạy.", fix: null });
    render(<CheckupCard />);
    fireEvent.click(await screen.findByRole("button", { name: "Mở lại: Công cụ của agent" }));
    expect(await screen.findByText("37 công cụ đang chạy.")).toBeTruthy();
    expect(screen.getByText("1 mục cần xem")).toBeTruthy();
    expect(calls).toContain("POST /v1/checkup/tools");
  });

  it("says so when a button did not work, and the button stays", async () => {
    server(null);
    render(<CheckupCard />);
    fireEvent.click(await screen.findByRole("button", { name: "Mở lại: Công cụ của agent" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mở lại: Công cụ của agent" })).toHaveProperty("disabled", false);
  });

  it("shows the whole diagnostic file before it is saved, and reads it only when opened", async () => {
    const calls = server(null);
    const { container } = render(<CheckupCard />);
    await screen.findByText("2 mục cần xem");
    expect(calls).not.toContain("GET /v1/checkup/report");
    const details = container.querySelector("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    await waitFor(() => expect(screen.getByLabelText("Nội dung gói chẩn đoán").textContent).toBe("BK-Agent, gói chẩn đoán"));
    expect(screen.getByRole("link", { name: "Lưu về máy" }).getAttribute("download")).toMatch(/\.txt$/);
  });
});
