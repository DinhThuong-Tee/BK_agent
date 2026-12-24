import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, messageFor } from "./client";

const respond = (status: number, body: string) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(body, { status }));

afterEach(() => vi.restoreAllMocks());

describe("api", () => {
  it("returns parsed JSON on success and sends JSON bodies", async () => {
    const fetch = respond(200, '{"ok": true}');
    expect(await api("/v1/x", { method: "POST", body: "{}" })).toEqual({ ok: true });
    expect(new Headers(fetch.mock.calls[0][1]?.headers).get("Content-Type")).toBe("application/json");
  });

  it("never shows the old English failures", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api("/v1/x")).rejects.toThrow(/Không kết nối được/);

    respond(500, "Internal Server Error");  // not JSON: the old page showed a SyntaxError
    await expect(api("/v1/x")).rejects.toMatchObject({ status: 500, message: expect.stringMatching(/Ứng dụng gặp lỗi/) });

    respond(404, '{"detail": "No matching knowledge found."}');
    await expect(api("/v1/x")).rejects.toThrow("Không tìm thấy dữ liệu phù hợp.");

    respond(422, '{"detail": [{"loc": ["body"], "msg": "field required"}]}');
    await expect(api("/v1/x")).rejects.toThrow(/chưa hợp lệ/);
  });

  it("keeps Vietnamese details from the backend", async () => {
    respond(409, '{"detail": "Phiên này đang xử lý một yêu cầu khác."}');
    const error = (await api("/v1/x").catch((value: unknown) => value)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Phiên này đang xử lý một yêu cầu khác.");
  });

  it("maps statuses without detail", () => {
    expect(messageFor(429, undefined)).toMatch(/quá nhanh/);
    expect(messageFor(418, undefined)).toMatch(/chưa thực hiện được/);
  });
});

describe("parseEvents", () => {
  it("splits complete events, skips keep-alive comments and keeps the unfinished rest", async () => {
    const { parseEvents } = await import("./chat");
    const parsed = parseEvents('event: status\r\ndata: {"text": "a"}\r\n\r\n: keep-alive\n\nevent: final\ndata: {"ans');
    expect(parsed.events).toEqual([{ event: "status", data: '{"text": "a"}' }]);
    expect(parsed.rest).toBe('event: final\ndata: {"ans');
  });
});

describe("uploadAttachment", () => {
  it("sends an image outside only after the student agreed", async () => {
    const { uploadAttachment, REMOTE_OCR_DECLINED } = await import("./chat");
    const question = "Máy chưa có Tesseract nên để đọc ảnh này, BK-Agent phải gửi ảnh tới dịch vụ đọc ảnh bên ngoài (vision.example). Bạn đồng ý gửi ảnh này không?";
    const sent: Headers[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      const headers = new Headers(init?.headers);
      sent.push(headers);
      return headers.get("X-Allow-Remote-OCR") === "1"
        ? new Response('{"attachment_id": "a1"}') : new Response(JSON.stringify({ detail: question }), { status: 428 });
    });
    const image = new File([new Uint8Array([0x89, 0x50])], "tkb.png", { type: "image/png" });
    await expect(uploadAttachment(image, "s1", null, () => false)).rejects.toThrow(REMOTE_OCR_DECLINED);
    expect(sent).toHaveLength(1);  // a no sends nothing more
    const asked: string[] = [];
    await expect(uploadAttachment(image, "s1", null, text => { asked.push(text); return true; })).resolves.toEqual({ attachment_id: "a1" });
    expect(asked).toEqual([question]);
    expect(sent.at(-1)?.get("X-Allow-Remote-OCR")).toBe("1");
  });

  it("sends an Excel timetable as a file, not as plain text", async () => {
    const { uploadAttachment } = await import("./chat");
    const type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    const fetched = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"attachment_id": "a1"}'));
    await uploadAttachment(new File(["PK"], "TKB 20261.xlsx", { type }), "s1", null);
    const headers = new Headers(fetched.mock.calls.at(-1)?.[1]?.headers);
    expect(headers.get("Content-Type")).toBe(type);
    expect(headers.get("X-Filename")).toBe("TKB%2020261.xlsx");
  });
});
