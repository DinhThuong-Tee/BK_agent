import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { initials } from "../layout/Shell";
import { NAME_KEY } from "../layout/storage";
import { PersonalizationPage } from "./PersonalizationPage";

const STATE = {
  name: "", cohort: "", level: "", about: "", style: "default", instructions: "",
  styles: { default: "Mặc định", concise: "Ngắn gọn", detailed: "Chi tiết" },
  levels: { "": "Chưa chọn", dai_hoc: "Đại học (cử nhân, kỹ sư)", ky_su_chuyen_sau: "Kỹ sư chuyên sâu", thac_si: "Thạc sĩ", tien_si: "Tiến sĩ" },
  limits: { name: 40, about: 800, instructions: 1200 },
};

function server() {
  const calls: { method: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method: init?.method ?? "GET", body });
    return new Response(JSON.stringify(body ? { ...STATE, ...body } : STATE));
  });
  return calls;
}

afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); });

describe("PersonalizationPage", () => {
  it("saves the name, style and wishes, and shows the name on the avatar and in its menu", async () => {
    const calls = server();
    render(<PersonalizationPage />);
    const name = await screen.findByLabelText("BK-Agent nên gọi bạn là gì?");
    expect(screen.queryByRole("button", { name: "Lưu" })).toBeNull();  // nothing to save yet
    fireEvent.change(name, { target: { value: "Hoàng" } });
    fireEvent.change(screen.getByLabelText("Khóa"), { target: { value: "K68" } });
    fireEvent.click(within(document.body).getByRole("combobox", { name: "Bậc học", hidden: true }));
    fireEvent.click(screen.getByRole("option", { name: "Đại học (cử nhân, kỹ sư)", hidden: true }));
    fireEvent.click(screen.getByRole("radio", { name: /Ngắn gọn/ }));
    fireEvent.change(screen.getByLabelText(/Chỉ dẫn thêm/), { target: { value: "Tóm tắt ở cuối" } });
    fireEvent.click(screen.getByRole("button", { name: "Lưu" }));
    await screen.findByText(/Đã lưu/);
    expect(calls.at(-1)).toEqual({ method: "PUT", body: { name: "Hoàng", cohort: "K68", level: "dai_hoc", about: "", style: "concise", instructions: "Tóm tắt ở cuối" } });
    expect(localStorage.getItem(NAME_KEY)).toBe("Hoàng");
    expect(document.querySelector(".app-menu-account strong")?.textContent).toBe("Hoàng");
    expect(document.querySelector(".app-avatar")?.textContent).toBe("H");
    await waitFor(() => expect(screen.getByRole("button", { name: "Lưu" })).toHaveProperty("disabled", true));
  });

  it("starts with «Hiển thị» open on top and the other parts closed, each saying what is set", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify(
      { ...STATE, name: "Hoàng", cohort: "K68", level: "dai_hoc", style: "concise", instructions: "Tóm tắt ở cuối" })));
    const { container } = render(<PersonalizationPage />);
    expect(await screen.findByText("Hoàng · K68 · Đại học (cử nhân, kỹ sư)")).toBeTruthy();
    expect(screen.getByText("Ngắn gọn · có chỉ dẫn thêm")).toBeTruthy();
    const parts = [...container.querySelectorAll<HTMLDetailsElement>("details.fold")];
    expect(parts.map(part => part.querySelector("h2")?.textContent)).toEqual(["Về bạn", "Phong cách trả lời"]);
    expect(container.querySelector(".model-card h2")?.textContent).toBe("Hiển thị");
    expect(screen.getByRole("radiogroup", { name: "Cỡ chữ" }).closest("details")).toBeNull();
    expect(parts.some(part => part.open)).toBe(false);
  });

  it("is the first settings tab, opened by «Cài đặt» in the sidebar", async () => {
    server();
    const { container } = render(<PersonalizationPage />);
    expect(within(container.querySelector<HTMLElement>("aside.app-menu nav")!).getByRole("link", { name: "Cài đặt" })
      .getAttribute("href")).toBe("/settings/personal");
    const tabs = within(screen.getByRole("navigation", { name: "Các trang cài đặt" }));
    expect(tabs.getByRole("link", { current: "page" }).textContent).toBe("Cá nhân hóa");
    expect(tabs.getAllByRole("link").map(link => link.getAttribute("href"))).toEqual(["/settings/personal", "/settings/models", "/settings/files", "/settings/school", "/connections", "/skills", "/mcp", "/settings/app"]);
  });
});

describe("initials", () => {
  it("falls back to SV and takes the last two words", () => {
    expect(initials("")).toBe("SV");
    expect(initials("hoàng")).toBe("H");
    expect(initials("Nguyễn Đỗ Hoàng")).toBe("ĐH");
  });
});
