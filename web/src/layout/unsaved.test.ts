import { afterEach, expect, it } from "vitest";
import { installUnsaved } from "./unsaved";

afterEach(() => { document.body.innerHTML = ""; });

function type(field: HTMLInputElement | HTMLTextAreaElement, text: string) {
  field.value = text;
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

it("counts what was typed, not what a page was filled with", () => {
  document.body.innerHTML = "<textarea>đã lưu</textarea><input type='checkbox'>";
  installUnsaved();
  const [text, box] = [document.querySelector("textarea")!, document.querySelector("input")!];
  expect(window.bkUnsaved!()).toBe(false);
  box.dispatchEvent(new Event("input", { bubbles: true }));
  expect(window.bkUnsaved!()).toBe(false);
  type(text, "câu đang viết");
  expect(window.bkUnsaved!()).toBe(true);
  type(text, " ");  // sent: the box is empty again
  expect(window.bkUnsaved!()).toBe(false);
  type(text, "câu khác");
  text.remove();  // its page was left
  expect(window.bkUnsaved!()).toBe(false);
});

it("counts a file beside the chat box", () => {
  installUnsaved();
  document.body.innerHTML = "<div data-unsaved=''></div>";
  expect(window.bkUnsaved!()).toBe(true);
});
