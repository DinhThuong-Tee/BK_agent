import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPage, draftOf, MORE, WINDOW } from "./ChatPage";

const SESSION = "11111111-1111-4111-8111-111111111111";
const answer = (text: string, actions: unknown[] = []) => ({
  answer: text, citations: [], generated_by: "test", actions, task_status: null,
  retrieval: { linear: true, graph: false, selected_mode: "auto", selection_reason: "" } });
const confirm = (id: string) => ({ type: "confirm_draft", draft_id: id, draft_hash: id.repeat(64).slice(0, 64), confirm_label: "Xác nhận",
                                   danger: false, expires_at: new Date(Date.now() + 600_000).toISOString() });
const HISTORY = {
  pending: { draft_id: "d1", expires_at: null },
  messages: [
    { role: "user", text: "Thêm lịch họp nhóm" },
    { role: "assistant", text: "Bản nháp cũ", payload: answer("Bản nháp cũ", [confirm("d0")]) },
    { role: "user", text: "Soạn đơn" },
    { role: "assistant", text: "Chọn mẫu đơn", payload: answer("Chọn mẫu đơn", [{ type: "student_request_form", template_id: null }]) },
    { role: "assistant", text: "Bản nháp mới", payload: answer("Bản nháp mới", [confirm("d1")]) },
  ],
};

type Handler = (body: Record<string, unknown>) => Response;

/** The JSON answer (or error) a test gives, sent the way /v1/chat/stream sends it: a status line, then final or error. */
async function streamed(response: Response): Promise<Response> {
  const text = await response.text();
  const final = response.ok ? `event: final\ndata: ${text}\n\n`
    : `event: error\ndata: ${JSON.stringify({ status: response.status, detail: text ? JSON.parse(text).detail : null })}\n\n`;
  return new Response(`event: status\ndata: {"text": "Đang tìm trong quy chế…"}\n\n: keep-alive\n\n${final}`,
                      { headers: { "Content-Type": "text/event-stream" } });
}
function server(chat: Handler, history: unknown = HISTORY, choices?: unknown) {
  const posts: Record<string, unknown>[] = [];
  const gets: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (init?.method === "POST" && url === "/v1/chat/stream") {
      const body = JSON.parse(String(init.body));
      posts.push(body);
      return streamed(chat(body));
    }
    gets.push(url);
    if (url === `/v1/chat/sessions/${SESSION}/messages`) return new Response(JSON.stringify(history));
    if (url === "/v1/chat/sessions") return new Response('{"sessions": []}');
    if (choices && url === `/v1/models/choices?session_id=${SESSION}`) return new Response(JSON.stringify(choices));
    if (url === "/health") return new Response('{"documents": 12}');
    return new Response('{"detail": "Không có"}', { status: 404 });
  });
  return { posts, gets };
}
// An answer shows in its bubble and once more in the screen-reader announcement.
const answered = (text: string) => waitFor(() => expect(screen.getAllByText(text).length).toBeGreaterThan(0));
const typeAndSend = (text: string) => {
  fireEvent.change(screen.getByLabelText("Câu hỏi"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Gửi tin nhắn" }));
};

beforeEach(() => { localStorage.setItem("chat-session-id", SESSION); });
afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); sessionStorage.clear(); });

describe("ChatPage model picker", () => {
  const CHOICES = { active: true, auto: "deepseek-v4.1-flash", chosen: "m-ollama",
                    models: [{ id: "m-xah", label: "deepseek-v4.1-flash", local: false },
                             { id: "m-ollama", label: "Ollama", local: true }] };

  it("lists the models that are on, shows the conversation's choice and sends the new one with the message", async () => {
    const { posts } = server(() => new Response(JSON.stringify(answer("Đã trả lời"))), HISTORY, CHOICES);
    render(<ChatPage />);
    const picker = await screen.findByRole("combobox", { name: "Model cho cuộc trò chuyện này" });
    await waitFor(() => expect(picker.textContent).toBe("Ollama"));
    fireEvent.click(picker);
    expect(screen.getAllByRole("option").map(option => option.textContent)).toEqual([
      "Tự độngTheo Cài đặt model: deepseek-v4.1-flash", "deepseek-v4.1-flash", "Ollama"]);
    fireEvent.click(screen.getByRole("option", { name: "deepseek-v4.1-flash" }));
    typeAndSend("Điều kiện tốt nghiệp?");
    await answered("Đã trả lời");
    expect(posts[0].model).toBe("m-xah");
    expect(screen.queryByText("BK-Agent · Tự động")).toBeNull();
  });

  it("keeps the old line and sends no model when no model is on", async () => {
    const { posts } = server(() => new Response(JSON.stringify(answer("Đã trả lời"))), HISTORY, { ...CHOICES, models: [], chosen: null });
    render(<ChatPage />);
    expect(await screen.findByText("BK-Agent · Tự động")).toBeTruthy();
    typeAndSend("Điều kiện tốt nghiệp?");
    await answered("Đã trả lời");
    expect("model" in posts[0]).toBe(false);
  });
});

