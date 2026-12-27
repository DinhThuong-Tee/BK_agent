import { describe, expect, it } from "vitest";
import { loopbackChat, unsentText } from "./session";

describe("unsentText", () => {
  it("keeps each conversation's own text, and an unsent first question for the next new conversation", () => {
    unsentText.save(null, "a", "góp ý cho bản nháp");
    expect(unsentText.load(null, "b")).toBe("");
    expect(unsentText.load(null, "a")).toBe("góp ý cho bản nháp");
    unsentText.save(null, "empty", "câu hỏi mới");
    unsentText.park(null, "empty");
    expect(unsentText.load(null, "empty")).toBe("");
    unsentText.unpark(null, "new");
    expect(unsentText.load(null, "new")).toBe("câu hỏi mới");
    unsentText.unpark(null, "another");
    expect(unsentText.load(null, "another")).toBe("");
  });
});

describe("loopbackChat", () => {
  it("carries the conversation and project from localhost to 127.0.0.1 (F057)", () => {
    expect(loopbackChat("s1", { hostname: "localhost", port: "8000", protocol: "http:", search: "?project_id=p1" }))
      .toBe("http://127.0.0.1:8000/?session_id=s1&project_id=p1");
    expect(loopbackChat("s1", { hostname: "127.0.0.1", port: "8000", protocol: "http:", search: "" })).toBeNull();
  });
});
