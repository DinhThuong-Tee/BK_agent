import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { highlight } from "./highlight";
import { Markdown } from "./Markdown";

it("colours comments, strings, numbers and keywords, and never loses a character", () => {
  const code = "def f(x):  # chú thích\n    return \"a # b\" + 12\n";
  const pieces = highlight(code, "python");
  expect(pieces.map(piece => piece.text).join("")).toBe(code);
  expect(pieces.filter(piece => piece.kind !== "plain").map(piece => [piece.kind, piece.text])).toEqual([
    ["keyword", "def"], ["comment", "# chú thích"], ["keyword", "return"], ["string", "\"a # b\""], ["number", "12"]]);
  for (const [lang, text] of [["sql", "SELECT 'a' -- x"], ["js", "`mở"], ["c", "/* dở"], ["", "def"], ["json", "{\"a\": 1}"]]) {
    expect(highlight(text, lang).map(piece => piece.text).join("")).toBe(text);
  }
});

it("shows the language and copies the code as written", async () => {
  const writeText = vi.fn(async () => {});
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  render(<Markdown text={"```python\nprint(1)\n```"} />);
  expect(screen.getByText("python")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Sao chép mã" }));
  expect(await screen.findByRole("button", { name: "Đã sao chép" })).toBeTruthy();
  expect(writeText).toHaveBeenCalledWith("print(1)");
});
