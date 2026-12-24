import { describe, expect, it } from "vitest";
import { attachmentProblem } from "./Composer";

describe("attachmentProblem", () => {
  const file = (name: string) => new File(["x"], name);

  it("takes an Excel file in a plain chat, where the student sends the term's timetable", () => {
    expect(attachmentProblem(file("TKB20261.XLSX"), false)).toBeNull();
  });

  it("takes documents and the old Office formats in a plain chat and in a project", () => {
    for (const name of ["a.pdf", "a.docx", "a.DOC", "a.pptx", "a.ppt", "a.xlsx", "a.xls"]) {
      expect(attachmentProblem(file(name), false)).toBeNull();
      expect(attachmentProblem(file(name), true)).toBeNull();
    }
  });

  it("allows documents 20 MB, and an Excel file of a plain chat 8 MB", () => {
    const heavy = (name: string) => Object.defineProperty(file(name), "size", { value: 12 * 1024 * 1024 });
    expect(attachmentProblem(heavy("a.pptx"), false)).toBeNull();
    expect(attachmentProblem(heavy("a.xls"), false)).toContain("8 MB");
    expect(attachmentProblem(heavy("a.xls"), true)).toBeNull();
  });

  it("still refuses what the server cannot read", () => {
    expect(attachmentProblem(file("a.zip"), false)).toContain("PowerPoint");
    expect(attachmentProblem(file("a.exe"), true)).toContain("PowerPoint");
  });
});
