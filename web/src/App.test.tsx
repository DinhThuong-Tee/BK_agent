import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

afterEach(() => { vi.restoreAllMocks(); window.history.pushState(null, "", "/"); });

describe("App routes (web goal 10)", () => {
  it("loads a settings page from its own chunk when it is opened", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response('{"detail": "Không có"}', { status: 404 }));
    window.history.pushState(null, "", "/skills");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Skills", level: 1 })).toBeTruthy();
  });

  it("shows the not-found page for an unknown address", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response('{"detail": "Không có"}', { status: 404 }));
    window.history.pushState(null, "", "/khong-co");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Không tìm thấy trang" })).toBeTruthy();
  });
});

describe("moving between pages without a reload", () => {
  const SESSION = "11111111-1111-4111-8111-111111111111";
  afterEach(() => { localStorage.clear(); sessionStorage.clear(); });

  it("keeps the text typed and joins the answer still being written, asked only once", async () => {
    localStorage.setItem("chat-session-id", SESSION);
    let stream!: ReadableStreamDefaultController<Uint8Array>;
    const send = (event: string, data: unknown) => stream.enqueue(new TextEncoder().encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
    let posts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async input => {
      const url = String(input);
      if (url === "/v1/chat/stream") {
        posts += 1;
        return new Response(new ReadableStream({ start: controller => { stream = controller; } }));
      }
      if (url.endsWith("/messages")) return new Response('{"messages": [], "pending": null}');
      if (url === "/v1/chat/sessions") return new Response('{"sessions": []}');
      return new Response('{"detail": "Không có"}', { status: 404 });
    });
    window.history.pushState(null, "", "/");
    render(<App />);
    const box = () => screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement;
    fireEvent.change(await screen.findByLabelText("Câu hỏi"), { target: { value: "Học phí?" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi tin nhắn" }));
    await waitFor(() => expect(posts).toBe(1));
    send("delta", { text: "Đang viết phần một" });
    await screen.findByText("Đang viết phần một");
    fireEvent.change(box(), { target: { value: "câu sau" } });

    fireEvent.click(screen.getByRole("link", { name: "Cài đặt" }));
    expect(await screen.findByRole("heading", { name: "Cá nhân hóa", level: 1 })).toBeTruthy();
    expect(window.location.pathname).toBe("/settings/personal");
    fireEvent.click(screen.getByRole("link", { name: "Trò chuyện" }));

    expect(await screen.findByText("Đang viết phần một")).toBeTruthy();
    expect(screen.getByText("Học phí?")).toBeTruthy();
    expect(box().value).toBe("câu sau");
    send("final", { answer: "Xong rồi", citations: [], actions: [], generated_by: "test", task_status: null });
    await waitFor(() => expect(screen.getAllByText("Xong rồi").length).toBeGreaterThan(0));
    expect(posts).toBe(1);
    expect(sessionStorage.getItem("chat-pending-request")).toBeNull();
  });
});
