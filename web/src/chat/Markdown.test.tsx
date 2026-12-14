import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "../App";
import type { ChatAnswer } from "../api/chat";
import { linkPolicy, Markdown, normaliseLink } from "./Markdown";
import { formatOccurrence } from "./Telegram";

const answer = (fields: Partial<ChatAnswer>): ChatAnswer => ({
  answer: "", citations: [], generated_by: "deepseek", actions: [], task_status: null,
  retrieval: { linear: true, graph: false, selected_mode: "auto", selection_reason: "" }, ...fields,
} as ChatAnswer);

describe("Markdown links", () => {
  it("names the real site of a link whose label hides it (F026)", () => {
    const { container } = render(<Markdown text="Đăng nhập [cổng HUST](https://hust-login.example.com/a) hoặc https://ctt.hust.edu.vn/x" links={null} />);
    expect(screen.getByRole("link", { name: "cổng HUST" }).getAttribute("href")).toBe("https://hust-login.example.com/a");
    expect(container.textContent).toContain("cổng HUST (hust-login.example.com)");
    expect(container.querySelectorAll(".link-host")).toHaveLength(1);  // a bare address already shows its site
  });

  it("makes a link from the cited sources clickable, compared after normalising (F026)", () => {
    const policy = linkPolicy(answer({ links: ["HTTPS://CTT.hust.edu.vn/DSPublic/"] }));
    render(<Markdown text="Xem [trang CTT](https://ctt.hust.edu.vn/DSPublic#muc-3)" links={policy} />);
    expect(screen.getByRole("link", { name: "trang CTT" }).getAttribute("href")).toBe("https://ctt.hust.edu.vn/DSPublic#muc-3");
  });

  it("shows a link that is not in the sources as plain text, the address visible (F026)", () => {
    const policy = linkPolicy(answer({ links: ["https://ctt.hust.edu.vn/a"] }));
    const { container } = render(<Markdown text="Nộp tại [cổng HUST](https://hust-login.example.com/a) hoặc https://evil.example.org/x" links={policy} />);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(container.textContent).toContain("cổng HUST (https://hust-login.example.com/a)");
    expect(container.textContent).toContain("https://evil.example.org/x");
  });

  it("keeps a page of the app clickable whatever the sources, but not another site or the API (F026)", () => {
    render(<Markdown text="Mở [Kết nối](/connections), [lạ](//evil.example.org/x) hoặc [API](/v1/chat/sessions)" />);
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Kết nối" }).getAttribute("href")).toBe("/connections");
    expect(screen.getByRole("link", { name: "Kết nối" }).getAttribute("target")).toBeNull();
  });

  it("decides which addresses an answer may link to (F026)", () => {
    expect(linkPolicy(undefined)!.size).toBe(0);                                   // a draft: no outside link
    expect(linkPolicy(answer({ generated_by: "task-agent" }))).toBeNull();          // composed by the app
    const cited = { id: "1", source: "a.md", section: "", excerpt: "", score: 1, retriever: "linear" as const,
                    url: "https://sv-ctt.hust.edu.vn/#/" };
    expect([...linkPolicy(answer({ citations: [cited] }))!]).toEqual(["https://sv-ctt.hust.edu.vn"]);  // saved before `links`
    expect([...linkPolicy(answer({ citations: [cited], links: ["https://a.vn/x/"] }))!]).toEqual(["https://a.vn/x", "https://sv-ctt.hust.edu.vn"]);
    expect(normaliseLink("HTTPS://Ctt.HUST.edu.vn/Path/?q=1#top")).toBe("https://ctt.hust.edu.vn/Path/?q=1");
  });
});

describe("render errors", () => {
  it("shows a bad delivery date as it came instead of throwing (F102)", () => {
    expect(formatOccurrence("không phải ngày")).toBe("không phải ngày");
  });

  it("shows a way back instead of a blank page (F102)", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const Broken = () => { throw new Error("hỏng"); };
    render(<ErrorBoundary><Broken /></ErrorBoundary>);
    expect(screen.getByRole("alert").textContent).toContain("Trang gặp lỗi khi hiển thị");
    expect(screen.getByRole("button", { name: "Tải lại trang" })).toBeTruthy();
    vi.restoreAllMocks();
  });
});
