import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Composer } from "./Composer";

const setup = () => {
  const onSend = vi.fn(async () => false);
  render(<Composer projectId={null} busy={false} placeholder="" onSend={onSend} onNotice={vi.fn()} />);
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

  it("attaches a pasted file when there is no text with it", () => {
    setup();
    paste(["Files"], [new File(["a,b"], "lich.csv", { type: "text/csv" })]);
    expect(screen.getByText("lich.csv")).toBeTruthy();
  });
});