describe("ChatPage", () => {
  it("replays history without calls and gives buttons only to the current draft", async () => {
    const { gets } = server(() => new Response(JSON.stringify(answer("Đã lưu"))));
    render(<ChatPage />);
    expect(await screen.findByText("Bản nháp mới")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Cho phép một lần" })).toHaveLength(1);
    expect(screen.getByText(/đã được xử lý, thay thế hoặc hết hạn/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mở lại" })).toBeTruthy();
    expect(gets).not.toContain("/v1/student-requests");
  });

  it("keeps what became of each draft: from the history, and from the answer that closes the open one", async () => {
    const at = "2026-12-01T15:58:00+00:00";
    const history = { ...HISTORY, messages: HISTORY.messages.map((entry, index) => index === 3
      ? { ...entry, payload: { ...entry.payload, closed_draft: { draft_id: "d0", status: "replaced", at } } } : entry) };
    server(() => new Response(JSON.stringify({ ...answer("Đã lưu lịch."), task_status: "done", closed_draft: { draft_id: "d1", status: "done", at } })), history);
    render(<ChatPage />);
    expect(await screen.findByText("Đã thay bằng bản nháp khác, chưa ghi gì")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    expect(await screen.findByText("Đã cho phép lúc 22:58 ngày 01/12")).toBeTruthy();
    expect(screen.queryByText(/đã được xử lý, thay thế hoặc hết hạn/)).toBeNull();
  });

  it("moves in the title menu with the arrow keys, and leaves the focus where the student went while it answered", async () => {
    let done = () => {};
    const gate = new Promise<void>(resolve => { done = resolve; });
    server(() => new Response(JSON.stringify(answer("Đã trả lời"))));
    const send = globalThis.fetch;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "POST" && String(input) === "/v1/chat/stream") await gate;
      return send(input, init);
    });
    render(<ChatPage />);
    await screen.findByText("Bản nháp mới");
    typeAndSend("Điều kiện tốt nghiệp?");
    const title = screen.getByRole("button", { name: "Cuộc trò chuyện mới", expanded: false });
    title.focus();
    fireEvent.keyDown(title, { key: "ArrowDown" });
    const copy = await screen.findByRole("menuitem", { name: "Sao chép cuộc trò chuyện" });
    await waitFor(() => expect(document.activeElement).toBe(copy));
    fireEvent.keyDown(copy, { key: "ArrowDown" });
    expect(document.activeElement?.textContent).toBe("Cuộc trò chuyện mới");
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(document.activeElement).toBe(title);
    expect(screen.getByRole("button", { name: "Dừng (Esc)" })).toBeTruthy();  // that Esc did not stop the turn
    done();
    await answered("Đã trả lời");
    await screen.findByRole("button", { name: "Gửi tin nhắn" });
    expect(document.activeElement).toBe(title);
  });

  it("does not say an answer waits for a decision once its draft is closed", async () => {
    const waiting = { ...answer("Bảng lịch", [confirm("d1")]), task_status: "awaiting_confirmation" };
    const history = { pending: { draft_id: "d1", expires_at: null }, messages: [{ role: "user", text: "Thêm lịch" }, { role: "assistant", text: "Bảng lịch", payload: waiting }] };
    server(() => new Response(JSON.stringify({ ...answer("Đã hủy."), closed_draft: { draft_id: "d1", status: "cancelled", at: "2026-12-01T15:58:00+00:00" } })), history);
    render(<ChatPage />);
    expect(await screen.findByText("Chờ bạn duyệt")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hủy bản nháp" }));
    expect(await screen.findByText("Đã hủy lúc 22:58 ngày 01/12")).toBeTruthy();
    expect(screen.queryByText("Chờ bạn duyệt")).toBeNull();
  });

  it("stops saying a file card waits once it is answered", async () => {
    const card = { type: "file_changes", call_id: "c1", nonce: "n1", summary: "Sửa a.txt", folder: "T:/thu", expires_at: "2099-01-01T00:00:00+00:00", files: [] };
    const replies = [{ ...answer("Mình đề xuất sửa a.txt"), actions: [card], task_status: "awaiting_confirmation" }, { ...answer("Đã ghi a.txt"), task_status: "done" }];
    server(() => new Response(JSON.stringify(replies.shift())));
    render(<ChatPage />);
    typeAndSend("Sửa a.txt");
    expect(await screen.findByText("Chờ bạn duyệt")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cho phép một lần" }));
    await answered("Đã ghi a.txt");
    expect(screen.queryByText("Chờ bạn duyệt")).toBeNull();
  });

  it("does not say a file card of an earlier visit waits for a decision", async () => {
    const card = { type: "file_changes", call_id: "c1", nonce: "n1", summary: "Sửa a.txt", folder: "T:/thu", expires_at: "2099-01-01T00:00:00+00:00", files: [] };
    const payload = { ...answer("Mình đề xuất sửa a.txt"), actions: [card], task_status: "awaiting_confirmation" };
    server(() => new Response("{}"), { pending: null, messages: [{ role: "user", text: "Sửa tệp" }, { role: "assistant", text: "Mình đề xuất sửa a.txt", payload }] });
    render(<ChatPage />);
    expect(await screen.findByText("Đề xuất này đã đóng.")).toBeTruthy();
    expect(screen.queryByText("Chờ bạn duyệt")).toBeNull();
  });

  it("does not call an answer finished when one of its steps failed", async () => {
    const payload = { ...answer("Lịch tuần này"), task_status: "done",
                      steps: [{ id: 1, kind: "tool_call", title: "Đọc lịch Google", state: "failed", detail: "Google chưa kết nối" }] };
    server(() => new Response("{}"), { pending: null, messages: [{ role: "user", text: "Đọc lịch" }, { role: "assistant", text: "Lịch tuần này", payload }] });
    const { container } = render(<ChatPage />);
    expect(await screen.findByText("Đã trả lời, có bước không thành công")).toBeTruthy();
    expect(container.querySelector(".meta-check")).toBeNull();
  });

  it("goes past the sidebar to the card that waits", async () => {
    server(() => new Response("{}"));
    render(<ChatPage />);
    await screen.findByRole("button", { name: "Cho phép một lần" });
    fireEvent.click(screen.getByRole("button", { name: "Tới thẻ đang chờ bạn" }));
    expect(document.activeElement?.className).toContain("chat-confirm");
  });

  it("confirms with the button and sends the current draft only", async () => {
    const { posts } = server(body => new Response(JSON.stringify(
      body.control ? answer("Đã lưu lịch.") : answer("Câu trả lời"))));
    render(<ChatPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Cho phép một lần" }));
    await answered("Đã lưu lịch.");
    expect(posts[0]).toMatchObject({ question: "Cho phép một lần", control: "confirm", draft_id: "d1", draft_hash: "d1".repeat(32), session_id: SESSION });
    typeAndSend("Lịch tuần này");
    await answered("Câu trả lời");
    expect(posts[1]).not.toHaveProperty("draft_id");  // the confirmed draft is not sent again (plan item W2)
  });

  it("puts a suggestion in the box without sending it", async () => {
    const { posts } = server(() => new Response(JSON.stringify(answer("Đã trả lời"))), { messages: [], pending: null });
    render(<ChatPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Điều kiện xét tốt nghiệp là gì?" }));
    await waitFor(() => expect((screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement).value).toBe("Điều kiện xét tốt nghiệp là gì?"));
    expect(posts).toHaveLength(0);
  });

  it("goes on after the Google sign-in without a message of its own, and hides it in the history", async () => {
    window.history.replaceState(null, "", "/?google=connected");
    const history = { pending: null, messages: [
      { role: "user", text: "Tạo lịch họp" }, { role: "assistant", text: "Cần đăng nhập Google" },
      { role: "user", text: "Tiếp tục công việc đang chờ", hidden: true }, { role: "assistant", text: "Đã làm tiếp" }] };
    const { posts } = server(() => new Response(JSON.stringify(answer("Đã đồng bộ"))), history);
    render(<ChatPage />);
    await answered("Đã đồng bộ");
    expect(posts).toHaveLength(1);
    expect(posts[0]).toMatchObject({ question: "Tiếp tục công việc đang chờ", resume: true });
    expect(screen.getByText("Đã làm tiếp")).toBeTruthy();
    expect(screen.queryByText("Tiếp tục công việc đang chờ")).toBeNull();
    window.history.replaceState(null, "", "/");
  });

  it("types a question with the waiting draft, keeps a failed turn and retries the same request", async () => {
    let fail = true;
    const { posts } = server(() => (fail ? new Response("", { status: 500 }) : new Response(JSON.stringify(answer("Đã xử lý")))),
                             { messages: [], pending: { draft_id: "d1", expires_at: null } });
    render(<ChatPage />);
    await waitFor(() => expect(screen.getByText(/Xin chào/)).toBeTruthy());
    typeAndSend("chốt");
    expect(await screen.findByText(/Ứng dụng gặp lỗi khi xử lý/)).toBeTruthy();
    expect(screen.getByText("chốt")).toBeTruthy();  // the question stays on screen
    expect(screen.getByRole("button", { name: "Sao chép chi tiết lỗi" })).toBeTruthy();
    expect(posts[0]).toMatchObject({ question: "chốt", draft_id: "d1" });
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    await answered("Đã xử lý");
    expect(posts[1].request_id).toBe(posts[0].request_id);
    expect(screen.queryByText(/Ứng dụng gặp lỗi/)).toBeNull();
  });

  it("keeps an answer that arrived before the history did", async () => {
    let release: (value: Response) => void = () => {};
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST") return streamed(new Response(JSON.stringify(answer("Câu trả lời mới"))));
      if (url.endsWith("/messages")) return new Promise<Response>(resolve => { release = resolve; });
      return new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    typeAndSend("Câu hỏi mới");
    await answered("Câu trả lời mới");
    release(new Response(JSON.stringify({ messages: [{ role: "user", text: "Câu hỏi cũ" }], pending: null })));
    expect(await screen.findByText("Câu hỏi cũ")).toBeTruthy();
    const bubbles = [...document.querySelectorAll(".message-body")].map(node => node.textContent);
    expect(bubbles).toEqual(["Câu hỏi cũ", "Câu hỏi mới", "Câu trả lời mới"]);
  });

  it("shows the progress lines and can stop waiting without losing the request", async () => {
    const posts: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/v1/chat/stop") return new Response('{"stopping": false}');  // not running here: stop waiting
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        if (posts.length === 2) return streamed(new Response(JSON.stringify(answer("Kết quả đã lưu"))));
        const signal = init.signal as AbortSignal;
        const encoder = new TextEncoder();
        return new Response(new ReadableStream({
          start(controller) {
            controller.enqueue(encoder.encode('event: status\ndata: {"text": "Đang tìm trong quy chế…"}\n\n'));
            signal.addEventListener("abort", () => controller.error(new DOMException("aborted", "AbortError")));
          },
        }), { headers: { "Content-Type": "text/event-stream" } });
      }
      return url.endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Điều kiện tốt nghiệp?");
    expect(await screen.findByText("Đang tìm trong quy chế…")).toBeTruthy();
    // Dừng takes the send button's place in the composer; the answer being written has no button of its own.
    expect(screen.queryByRole("button", { name: "Gửi tin nhắn" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Dừng (Esc)" }).map(button => button.id)).toEqual(["send"]);
    fireEvent.click(screen.getByRole("button", { name: "Dừng (Esc)" }));
    expect(await screen.findByText(/Đã dừng chờ/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi tin nhắn" })).toBeTruthy();  // back to send once stopped
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();  // stopped on purpose: no «Thử lại»
  });

  it("shows the answer as it is written, then the finished answer in its place", async () => {
    const encoder = new TextEncoder();
    let stream: ReadableStreamDefaultController<Uint8Array> | null = null;
    const send = (text: string) => stream!.enqueue(encoder.encode(text));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "POST") {
        return new Response(new ReadableStream<Uint8Array>({ start(controller) { stream = controller; } }),
                            { headers: { "Content-Type": "text/event-stream" } });
      }
      return String(input).endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Điều kiện tốt nghiệp?");
    await waitFor(() => expect(stream).not.toBeNull());
    send('event: delta\ndata: {"text": "Cần **đủ** "}\n\nevent: delta\ndata: {"text": "tín chỉ "}\n\n');
    expect(await screen.findByText("Đang viết câu trả lời…")).toBeTruthy();
    expect(screen.getByText("đủ").tagName).toBe("STRONG");  // the streamed text is markdown too
    send('event: replace\ndata: {"text": "Theo quy chế, "}\n\n');
    expect(await screen.findByText("Theo quy chế,")).toBeTruthy();
    send(`event: final\ndata: ${JSON.stringify(answer("Theo quy chế, cần đủ tín chỉ của chương trình."))}\n\n`);
    await answered("Theo quy chế, cần đủ tín chỉ của chương trình.");
    expect(screen.queryByText("Đang viết câu trả lời…")).toBeNull();
    expect(screen.queryByText("Theo quy chế,")).toBeNull();
  });

  it("does not send a bot token or a password", async () => {
    const { posts } = server(() => new Response(JSON.stringify(answer("x"))), { messages: [], pending: null });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("mật khẩu: abc123");
    expect(await screen.findByText(/nhập mật khẩu trực tiếp/)).toBeTruthy();
    expect(posts).toHaveLength(0);
  });
});

describe("ChatPage after a reload or a move", () => {
  const PENDING = { question: "Điều kiện tốt nghiệp?", session_id: SESSION, request_id: "r1" };

  it("does not resend a request whose answer the history already has (F076)", async () => {
    sessionStorage.setItem("chat-pending-request", JSON.stringify(PENDING));
    const { posts } = server(() => new Response(JSON.stringify(answer("Lần hai"))), { pending: null, messages: [
      { role: "user", text: "Điều kiện tốt nghiệp?" }, { role: "assistant", text: "Lần một", payload: answer("Lần một") }] });
    render(<ChatPage />);
    expect(await screen.findByText("Lần một")).toBeTruthy();
    await waitFor(() => expect(sessionStorage.getItem("chat-pending-request")).toBeNull());
    expect(posts).toHaveLength(0);
  });

  it("shows the question again when the history does not have it yet (F076)", async () => {
    sessionStorage.setItem("chat-pending-request", JSON.stringify(PENDING));
    const { posts } = server(() => new Response(JSON.stringify(answer("Cần đủ tín chỉ"))), { messages: [], pending: null });
    render(<ChatPage />);
    await answered("Cần đủ tín chỉ");
    expect(posts[0].request_id).toBe("r1");
    expect(screen.getByText("Điều kiện tốt nghiệp?")).toBeTruthy();
  });

  it("opens the conversation named in ?session_id= (another address of the app has no storage of it; F057)", async () => {
    const other = "22222222-2222-4222-8222-222222222222";
    vi.stubGlobal("location", { ...window.location, search: `?session_id=${other}` });
    vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
    const { gets } = server(() => new Response("{}"));
    render(<ChatPage />);
    await waitFor(() => expect(gets).toContain(`/v1/chat/sessions/${other}/messages`));
    expect(localStorage.getItem("chat-session-id")).toBe(other);
    vi.unstubAllGlobals();
  });

  it("opens a new conversation for ?new=1 (the desktop window's first page)", async () => {
    vi.stubGlobal("location", { ...window.location, search: "?new=1" });
    const replaced = vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
    const { gets } = server(() => new Response("{}"));
    render(<ChatPage />);
    await waitFor(() => expect(replaced).toHaveBeenCalled());
    const fresh = localStorage.getItem("chat-session-id");
    expect(fresh).toBeTruthy();
    expect(fresh).not.toBe(SESSION);
    expect(gets).not.toContain(`/v1/chat/sessions/${SESSION}/messages`);
    vi.unstubAllGlobals();
  });

  it("asks the question carried in ?question= when the project page could not store it (F124)", async () => {
    vi.stubGlobal("location", { ...window.location, search: "?project_id=p1&question=%C4%90%E1%BA%A1o+h%C3%A0m" });
    vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
    const { posts } = server(() => new Response(JSON.stringify(answer("Là giới hạn"))));
    render(<ChatPage />);
    await answered("Là giới hạn");
    expect(posts[0]).toMatchObject({ question: "Đạo hàm", project_id: "p1" });
    vi.unstubAllGlobals();
  });

  it("takes a file dropped anywhere on the page, not only on the message box", async () => {
    server(() => new Response(JSON.stringify(answer("ok"))));
    render(<ChatPage />);
    await answered("Bản nháp mới");
    const dataTransfer = { types: ["Files"], files: [new File(["PK"], "TKB20262.xlsx")] };
    const messages = screen.getAllByText("Bản nháp mới")[0];
    expect(fireEvent.dragOver(messages, { dataTransfer })).toBe(false);  // false: the browser does not open the file itself
    expect(fireEvent.drop(messages, { dataTransfer })).toBe(false);
    expect(await screen.findByText("TKB20262.xlsx")).toBeTruthy();
    expect(fireEvent.drop(messages, { dataTransfer: { types: ["text/plain"], files: [] } })).toBe(true);  // dragged text is left alone
  });

  it("stops an upload with Dừng and gives the question back with its file (F077)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.startsWith("/v1/chat/attachments")) {
        return new Promise<Response>((_, reject) => (init!.signal as AbortSignal).addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
      }
      return url.endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    fireEvent.change(screen.getByLabelText("Chọn ảnh hoặc tệp"), { target: { files: [new File(["a,b"], "lich.csv", { type: "text/csv" })] } });
    typeAndSend("Thêm các lịch này");
    fireEvent.click(await screen.findByRole("button", { name: "Dừng (Esc)" }));
    expect(await screen.findByText(/Đã dừng tải tệp lên/)).toBeTruthy();
    await waitFor(() => expect((screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement).value).toBe("Thêm các lịch này"));
    expect(screen.getByText("lich.csv")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });
});

describe("draftOf", () => {
  it("names the draft an answer leaves waiting", () => {
    expect(draftOf(answer("x", [{ type: "pending_draft", draft_id: "d9" }]) as never)).toBe("d9");
    expect(draftOf(answer("x", [{ type: "builtin_skill", skill_id: "student-qa" }]) as never)).toBeNull();
  });
});

describe("ChatPage conversation list (F126)", () => {
  const OTHER = "22222222-2222-4222-8222-222222222222";
  function listServer(pages: Record<string, unknown>) {
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (init?.method === "DELETE") return new Response(JSON.stringify({ deleted: true, session_id: OTHER }));
      if (url.endsWith("/messages")) return new Response('{"messages": [], "pending": null}');
      if (url in pages) return new Response(JSON.stringify(pages[url]));
      if (url === "/health") return new Response('{"documents": 12}');
      return new Response('{"detail": "Không có"}', { status: 404 });
    });
    return calls;
  }

  it("shows Google Calendar on the home status card only once connected, and still when its session expired", async () => {
    const empty = { "/v1/chat/sessions": { sessions: [], has_more: false, next_offset: null } };
    const cases: [object | null, string | null][] = [
      [{ configured: true, connected: true, expired: false }, "đã kết nối"],
      [{ configured: true, connected: false, expired: true }, "hết phiên đăng nhập"],
      [{ configured: true, connected: false, expired: false }, null],   // never connected: no row
      [null, null],                                                    // status unreadable: no row
    ];
    for (const [status, shown] of cases) {
      const calls = listServer(status ? { ...empty, "/v1/google/status?check=true": status } : empty);
      const { unmount } = render(<ChatPage />);
      await waitFor(() => expect(calls).toContain("GET /v1/google/status?check=true"));
      await screen.findByText("Tài liệu quy chế");
      if (shown) {
        const row = (await screen.findByText("Google Calendar")).closest("li")!;
        expect(row.textContent).toContain(shown);
      } else {
        await waitFor(() => expect(screen.getByText("Tài liệu quy chế").closest("li")!.className).toBe("good"));
        expect(screen.queryByText("Google Calendar")).toBeNull();
      }
      unmount();
      vi.restoreAllMocks();
    }
  });

  it("says on the status card that the search model is missing, with the way to get it", async () => {
    const empty = { "/v1/chat/sessions": { sessions: [], has_more: false, next_offset: null } };
    for (const [there, shown] of [[false, true], [true, false]]) {
      listServer({ ...empty, "/health": { documents: 12, search_model: there } });
      const { unmount } = render(<ChatPage />);
      await waitFor(() => expect(screen.getByText("Tài liệu quy chế").closest("li")!.className).toBe("good"));
      const row = screen.queryByText("Mô hình tìm kiếm")?.closest("li");
      expect(row?.querySelector("a")?.getAttribute("href") ?? null).toBe(shown ? "/welcome" : null);
      unmount();
      vi.restoreAllMocks();
    }
  });

  it("puts a missing model first: its hint, a quiet Google line and a row in the status card", async () => {
    const calls = listServer({ "/v1/chat/sessions": { sessions: [], has_more: false, next_offset: null },
      "/v1/google/status?check=true": { configured: true, connected: false, expired: false },
      "/v1/models/status": { router: true, ready: false, default_is_ollama: false, ollama: null } });
    localStorage.setItem("bk-model-hint-hidden", "1");  // the row stays after the hint was hidden
    const { container } = render(<ChatPage />);
    await waitFor(() => expect(calls).toContain("GET /v1/models/status"));
    const row = (await screen.findByText("Model trả lời")).closest("li")!;
    expect(row.className).toBe("bad");
    expect(within(row).getByRole("link", { name: "chưa có" }).getAttribute("href")).toBe("/settings/models");
    const google = await screen.findByRole("link", { name: "Kết nối Google Calendar" });
    expect(google.closest(".home-note")).toBeTruthy();
    expect(container.querySelector(".home-notice")).toBeNull();
  });

  it("shows «Xuống cuối» to a student who scrolled up, and takes them back", async () => {
    server(() => new Response("{}"));
    const { container } = render(<ChatPage />);
    await screen.findByText("Bản nháp mới");
    const list = container.querySelector<HTMLElement>(".messages")!;
    Object.defineProperties(list, { clientHeight: { value: 500 }, scrollHeight: { value: 2000 } });
    list.scrollTop = 1500;
    fireEvent.scroll(list);
    expect(screen.queryByRole("button", { name: "Xuống cuối" })).toBeNull();
    list.scrollTop = 600;
    fireEvent.scroll(list);
    fireEvent.click(screen.getByRole("button", { name: "Xuống cuối" }));
    expect(list.scrollTop).toBe(1500);
    expect(screen.queryByRole("button", { name: "Xuống cuối" })).toBeNull();
  });

  it("deletes the open conversation after a confirm, starts a new one and refreshes the list", async () => {
    const calls = listServer({ "/v1/chat/sessions": { sessions: [{ id: SESSION, title: "Học phí" }, { id: OTHER, title: "Lịch thi" }],
                                                       has_more: false, next_offset: null } });
    render(<ChatPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xóa cuộc trò chuyện Học phí" }));
    const ask = await screen.findByRole("dialog", { name: "Xóa cuộc trò chuyện?" });
    expect(ask.textContent).toMatch(/Xóa cuộc trò chuyện “Học phí”\?.*vĩnh viễn/);
    fireEvent.click(within(ask).getByRole("button", { name: "Xóa" }));
    await waitFor(() => expect(calls).toContain(`DELETE /v1/chat/sessions/${SESSION}`));
    await waitFor(() => expect(localStorage.getItem("chat-session-id")).not.toBe(SESSION));
    await waitFor(() => expect(calls.filter(call => call === "GET /v1/chat/sessions")).toHaveLength(2));
  });

  it("keeps the conversation when the confirm is cancelled", async () => {
    const calls = listServer({ "/v1/chat/sessions": { sessions: [{ id: OTHER, title: "Lịch thi" }], has_more: false, next_offset: null } });
    render(<ChatPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xóa cuộc trò chuyện Lịch thi" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Xóa cuộc trò chuyện?" })).getByRole("button", { name: "Hủy" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Xóa cuộc trò chuyện?" })).toBeNull());
    expect(calls.some(call => call.startsWith("DELETE"))).toBe(false);
    expect(localStorage.getItem("chat-session-id")).toBe(SESSION);
    expect(screen.getAllByRole("button", { name: "Lịch thi" })).toHaveLength(1);  // the sidebar's list, also on the home page
  });

  it("keeps the unsent text with its conversation; text typed before any message goes to the next new one", async () => {
    listServer({ "/v1/chat/sessions": { sessions: [{ id: OTHER, title: "Lịch thi" }], has_more: false, next_offset: null } });
    render(<ChatPage />);
    const box = () => screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement;
    expect((await screen.findByText(/Xin chào/)).tagName).toBe("H1");
    fireEvent.change(box(), { target: { value: "câu hỏi viết dở" } });
    fireEvent.click(await screen.findByRole("button", { name: "Lịch thi" }));
    await waitFor(() => expect(box().value).toBe(""));
    fireEvent.click(screen.getByRole("button", { name: "Cuộc trò chuyện mới" }));
    await waitFor(() => expect(box().value).toBe("câu hỏi viết dở"));
  });

  it("loads older conversations with Xem thêm", async () => {
    const first = Array.from({ length: 9 }, (_, index) => ({ id: `s${index}`, title: `Cuộc ${index}` }));
    const calls = listServer({
      "/v1/chat/sessions": { sessions: first, has_more: true, next_offset: 50 },
      "/v1/chat/sessions?offset=50": { sessions: [{ id: "old", title: "Cuộc cũ nhất" }], has_more: false, next_offset: null },
    });
    render(<ChatPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem tất cả" }));
    fireEvent.click(screen.getByRole("button", { name: "Xem thêm" }));
    expect(await screen.findByRole("button", { name: "Cuộc cũ nhất" })).toBeTruthy();
    expect(calls).toContain("GET /v1/chat/sessions?offset=50");
    expect(screen.getByRole("button", { name: "Cuộc 8" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Xem thêm" })).toBeNull();  // the last page
  });
});

describe("ChatPage steps and Dừng (bước 3)", () => {
  const step = (id: number, title: string, state: string) => ({ id, kind: "tool_call", title, state });

  it("shows each step while the turn runs, then keeps them under the answer", async () => {
    const encoder = new TextEncoder();
    let stream: ReadableStreamDefaultController<Uint8Array> | null = null;
    const send = (event: string, data: unknown) => stream!.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST" && url === "/v1/chat/stream") {
        return new Response(new ReadableStream({ start(controller) { stream = controller; } }),
                            { headers: { "Content-Type": "text/event-stream" } });
      }
      return url.endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Tìm giờ học tối mai");
    await waitFor(() => expect(stream).not.toBeNull());
    send("step", step(1, "Đọc lịch", "running"));
    expect(await screen.findByText("Đang đọc lịch…")).toBeTruthy();  // a running step reads "Đang …" and ends in "…"
    send("step", step(1, "Đọc lịch", "done"));
    send("step", step(2, "Đang tìm giờ trống…", "running"));
    expect(await screen.findByText("Đang tìm giờ trống…")).toBeTruthy();
    send("final", { ...answer("Có 2 khung giờ trống."), steps: [step(1, "Đọc lịch", "done"), step(2, "Đang tìm giờ trống…", "done")] });
    await answered("Có 2 khung giờ trống.");
    const summary = screen.getByText("Đã làm 2 bước");
    expect(summary.closest("details")!.open).toBe(false);
    expect(screen.getByText("Tìm giờ trống")).toBeTruthy();  // "Đang …" becomes the plain verb once done
  });

  it("starts with Đang suy nghĩ… and shows a step's title and what it found as the turn reaches it", async () => {
    const encoder = new TextEncoder();
    let stream: ReadableStreamDefaultController<Uint8Array> | null = null;
    const send = (event: string, data: unknown) => stream!.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST" && url === "/v1/chat/stream") {
        return new Response(new ReadableStream({ start(controller) { stream = controller; } }),
                            { headers: { "Content-Type": "text/event-stream" } });
      }
      return url.endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Điều kiện tốt nghiệp?");
    expect(await screen.findByText("Đang suy nghĩ…")).toBeTruthy();
    await waitFor(() => expect(stream).not.toBeNull());
    const search = { ...step(1, "Tra cứu quy chế sinh viên: “Điều kiện tốt nghiệp?”", "running") };
    send("step", search);
    // A running step reads "Đang …" (owner, 2026-12-02: «Đang tra cứu quy chế sinh viên»).
    expect(await screen.findByText("Đang tra cứu quy chế sinh viên: “Điều kiện tốt nghiệp?”…")).toBeTruthy();
    send("step", { ...search, detail: "6 đoạn từ 2 văn bản: Quy chế đào tạo; Sổ tay CTSV" });
    // Only the titles show (owner, 2026-12-02): the detail line is not on screen.
    expect(await screen.findByText("Đang tra cứu quy chế sinh viên: “Điều kiện tốt nghiệp?”…")).toBeTruthy();
    expect(screen.queryByText("6 đoạn từ 2 văn bản: Quy chế đào tạo; Sổ tay CTSV")).toBeNull();
  });

  it("stops at the server with Esc: a muted note without «Thử lại», and the next message goes at once", async () => {
    const encoder = new TextEncoder();
    const posts: Record<string, unknown>[] = [];
    let stream: ReadableStreamDefaultController<Uint8Array> | null = null;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/v1/chat/stop") {
        posts.push({ stop: JSON.parse(String(init!.body)).request_id });
        stream!.enqueue(encoder.encode(`event: final\ndata: ${JSON.stringify({ ...answer("Đã dừng theo yêu cầu của bạn."), task_status: "stopped",
                                                                               steps: [step(1, "Đọc lịch", "stopped")] })}\n\n`));
        return new Response('{"stopping": true}');
      }
      if (init?.method === "POST" && url === "/v1/chat/stream") {
        posts.push(JSON.parse(String(init.body)));
        if (posts.length > 2) return streamed(new Response(JSON.stringify(answer("Kết quả lần hai"))));
        return new Response(new ReadableStream({ start(controller) { stream = controller; } }),
                            { headers: { "Content-Type": "text/event-stream" } });
      }
      return url.endsWith("/messages") ? new Response('{"messages": [], "pending": null}') : new Response('{"sessions": []}');
    });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Tìm giờ học tối mai");
    await screen.findByRole("button", { name: "Dừng (Esc)" });
    fireEvent.keyDown(window, { key: "Escape" });
    expect(await screen.findByText("Đã dừng theo yêu cầu của bạn.")).toBeTruthy();
    expect(posts[1]).toEqual({ stop: posts[0].request_id });
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    expect(screen.getByText("Đã dừng theo yêu cầu của bạn.").closest("article")!.className).toContain("message-stopped");
    typeAndSend("Tìm giờ học tối mai");
    await answered("Kết quả lần hai");
    expect(posts[2].request_id).not.toBe(posts[0].request_id);
  });

  it("replays the saved steps of an earlier answer", async () => {
    server(() => new Response("{}"), { pending: null, messages: [
      { role: "user", text: "Điều kiện tốt nghiệp?" },
      { role: "assistant", text: "Cần đủ tín chỉ.", payload: { ...answer("Cần đủ tín chỉ."),
        steps: [step(1, "Đang tìm trong quy chế và văn bản của Trường…", "done")] } }] });
    render(<ChatPage />);
    expect(await screen.findByText("Đã làm 1 bước")).toBeTruthy();
    expect(screen.getByText("Tìm trong quy chế và văn bản của Trường")).toBeTruthy();
  });
});

describe("a failed model", () => {
  it("is shown as an error, with the step it stopped at marked stopped and the settings link", async () => {
    const failed = { ...answer("Model Ollama (qwen2.5:7b) gặp lỗi: hết lượt hoặc vượt giới hạn gọi (429). Mình đã dừng và chưa "
                               + "thực hiện gì cho yêu cầu này. Bạn hãy thử lại sau, hoặc đổi model trong [Cài đặt model](/settings/models)."),
                     generated_by: "model-error", task_status: "unavailable",
                     steps: [{ id: 1, kind: "tool_call", title: "Phân tích yêu cầu", state: "stopped" }] };
    server(() => new Response(JSON.stringify(failed)), { messages: [], pending: null });
    render(<ChatPage />);
    await screen.findByText(/Xin chào/);
    typeAndSend("Thêm lịch học nhóm tối mai");
    await screen.findAllByRole("link", { name: "Cài đặt model" });
    const link = screen.getAllByRole("link", { name: "Cài đặt model" }).find(item => item.closest("article.message"));
    expect(link?.getAttribute("href")).toBe("/settings/models");
    expect(link!.closest("article.message")!.className).toContain("message-error");
    expect(screen.getByRole("link", { name: "Đổi model" }).getAttribute("href")).toBe("/settings/models");
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeTruthy();
    expect(document.querySelector(".turn-step.stopped")).toBeTruthy();  // stopped, not done
    expect(document.querySelector(".turn-step.done")).toBeNull();
  });
});

describe("ChatPage long history (web goal 10)", () => {
  const LONG = { pending: null, messages: Array.from({ length: 150 }, (_, index) => (
    index % 2 ? { role: "assistant", text: `Trả lời ${index}`, payload: answer(`Trả lời ${index}`) }
              : { role: "user", text: `Hỏi ${index}` })) };

  it("renders the newest turns first and brings back older ones on request, keeping the ones shown", async () => {
    server(() => new Response(JSON.stringify(answer("Đã trả lời"))), LONG);
    const { container } = render(<ChatPage />);
    await answered("Trả lời 149");
    const shown = () => container.querySelectorAll(".messages > .message:not(.welcome)").length;
    expect(shown()).toBe(WINDOW);
    expect(screen.queryByText("Hỏi 0")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Hiện tin nhắn cũ hơn" }));
    expect(shown()).toBe(WINDOW + MORE);
    fireEvent.click(screen.getByRole("button", { name: "Hiện tin nhắn cũ hơn" }));
    expect(shown()).toBe(WINDOW + 2 * MORE);
    fireEvent.click(screen.getByRole("button", { name: "Hiện tin nhắn cũ hơn" }));
    expect(shown()).toBe(150);
    expect(screen.getByText("Hỏi 0")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Hiện tin nhắn cũ hơn" })).toBeNull();
    typeAndSend("Câu mới");  // a new turn adds to the list, nothing is hidden again
    await answered("Đã trả lời");
    expect(screen.getByText("Hỏi 0")).toBeTruthy();
  });

  it("shows earlier turns when the list is scrolled near its top", async () => {
    server(() => new Response(JSON.stringify(answer("Đã trả lời"))), LONG);
    const { container } = render(<ChatPage />);
    await answered("Trả lời 149");
    const list = container.querySelector(".messages") as HTMLElement;
    list.scrollTop = 0;
    fireEvent.scroll(list);
    await waitFor(() => expect(container.querySelectorAll(".messages > .message").length).toBe(WINDOW + MORE));
  });
});
