import { fireEvent, render, screen } from "@testing-library/react";
import { act } from "@testing-library/react";
import { createRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { resetPopups } from "../layout/popup";
import { Composer, type ComposerHandle } from "./Composer";

beforeEach(() => { sessionStorage.clear(); resetPopups(); });

const setup = () => {
  const onSend = vi.fn(async () => false);
  render(<Composer projectId={null} sessionId="s1" busy={false} placeholder="" onSend={onSend} onNotice={vi.fn()} />);
  return onSend;
};
const paste = (types: string[], files: File[]) => {
  const items = files.map(file => ({ kind: "file", getAsFile: () => file }));
  return fireEvent.paste(screen.getByLabelText("Câu hỏi"), { clipboardData: { types, items } });
};

describe("Composer", () => {
  it("pastes the text of a copied Excel range, not the picture that comes with it (F112)", () => {
    URL.createObjectURL = vi.fn(() => "blob:anh");  // jsdom has none
    URL.revokeObjectURL = vi.fn();
    setup();
    const picture = new File(["png"], "image.png", { type: "image/png" });
    expect(paste(["text/plain", "text/html", "Files"], [picture])).toBe(true);  // not prevented: the browser pastes the text
    expect(screen.queryByText("image.png")).toBeNull();
  });

  it("never drops what is being typed: a request goes before it, a question replaces it with a way back", () => {
    const box = createRef<ComposerHandle>();
    render(<Composer ref={box} projectId={null} sessionId="s1" busy={false} placeholder="" onSend={vi.fn(async () => false)} onNotice={vi.fn()} />);
    const input = screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement;
    act(() => box.current!.insert("Điều kiện xét tốt nghiệp là gì?"));
    expect(document.querySelector(".bk-toast")).toBeNull();  // the box was empty
    fireEvent.change(input, { target: { value: "họp nhóm tối mai" } });
    act(() => box.current!.insert("Tạo lịch cá nhân: "));
    expect(input.value).toBe("Tạo lịch cá nhân: họp nhóm tối mai");
    act(() => box.current!.insert("Đọc lịch tuần này"));
    expect(input.value).toBe("Đọc lịch tuần này");
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    expect(input.value).toBe("Tạo lịch cá nhân: họp nhóm tối mai");
  });

  it("keeps the \"+\" menu to work to ask for and a file; pages are in the sidebar", () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Thêm tác vụ hoặc đính kèm" }));
    expect(screen.getAllByRole("menuitem").map(item => item.querySelector("span:last-child")!.firstChild!.textContent)).toEqual([
      "Soạn đơn / email", "Tạo lịch cá nhân", "Đăng ký học phần", "Đăng ký lịch học", "Thêm ảnh & tệp", "Tìm tài liệu trên máy"]);
  });

  it("moves in the \"+\" menu with the arrow keys and goes back to its button on Esc", () => {
    setup();
    const plus = screen.getByRole("button", { name: "Thêm tác vụ hoặc đính kèm" });
    fireEvent.click(plus);
    const items = screen.getAllByRole("menuitem");
    items[0].focus();
    fireEvent.keyDown(items[0], { key: "ArrowUp" });
    expect(document.activeElement).toBe(items[items.length - 1]);
    fireEvent.keyDown(document.activeElement!, { key: "Home" });
    expect(document.activeElement).toBe(items[0]);
    fireEvent.keyDown(items[0], { key: "Escape" });
    expect(document.activeElement).toBe(plus);
    expect(plus.getAttribute("aria-expanded")).toBe("false");
  });

  it("offers /hoi when \"/\" is typed, completed with Tab, Enter or a click", () => {
    const onSend = setup();
    const input = screen.getByLabelText("Câu hỏi") as HTMLTextAreaElement;
    for (const typed of ["/", "/ho"]) {
      fireEvent.change(input, { target: { value: typed } });
      expect(screen.getByRole("button", { name: /Hỏi theo quy chế/ })).toBeTruthy();
      fireEvent.keyDown(input, { key: typed === "/" ? "Tab" : "Enter" });
      expect(input.value).toBe("/hoi ");
      expect(screen.queryByRole("button", { name: /Hỏi theo quy chế/ })).toBeNull();
    }
    expect(onSend).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: "/x" } });
    expect(screen.queryByRole("button", { name: /Hỏi theo quy chế/ })).toBeNull();
  });

  it("attaches a pasted file when there is no text with it", () => {
    setup();
    paste(["Files"], [new File(["a,b"], "lich.csv", { type: "text/csv" })]);
    expect(screen.getByText("lich.csv")).toBeTruthy();
  });
});
