import { afterEach, describe, expect, it } from "vitest";
import { applyMotion, MOTION_KEY, savedMotion } from "./display";

describe("motion switch", () => {
  afterEach(() => { localStorage.clear(); delete document.documentElement.dataset.motion; });

  it("is on unless the student turned it off, whatever the system says", () => {
    expect(savedMotion()).toBe("on");
    localStorage.setItem(MOTION_KEY, "something else");
    expect(savedMotion()).toBe("on");
  });

  it("marks <html> only when off, and remembers the choice", () => {
    applyMotion("off");
    expect(document.documentElement.dataset.motion).toBe("off");
    expect(savedMotion()).toBe("off");
    applyMotion("on");
    expect(document.documentElement.dataset.motion).toBeUndefined();
    expect(localStorage.getItem(MOTION_KEY)).toBe("on");
  });
});
