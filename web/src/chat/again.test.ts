import { describe, expect, it } from "vitest";
import type { ChatAnswer } from "../api/chat";
import { questionToRepeat, typedText } from "./again";
import type { Turn } from "./Message";

const user = (text: string, more = {}): Turn => ({ id: text, role: "user", text, ...more });
const bot = (actions: unknown[] = []): Turn => ({ id: "a", role: "assistant", text: "Đáp", live: false, payload: { answer: "Đáp", actions } as unknown as ChatAnswer });

describe("again", () => {
  it("repeats only a plain typed question of the newest answer", () => {
    expect(questionToRepeat([user("Học phí?"), bot()])).toBe("Học phí?");
    expect(questionToRepeat([user("Học phí?"), bot(), user("Khác")])).toBeNull();
    expect(questionToRepeat([user("Tóm tắt\n[Tệp: a.txt]"), bot()])).toBeNull();
    expect(questionToRepeat([user("Tạo lịch"), bot([{ type: "confirm_draft" }])])).toBeNull();
  });
  it("does not repeat a button's message, marked or right after a card with buttons in the history", () => {
    expect(questionToRepeat([user("Cho phép một lần", { pressed: true, fresh: true }), bot()])).toBeNull();
    expect(questionToRepeat([bot([{ type: "ask_user" }]), user("K67"), bot()])).toBeNull();
    expect(questionToRepeat([bot([{ type: "ask_user" }]), user("Câu mới", { fresh: true }), bot()])).toBe("Câu mới");
  });
  it("gives the question without its file line", () => {
    expect(typedText("Tóm tắt\n[Tệp: a.txt]")).toBe("Tóm tắt");
  });
});
