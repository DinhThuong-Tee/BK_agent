import { describe, expect, it } from "vitest";
import { ApiError, apiError } from "../api/client";
import { failureOf } from "./failure";

const at = new Date("2026-12-28T03:00:00Z");

describe("failureOf", () => {
  it("offers to try again, and the details to copy, when the app itself failed", () => {
    const failure = failureOf(apiError(500, "Internal Server Error"), "r1", at);
    expect(failure.text).toBe("Ứng dụng gặp lỗi khi xử lý. Hãy thử lại; nếu vẫn lỗi, đóng rồi mở lại BK-Agent. Thử lại không làm việc nào hai lần.");
    expect(failure.retry).toBe(true);
    expect(failure.report).toContain("Mã HTTP: 500");
    expect(failure.report).toContain("request_id: r1");
    expect(failure.report).toContain("Chi tiết: Internal Server Error");  // hidden from the sentence, kept for the report
    expect(failureOf(new ApiError("Kết nối bị ngắt.", 0), "r1", at).report).toContain("Mất kết nối");
  });

  it("asks to change the question when the same request would be refused again", () => {
    expect(failureOf(apiError(422, null), "r1")).toEqual({
      text: "Thông tin gửi đi chưa hợp lệ. Hãy kiểm tra lại các trường. Hãy sửa câu hỏi rồi gửi lại.", retry: false });
  });

  it("does not repeat the advice a message already gives", () => {
    expect(failureOf(apiError(429, null), "r1")).toEqual({ text: "Bạn thao tác quá nhanh. Hãy chờ một lát rồi thử lại.", retry: true });
    expect(failureOf(apiError(409, null), "r1").text).toContain("tiếp tục");
  });
});
