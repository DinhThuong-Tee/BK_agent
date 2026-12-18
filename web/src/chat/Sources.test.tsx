import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Citation } from "../api/chat";
import { groupSources, Sources } from "./Sources";

const cite = (fields: Partial<Citation>): Citation => ({
  id: "kb_04_phuc_khao__qd5445-2025_01:1:0", source: "kb_04_phuc_khao__qd5445-2025_01.md",
  section: "Điều 6 — QĐ 5445/QĐ-ĐHBK: Hoãn thi", excerpt: "", score: 1, retriever: "linear",
  source_id: "qd5445-2025", title: "Quy chế đào tạo 2025", url: "https://ctt.hust.edu.vn/qc.pdf", verified: true, ...fields,
} as Citation);

const documentReply = {
  source_id: "qd5445-2025", title: "Quy chế đào tạo 2025", url: "https://ctt.hust.edu.vn/qc.pdf", verified: true,
  focus: "kb_04_phuc_khao__qd5445-2025_01:2:0", anchor_url: "https://ctt.hust.edu.vn/qc.pdf#page=7", page: 7,
  before: 0, after: 3,
  passages: [
    { id: "kb_04_phuc_khao__qd5445-2025_01:1:0", section: "Điều 6 — QĐ 5445/QĐ-ĐHBK: Hoãn thi", text: "1. Sinh viên được hoãn thi." },
    { id: "kb_04_phuc_khao__qd5445-2025_01:2:0", section: "Điều 7 — QĐ 5445/QĐ-ĐHBK: Phúc khảo", text: "1. Sinh viên được phúc khảo bài thi." },
  ],
};

afterEach(() => vi.restoreAllMocks());

describe("Sources", () => {
  it("keeps each cited section with its own passage", () => {
    const groups = groupSources([cite({}), cite({ id: "b", section: "Điều 7 — QĐ 5445/QĐ-ĐHBK: Phúc khảo" }), cite({ id: "c" })]);
    expect(groups).toHaveLength(1);
    expect(groups[0].sections.map(section => [section.label, section.item.id])).toEqual([
      ["Điều 6: Hoãn thi", "kb_04_phuc_khao__qd5445-2025_01:1:0"], ["Điều 7: Phúc khảo", "b"]]);
  });

  it("links the original at the cited passage when the server found it there", () => {
    render(<Sources citations={[cite({ anchor_url: "https://ctsv.hust.edu.vn/a#:~:text=Sinh%20vi%C3%AAn" })]} />);
    const link = screen.getByRole("link", { name: "Mở bản gốc: Quy chế đào tạo 2025" });
    expect(link.getAttribute("href")).toBe("https://ctsv.hust.edu.vn/a#:~:text=Sinh%20vi%C3%AAn");
    expect(link.getAttribute("target")).toBe("_blank");
  });

  it("opens a section in the panel, scrolled to its passage and highlighted", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(documentReply)));
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    render(<Sources citations={[cite({}), cite({ id: "kb_04_phuc_khao__qd5445-2025_01:2:0", section: "Điều 7 — QĐ 5445/QĐ-ĐHBK: Phúc khảo" })]} />);
    fireEvent.click(screen.getByRole("button", { name: "Điều 7: Phúc khảo" }));

    expect(String(fetch.mock.calls[0][0])).toBe(
      "/v1/sources/document?source=kb_04_phuc_khao__qd5445-2025_01.md&passage=kb_04_phuc_khao__qd5445-2025_01%3A2%3A0");
    const dialog = await screen.findByRole("dialog", { name: "Nguồn: Quy chế đào tạo 2025" });
    await waitFor(() => expect(dialog.querySelector(".source-passage-focus")?.textContent).toContain("phúc khảo bài thi"));
    expect(dialog.querySelectorAll(".source-passage")).toHaveLength(2);
    expect(scroll).toHaveBeenCalledWith({ block: "center" });
    expect(screen.getByRole("link", { name: "Mở bản gốc ↗" }).getAttribute("href")).toBe("https://ctt.hust.edu.vn/qc.pdf#page=7");
    expect(dialog.textContent).toContain("trang 7 của bản PDF");
    expect(dialog.textContent).toContain("3 đoạn phía sau");

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says so when the cited passage is no longer in the corpus, and when the document cannot be opened", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response(JSON.stringify({ ...documentReply, focus: null })))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Không tìm thấy văn bản nguồn này." }), { status: 404 }));
    render(<Sources citations={[cite({})]} />);
    fireEvent.click(screen.getByRole("button", { name: "Quy chế đào tạo 2025" }));
    expect(await screen.findByText(/không còn đoạn được dẫn/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Đóng" }));
    fireEvent.click(screen.getByRole("button", { name: "Điều 6: Hoãn thi" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});

describe("the pinned source panel (2026-12-18)", () => {
  it("docks as a column without a scrim, remembers it, and makes room for the chat", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(documentReply)));
    render(<Sources citations={[cite({})]} />);
    fireEvent.click(screen.getByRole("button", { name: "Quy chế đào tạo 2025" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ghim khung nguồn" }));
    const panel = screen.getByRole("dialog", { name: "Nguồn: Quy chế đào tạo 2025" });
    expect(panel.className).toContain("docked");
    expect(panel.getAttribute("aria-modal")).toBe("false");
    expect(document.querySelector(".source-panel-scrim")).toBeNull();
    expect(document.body.classList.contains("source-docked")).toBe(true);
    expect(localStorage.getItem("bk-source-pinned")).toBe("1");
    fireEvent.keyDown(screen.getByRole("separator"), { key: "ArrowLeft" });
    expect(Number(localStorage.getItem("bk-source-width"))).toBeGreaterThan(0);
    fireEvent.keyDown(document, { key: "Escape" });  // docked: Esc outside the panel leaves it open
    expect(screen.queryByRole("dialog")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Đóng" }));
    expect(document.body.classList.contains("source-docked")).toBe(false);
  });
});
