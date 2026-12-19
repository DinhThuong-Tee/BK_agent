import { afterEach, expect, it, vi } from "vitest";
import { appPage, go, installNavigation } from "./navigate";

let remove = () => {};
afterEach(() => { remove(); document.body.innerHTML = ""; vi.unstubAllGlobals(); });

it("knows the app's pages from API addresses, files and other sites", () => {
  const origin = "http://127.0.0.1:8000";
  for (const path of ["/", "/?project_id=1", "/skills", "/connections/google", "/settings/models", "/projects?edit=1", "/projects/abc"]) {
    expect(appPage(path, origin)).toBe(path);
  }
  for (const href of ["/v1/skills/x/download", "/docs", "/assets/a.js", "//evil.example/skills", "https://hust.edu.vn/", "http://localhost:8000/", "mailto:a@b.c"]) {
    expect(appPage(href, origin)).toBeNull();
  }
});

it("takes a plain click on a page link only", () => {
  const navigate = vi.fn();
  remove = installNavigation(navigate);
  document.body.innerHTML = `<a id="page" href="/skills"><b>Skills</b></a><a id="tab" href="/skills" target="_blank">x</a>
    <a id="file" href="/skills" download>x</a><a id="api" href="/v1/x">x</a>`;
  const stop = vi.fn((event: Event) => { const taken = event.defaultPrevented; event.preventDefault(); return taken; });
  window.addEventListener("click", stop);  // jsdom cannot load a page
  const click = (selector: string, init = {}) => {
    document.querySelector(selector)!.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, ...init }));
    return stop.mock.results.at(-1)!.value;
  };
  expect(click("#page b")).toBe(true);
  expect(navigate).toHaveBeenCalledWith("/skills");
  for (const [selector, init] of [["#page", { ctrlKey: true }], ["#tab", {}], ["#file", {}], ["#api", {}]] as const) expect(click(selector, init)).toBe(false);
  expect(navigate).toHaveBeenCalledTimes(1);
  window.removeEventListener("click", stop);
});

it("loads the page normally without a router and outside the app's pages", () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { origin: window.location.origin, assign });
  go("/skills");
  remove = installNavigation(vi.fn());
  go("/docs");
  expect(assign.mock.calls).toEqual([["/skills"], ["/docs"]]);
});
