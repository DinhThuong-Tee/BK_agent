import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { resetPopups } from "../layout/popup";
import { store } from "../layout/storage";
import { sayWhenChanged } from "./about";

let visibility = "visible";
beforeEach(() => {
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility as DocumentVisibilityState);
  store.set("bk-app-version", "0.1.4");
});
afterEach(() => { resetPopups(); vi.restoreAllMocks(); visibility = "visible"; });
const said = () => document.querySelectorAll(".bk-toast").length;

it("says at once that the app has a new version", () => {
  sayWhenChanged("0.1.5");
  expect(document.body.textContent).toContain("đã lên bản 0.1.5");
  sayWhenChanged("0.1.5");
  expect(said()).toBe(1);
});

it("waits for the window when the app was updated in the tray", () => {
  visibility = "hidden";
  sayWhenChanged("0.1.5");
  sayWhenChanged("0.1.5");  // a second page part that asks
  expect(said()).toBe(0);
  visibility = "visible";
  document.dispatchEvent(new Event("visibilitychange"));
  document.dispatchEvent(new Event("visibilitychange"));
  expect(said()).toBe(1);
});
