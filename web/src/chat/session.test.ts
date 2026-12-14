import { describe, expect, it } from "vitest";
import { loopbackChat } from "./session";

describe("loopbackChat", () => {
  it("carries the conversation and project from localhost to 127.0.0.1 (F057)", () => {
    expect(loopbackChat("s1", { hostname: "localhost", port: "8000", protocol: "http:", search: "?project_id=p1" }))
      .toBe("http://127.0.0.1:8000/?session_id=s1&project_id=p1");
    expect(loopbackChat("s1", { hostname: "127.0.0.1", port: "8000", protocol: "http:", search: "" })).toBeNull();
  });
});
