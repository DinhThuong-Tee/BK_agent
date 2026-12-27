import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Citation } from "../api/chat";
import { canDock, clampWidth } from "./SourcePanel";
import { groupSources, Sources, sourcesLine } from "./Sources";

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

  it("tells the school's documents from the unchecked ones on the folded line", () => {
    const note = cite({ id: "n", source: "kb_09__thamkhao_01.md", source_id: null, title: null, url: null, verified: false });
    const { container } = render(<Sources citations={[cite({}), cite({ id: "b", source_id: "qd2", title: "Quy định học phí" }), note]} />);
    expect(container.querySelector("summary")!.textContent).toBe("Nguồn · 2 văn bản của Trường · 1 tài liệu chưa đối chiếu");
    expect(container.querySelector(".sources-unchecked")!.textContent).toBe("1 tài liệu chưa đối chiếu");
    expect(container.querySelector("details")!.open).toBe(false);
    expect(sourcesLine(groupSources([cite({})]))).toEqual({ checked: "1 văn bản của Trường", unchecked: "" });
    expect(sourcesLine(groupSources([note]))).toEqual({ checked: "", unchecked: "1 tài liệu chưa đối chiếu" });
    // A project's own file is neither the school's nor a note.
    expect(sourcesLine(groupSources([cite({ source_id: null, source: "de-cuong.pdf", title: null, verified: null })])).checked).toBe("1 tài liệu");
  });

  it("shows the first articles of the school's documents while the list is folded, and brings the open list into view", () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const articles = [6, 7, 8, 9, 10, 11].map(n => cite({ id: `a${n}`, section: `Điều ${n} — QĐ 5445/QĐ-ĐHBK: Mục ${n}` }));
    const note = cite({ id: "n", source: "kb_09__thamkhao_01.md", source_id: null, title: null, url: null, verified: false, section: "Ghi chú" });
    const { container } = render(<Sources citations={[note, ...articles]} />);
    const shown = () => [...container.querySelectorAll(".sources-cited button")].map(button => button.textContent);
    expect(shown()).toEqual(["Điều 6: Mục 6", "Điều 7: Mục 7", "Điều 8: Mục 8", "Điều 9: Mục 9", "Thêm 2 điều khoản"]);  // no unchecked note
    const list = container.querySelector("details")!;
    list.open = true;
    fireEvent(list, new Event("toggle"));
    expect(shown()).toEqual([]);
    expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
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
    fireEvent.click(screen.getAllByRole("button", { name: "Điều 7: Phúc khảo" })[0]);

    expect(String(fetch.mock.calls[0][0])).toBe(
      "/v1/sources/document?source=kb_04_phuc_khao__qd5445-2025_01.md&passage=kb_04_phuc_khao__qd5445-2025_01%3A2%3A0");
    const dialog = await screen.findByRole("dialog", { name: "Nguồn: Quy chế đào tạo 2025" });
    await waitFor(() => expect(dialog.querySelector(".source-passage-focus")?.textContent).toContain("phúc khảo bài thi"));
    expect(dialog.querySelectorAll(".source-passage")).toHaveLength(2);
    await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: "center" }));  // after the effect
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
    fireEvent.click(screen.getAllByRole("button", { name: "Điều 6: Hoãn thi" })[0]);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});

describe("the pinned source panel (2026-12-18)", () => {
  it("leaves the chat 420 px, and floats in a window too narrow for that", () => {
    expect(clampWidth(900, 1280)).toBe(1280 - 264 - 420);
    expect(clampWidth(100, 1280)).toBe(320);
    expect([canDock(1004), canDock(1003)]).toEqual([true, false]);
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(documentReply)));
    const wide = window.innerWidth;
    localStorage.setItem("bk-source-pinned", "1");
    window.innerWidth = 900;
    render(<Sources citations={[cite({})]} />);
    fireEvent.click(screen.getByRole("button", { name: "Quy chế đào tạo 2025" }));
    expect(screen.getByRole("dialog").className).not.toContain("docked");
    expect((screen.getByRole("button", { name: "Ghim khung nguồn" }) as HTMLButtonElement).disabled).toBe(true);
    window.innerWidth = wide;
    fireEvent(window, new Event("resize"));
    expect(screen.getByRole("dialog").className).toContain("docked");  // still wanted: docks once there is room
    fireEvent.click(screen.getByRole("button", { name: "Đóng" }));
    localStorage.removeItem("bk-source-pinned");
  });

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
