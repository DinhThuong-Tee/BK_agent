import { afterEach, describe, expect, it, vi } from "vitest";
import { closing } from "./reopen";

describe("a browser tab while the app opens again", () => {
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  async function outcome(answers: (() => Response)[]): Promise<string[]> {
    const went: string[] = [];
    vi.stubGlobal("location", { assign: (path: string) => went.push(path) });
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => (answers.shift() ?? (() => new Response("{}")))());
    await closing("/v1/app/reopen", {}, () => {}, 1);
    await vi.waitFor(() => expect(went.length).toBe(1));
    return went;
  }

  it("loads the page that says how to come back when the new run does not know it", async () => {
    const seen = await outcome([() => new Response("{}"), () => new Response("{}"),
      () => new Response(JSON.stringify({ detail: "Mở lại từ cửa sổ." }), { status: 401 })]);
    expect(seen).toEqual(["/"]);
  });

  it("waits while nothing answers", async () => {
    const seen = await outcome([() => new Response("{}"), () => { throw new TypeError("refused"); }, () => new Response("{}")]);
    expect(seen).toEqual(["/"]);
  });
});
