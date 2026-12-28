import { afterEach, describe, expect, it, vi } from "vitest";
import { desktopApi, installDesktopLinks, routeLink, saveFile, startOAuth } from "./desktop";

const ORIGIN = "http://127.0.0.1:8000";

function stubBridge() {
  const bridge = { open_external: vi.fn().mockResolvedValue(true), save_text: vi.fn().mockResolvedValue("C:/x.txt") };
  window.pywebview = { api: bridge };
  return bridge;
}

afterEach(() => {
  delete window.pywebview;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

describe("routeLink", () => {
  it("sends other sites and mailto out of the window and keeps the app's own pages in it", () => {
    expect(routeLink("https://ctt.hust.edu.vn/x", "_blank", false, ORIGIN)).toBe("external");
    expect(routeLink("https://ctt.hust.edu.vn/x", "", false, ORIGIN)).toBe("external");
    expect(routeLink("mailto:a@hust.edu.vn?subject=x", "", false, ORIGIN)).toBe("external");
    expect(routeLink("/connections/google", "_blank", false, ORIGIN)).toBe("window");
    expect(routeLink("http://localhost:8000/", "_blank", false, ORIGIN)).toBe("external");
    expect(routeLink("/planner", "", false, ORIGIN)).toBe("default");
    expect(routeLink("blob:http://127.0.0.1:8000/abc", "", true, ORIGIN)).toBe("save");
    expect(routeLink("javascript:alert(1)", "", false, ORIGIN)).toBe("default");
  });
});

describe("desktop bridge", () => {
  it("is absent in an ordinary browser", () => {
    expect(desktopApi()).toBeNull();
    window.pywebview = { api: {} };  // pywebview injects the methods a moment after load
    expect(desktopApi()).toBeNull();
  });

  it("opens outside links in the system browser and leaves the browser alone without the bridge", () => {
    installDesktopLinks();
    document.body.innerHTML = '<a id="out" href="https://ctt.hust.edu.vn/" target="_blank">x</a>';
    const link = document.getElementById("out")!;

    const plain = new MouseEvent("click", { bubbles: true, cancelable: true });
    link.dispatchEvent(plain);
    expect(plain.defaultPrevented).toBe(false);

    const bridge = stubBridge();
    const desktop = new MouseEvent("click", { bubbles: true, cancelable: true });
    link.dispatchEvent(desktop);
    expect(desktop.defaultPrevented).toBe(true);
    expect(bridge.open_external).toHaveBeenCalledWith("https://ctt.hust.edu.vn/");
  });

  it("saves a download link through the app's Save dialog", async () => {
    installDesktopLinks();
    const bridge = stubBridge();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("Kính gửi Ban Đào tạo"));
    document.body.innerHTML = '<a id="d" href="blob:http://127.0.0.1:8000/1" download="ban-nhap-don.txt">x</a>';
    const click = new MouseEvent("click", { bubbles: true, cancelable: true });
    document.getElementById("d")!.dispatchEvent(click);
    expect(click.defaultPrevented).toBe(true);
    await vi.waitFor(() => expect(bridge.save_text).toHaveBeenCalledWith("ban-nhap-don.txt", "Kính gửi Ban Đào tạo"));
  });

  it("saves a skill's .zip as base64 through save_zip", async () => {
    installDesktopLinks();
    const bridge = { ...stubBridge(), save_zip: vi.fn().mockResolvedValue("C:/x.zip") };
    window.pywebview = { api: bridge };
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(new Uint8Array([0x50, 0x4b, 3, 4]),
      { headers: { "Content-Type": "application/zip" } }));
    document.body.innerHTML = '<a id="z" href="/v1/skills/builtin/wayfinding/download" download="wayfinding-0.2.0.zip">x</a>';
    document.getElementById("z")!.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(bridge.save_zip).toHaveBeenCalledWith("wayfinding-0.2.0.zip", "UEsDBA=="));
    expect(bridge.save_text).not.toHaveBeenCalled();
  });
});

describe("saveFile", () => {
  const load = () => Promise.resolve(new Uint8Array([1]));
  afterEach(() => { delete window.showSaveFilePicker; });

  it("writes where the browser's dialog says, and nothing when it is closed", async () => {
    const write = vi.fn(), close = vi.fn();
    window.showSaveFilePicker = vi.fn().mockResolvedValueOnce({ name: "b.pdf", createWritable: async () => ({ write, close }) })
      .mockRejectedValueOnce(new DOMException("x", "AbortError"));
    expect(await saveFile("out/a.pdf", load)).toBe("b.pdf");
    expect(vi.mocked(window.showSaveFilePicker).mock.calls[0][0]).toMatchObject({ suggestedName: "a.pdf", types: [{ accept: { "application/pdf": [".pdf"] } }] });
    expect(write).toHaveBeenCalledOnce();
    expect(await saveFile("a.pdf", load)).toBe("");
    expect(write).toHaveBeenCalledOnce();
  });

  it("refuses another suffix and a browser that cannot ask", async () => {
    window.showSaveFilePicker = vi.fn().mockResolvedValue({ name: "a.bat", createWritable: vi.fn() });
    await expect(saveFile("a.txt", load)).rejects.toThrow("đuôi .txt");
    delete window.showSaveFilePicker;
    await expect(saveFile("a.txt", load)).rejects.toThrow("không cho chọn chỗ lưu");
  });
});

describe("startOAuth", () => {
  it("goes to the provider directly in a browser", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    await startOAuth({ url: "https://accounts.google.com/o/oauth2/auth?x", handoff: "/v1/desktop/oauth/t" });
    expect(assign).toHaveBeenCalledWith("https://accounts.google.com/o/oauth2/auth?x");
  });

  it("opens the handoff link in the system browser and then the page the callback names", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, origin: ORIGIN, assign });
    const bridge = stubBridge();
    const fetch = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response('{"done": false}'))
      .mockResolvedValueOnce(new Response('{"done": true, "result": "connected", "next": "/connections?google=connected"}'));
    await startOAuth({ url: "https://accounts.google.com/x", handoff: "/v1/desktop/oauth/t" }, { poll: 1, limit: 1000 });
    expect(bridge.open_external).toHaveBeenCalledWith(`${ORIGIN}/v1/desktop/oauth/t`);
    expect(fetch.mock.calls[0][0]).toBe("/v1/desktop/oauth/t/result");
    expect(assign).toHaveBeenCalledWith("/connections?google=connected");
    expect(assign).not.toHaveBeenCalledWith("https://accounts.google.com/x");
  });

  it("gives up after the wait limit", async () => {
    stubBridge();
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response('{"done": false}'));
    await expect(startOAuth({ url: "u", handoff: "/v1/desktop/oauth/t" }, { poll: 1, limit: 3 }))
      .rejects.toThrow(/Hết thời gian/);
  });
});
