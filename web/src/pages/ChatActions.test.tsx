// Sửa câu hỏi, Trả lời lại, đổi tên và ghim cuộc trò chuyện ở trang chat.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { resetPopups } from "../layout/popup";
import { ChatPage } from "./ChatPage";

const SESSION = "11111111-1111-4111-8111-111111111111";
const reply = (answer: string) => ({ answer, citations: [], generated_by: "test", actions: [], task_status: null });
let posts: Record<string, unknown>[], patches: Record<string, unknown>[];

beforeEach(() => {
  localStorage.setItem("chat-session-id", SESSION);
  posts = []; patches = [];
  let session: Record<string, unknown> = { id: SESSION, title: "Học phí kỳ này?" };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url === "/v1/chat/stream") {
      posts.push(JSON.parse(String(init!.body)));
      return new Response(`event: final\ndata: ${JSON.stringify(reply("Câu trả lời mới"))}\n\n`);
    }
    if (init?.method === "PATCH") {
      const change = JSON.parse(String(init.body));
      patches.push(change);
      session = { ...session, ...change };
      return new Response('{"saved": true}');
    }
    if (url.endsWith("/messages")) {
      return new Response(JSON.stringify({ pending: null, messages: [
        { role: "user", text: "Học phí kỳ này?" }, { role: "assistant", text: "Câu trả lời cũ", payload: reply("Câu trả lời cũ") }] }));
    }
    if (url === "/v1/chat/sessions") return new Response(JSON.stringify({ sessions: [session] }));
    return new Response('{"detail": "Không có"}', { status: 404 });
  });
});
afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); sessionStorage.clear(); resetPopups(); });

it("puts a question back in the box, and asks it again as a new turn that keeps the old answer", async () => {
  render(<ChatPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Sửa câu hỏi" }));
  expect((screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement).value).toBe("Học phí kỳ này?");
  expect(posts).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "Trả lời lại" }));
  await waitFor(() => expect(screen.getAllByText("Câu trả lời mới").length).toBeGreaterThan(0));
  expect(posts[0]).toMatchObject({ question: "Học phí kỳ này?", session_id: SESSION });
  expect(screen.getByText("Câu trả lời cũ")).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "Trả lời lại" })).toHaveLength(1);  // the newest answer only
});

it("pins and renames a conversation from the list", async () => {
  render(<ChatPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Ghim cuộc trò chuyện Học phí kỳ này?" }));
  await screen.findByRole("button", { name: "Bỏ ghim cuộc trò chuyện Học phí kỳ này?" });
  fireEvent.click(screen.getByRole("button", { name: "Đổi tên cuộc trò chuyện Học phí kỳ này?" }));
  const field = document.querySelector<HTMLInputElement>(".bk-confirm-input")!;
  expect(field.value).toBe("Học phí kỳ này?");
  fireEvent.change(field, { target: { value: "Học phí 2026" } });
  fireEvent.keyDown(field, { key: "Enter" });
  await screen.findByRole("button", { name: "Đổi tên cuộc trò chuyện Học phí 2026" });
  expect(patches).toEqual([{ pinned: true }, { title: "Học phí 2026" }]);
});
