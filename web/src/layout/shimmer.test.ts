import { describe, expect, it } from "vitest";
import { busyClass, isBusyText } from "./shimmer";

describe("shimmer", () => {
  it("moves only lines of work still running", () => {
    expect(isBusyText("Đang tải…")).toBe(true);
    expect(isBusyText("Đang tải ảnh.png lên…")).toBe(true);
    expect(isBusyText("Đang bật")).toBe(false);
    expect(isBusyText("Đang kết nối · 12 đoạn tài liệu")).toBe(false);
    expect(isBusyText("Đã lưu.")).toBe(false);
    expect(isBusyText("")).toBe(false);
    expect(isBusyText(undefined)).toBe(false);
  });

  it("adds the class to the base", () => {
    expect(busyClass("empty-state", "Đang tải…")).toBe("empty-state shimmer");
    expect(busyClass("empty-state", "Lỗi mạng")).toBe("empty-state");
  });
});
