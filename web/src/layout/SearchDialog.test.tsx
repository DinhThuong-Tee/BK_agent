import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SearchDialog } from "./SearchDialog";

afterEach(() => vi.restoreAllMocks());

describe("SearchDialog", () => {
  it("says a failed load failed, with Thử lại, instead of 'no conversations' (F103)", async () => {
    let fail = true;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => (fail
      ? new Response('{"detail": "Máy chủ đang bận."}', { status: 503 })
      : new Response('{"sessions": [{"id": "s1", "title": "Học phí"}]}')));
    render(<SearchDialog open onClose={vi.fn()} onOpen={vi.fn()} />);
    expect(await screen.findByText(/Máy chủ đang bận/)).toBeTruthy();
    expect(screen.queryByText("Chưa có cuộc trò chuyện nào")).toBeNull();
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByRole("button", { name: "Học phí" })).toBeTruthy();
    expect(screen.queryByRole("listbox")).toBeNull();  // a plain list of buttons (F080)
  });

  it("lists only the project's conversations in a project chat (F031)", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"sessions": []}'));
    render(<SearchDialog open projectId="p1" onClose={vi.fn()} onOpen={vi.fn()} />);
    expect(await screen.findByText("Chưa có cuộc trò chuyện nào")).toBeTruthy();
    expect(fetch).toHaveBeenCalledWith("/v1/chat/sessions?project_id=p1", expect.anything());
  });
});

describe("SearchDialog delete and paging (F126)", () => {
  it("deletes a project conversation after a confirm and tells the page", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => (init?.method === "DELETE"
      ? new Response('{"deleted": true, "session_id": "s1"}')
      : new Response('{"sessions": [{"id": "s1", "title": "Học phí"}, {"id": "s2", "title": "Lịch thi"}], "has_more": false}')));
    const onDeleted = vi.fn();
    render(<SearchDialog open projectId="p1" onClose={vi.fn()} onOpen={vi.fn()} onDeleted={onDeleted} />);
    fireEvent.click(await screen.findByRole("button", { name: "Xóa cuộc trò chuyện Học phí" }));
    const ask = await screen.findByRole("dialog", { name: "Xóa cuộc trò chuyện?" });
    expect(ask.textContent).toContain("Dự án và tài liệu của dự án vẫn được giữ nguyên.");
    expect(fetch).toHaveBeenCalledTimes(1);  // nothing is deleted before the answer
    fireEvent.click(within(ask).getByRole("button", { name: "Xóa" }));
    await waitFor(() => expect(onDeleted).toHaveBeenCalledWith("s1"));
    expect(fetch).toHaveBeenCalledWith("/v1/chat/sessions/s1?project_id=p1", expect.objectContaining({ method: "DELETE" }));
    expect(screen.queryByRole("button", { name: "Học phí" })).toBeNull();
    expect(screen.getByRole("button", { name: "Lịch thi" })).toBeTruthy();
  });

  it("does nothing when the confirm is cancelled, and says when a delete fails", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => (init?.method === "DELETE"
      ? new Response('{"detail": "Cuộc trò chuyện đang xử lý một yêu cầu."}', { status: 409 })
      : new Response('{"sessions": [{"id": "s1", "title": "Học phí"}]}')));
    const onDeleted = vi.fn();
    render(<SearchDialog open onClose={vi.fn()} onOpen={vi.fn()} onDeleted={onDeleted} />);
    fireEvent.click(await screen.findByRole("button", { name: "Xóa cuộc trò chuyện Học phí" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Xóa cuộc trò chuyện?" })).getByRole("button", { name: "Hủy" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Xóa cuộc trò chuyện?" })).toBeNull());
    expect(fetch).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Xóa cuộc trò chuyện Học phí" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Xóa cuộc trò chuyện?" })).getByRole("button", { name: "Xóa" }));
    expect(await screen.findByText(/Chưa xóa được cuộc trò chuyện: Cuộc trò chuyện đang xử lý/)).toBeTruthy();
    expect(onDeleted).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Học phí" })).toBeTruthy();
  });

  it("loads the next page with Xem thêm", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async input => (String(input).includes("offset=50")
      ? new Response('{"sessions": [{"id": "s2", "title": "Lịch thi cũ"}], "has_more": false, "next_offset": null}')
      : new Response('{"sessions": [{"id": "s1", "title": "Học phí"}], "has_more": true, "next_offset": 50}')));
    render(<SearchDialog open projectId="p1" onClose={vi.fn()} onOpen={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem thêm cuộc trò chuyện cũ hơn" }));
    expect(await screen.findByRole("button", { name: "Lịch thi cũ" })).toBeTruthy();
    expect(fetch).toHaveBeenCalledWith("/v1/chat/sessions?project_id=p1&offset=50", expect.anything());
    expect(screen.queryByRole("button", { name: /Xem thêm/ })).toBeNull();
  });
});
