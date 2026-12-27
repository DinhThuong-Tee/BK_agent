import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown, safeUrl, shortUrl } from "./parse";

describe("parseInline", () => {
  it("keeps only http(s) links and shows bare addresses short", () => {
    expect(parseInline("[bấm](javascript:alert(1))")).toEqual([{ kind: "text", text: "[bấm](javascript:alert(1))" }]);
    expect(parseInline("Xem https://ctt.hust.edu.vn/a/b/mau-don.doc.")).toEqual([
      { kind: "text", text: "Xem " },
      { kind: "link", href: "https://ctt.hust.edu.vn/a/b/mau-don.doc", label: "ctt.hust.edu.vn/…/mau-don.doc" },
      { kind: "text", text: "." },
    ]);
    expect(parseInline("**Điều 6** và `QĐ`")).toEqual([
      { kind: "strong", text: "Điều 6" }, { kind: "text", text: " và " }, { kind: "code", text: "QĐ" }]);
  });

  it("ends a bare address before typographic quotes", () => {
    expect(parseInline("trên trang “http://ctt-daotao.hust.edu.vn”\nBước 1")).toEqual([
      { kind: "text", text: "trên trang “" },
      { kind: "link", href: "http://ctt-daotao.hust.edu.vn/", label: "ctt-daotao.hust.edu.vn" },
      { kind: "text", text: "”\nBước 1" },
    ]);
    expect(parseInline("«https://ctt.hust.edu.vn/a»")[1]).toMatchObject({ href: "https://ctt.hust.edu.vn/a" });
  });

  it("ends a bare address at an unbalanced closing parenthesis", () => {
    const parts = parseInline("HLS ((https://www.facebook.com/hlshust)Trường Kinh tế (https://www.facebook.com/safcsemhust))");
    expect(parts.filter(part => part.kind === "link").map(part => (part as { href: string }).href))
      .toEqual(["https://www.facebook.com/hlshust", "https://www.facebook.com/safcsemhust"]);
    expect(parts.map(part => ("text" in part ? part.text : part.label)).join(""))
      .toBe("HLS ((facebook.com/hlshust)Trường Kinh tế (facebook.com/safcsemhust))");
    expect(parseInline("https://vi.wikipedia.org/wiki/A_(b)")[0]).toMatchObject({ href: "https://vi.wikipedia.org/wiki/A_(b)" });
  });

  it("keeps balanced parentheses in a named link's address", () => {
    const href = "https://ctt.hust.edu.vn/files/Bieu%20mau%20(kem%20Quy%20che).pdf";
    expect(parseInline(`Tải [tại đây](${href}).`)).toEqual([
      { kind: "text", text: "Tải " },
      expect.objectContaining({ kind: "link", href, label: "tại đây" }),
      { kind: "text", text: "." },
    ]);
  });

  it("reads *italic* and _italic_, but not a product, a code name or a lone star", () => {
    expect(parseInline("Hạn *trước 15/01* và _cả tuần_.")).toEqual([
      { kind: "text", text: "Hạn " }, { kind: "em", text: "trước 15/01" }, { kind: "text", text: " và " },
      { kind: "em", text: "cả tuần" }, { kind: "text", text: "." }]);
    for (const plain of ["2*3*4", "ma_hoc_phan", "điểm * hệ số * 2", "_ _"]) expect(parseInline(plain)).toEqual([{ kind: "text", text: plain }]);
    expect(parseInline("**đậm**")).toEqual([{ kind: "strong", text: "đậm" }]);
  });

  it("never treats markup as HTML", () => {
    expect(parseInline("<img src=x onerror=alert(1)>")).toEqual([{ kind: "text", text: "<img src=x onerror=alert(1)>" }]);
  });
});

describe("parseMarkdown", () => {
  it("reads tables, headings, rules and code fences", () => {
    const blocks = parseMarkdown("## Lịch\n| Thứ | Giờ |\n| --- | --- |\n| 2 | 7:00 |\n---\n```\nx < y\n```");
    expect(blocks.map(block => block.kind)).toEqual(["heading", "table", "rule", "code"]);
    expect(blocks[0]).toMatchObject({ level: 2 });
    const levels = (text: string) => parseMarkdown(text).flatMap(block => (block.kind === "heading" ? [block.level] : []));
    expect(levels("### Một\n#### Hai\n### Ba")).toEqual([2, 3, 2]);  // from h2, no level skipped
    expect(levels("# Một\n### Hai")).toEqual([2, 3]);
    expect(blocks[1]).toMatchObject({ rows: [[[{ kind: "text", text: "2" }], [{ kind: "text", text: "7:00" }]]] });
    expect(blocks[3]).toEqual({ kind: "code", text: "x < y" });
  });

  it("reads numbered lists with a start, one nested level and wrapped lines", () => {
    const [list] = parseMarkdown("3. Nộp đơn\n  - bản giấy\n    có chữ ký\n4. Chờ duyệt");
    expect(list).toMatchObject({ kind: "list", ordered: true, start: 3 });
    if (list.kind !== "list") throw new Error("not a list");
    expect(list.items).toHaveLength(2);
    expect(list.items[0].children?.items[0]).toEqual([{ kind: "text", text: "bản giấy" }, { kind: "text", text: " có chữ ký" }]);
  });

  it("joins prose lines into one paragraph", () => {
    expect(parseMarkdown("Dòng một\nDòng hai\n\nĐoạn mới")).toEqual([
      { kind: "paragraph", content: [{ kind: "text", text: "Dòng một\nDòng hai" }] },
      { kind: "paragraph", content: [{ kind: "text", text: "Đoạn mới" }] },
    ]);
  });
});

describe("urls", () => {
  it("accepts only http and https", () => {
    expect(safeUrl("data:text/html,x")).toBeNull();
    expect(safeUrl("https://hust.edu.vn")?.hostname).toBe("hust.edu.vn");
    expect(shortUrl("https://www.hust.edu.vn/")).toBe("hust.edu.vn");
  });
});
