/**
 * BK-Agent desktop window (pywebview, desktop/bridge.py). In an ordinary browser nothing here changes behaviour.
 *
 * - Links to other sites and mailto: go to the system browser / mail app, never inside the app window; same-site
 *   links that ask for a new tab open in the window itself.
 * - <a download> (the form draft, a skill's folder as .zip) is saved through the app's own Save dialog.
 * - OAuth: Google refuses sign-in in embedded windows, so the provider page opens in the system browser through the
 *   one-time handoff link from /connect (app/core/oauth/handoff.py); the window waits for the result.
 */
import { api, apiBytes } from "./api/client";
import { go } from "./layout/navigate";
import { showToast } from "./layout/popup";

export type DesktopApi = {
  open_external(url: string): Promise<boolean>;
  save_text(name: string, text: string): Promise<string>;
  /** A .zip file as base64 (the Skills page's «Tải về»); "" when cancelled or refused. */
  save_zip?(name: string, data: string): Promise<string>;
  /** A file a skill's script wrote (.xlsx, .pdf, .csv, .txt) as base64; both empty when cancelled. */
  save_file?(name: string, data: string): Promise<{ path: string; error: string }>;
  /** A copy of the student's data (the page «Ứng dụng»), written by the app itself; both empty when cancelled. */
  save_backup?(): Promise<{ path: string; error: string }>;
  /** An edited copy the agent made, by its id, written by the app itself; both empty when cancelled. */
  save_copy?(copyId: string): Promise<{ path: string; error: string }>;
};

declare global {
  interface Window {
    pywebview?: { api?: Partial<DesktopApi> };
    /** Chrome and Edge; not Firefox or Safari. */
    showSaveFilePicker?(options: object): Promise<{ name: string; createWritable(): Promise<{ write(data: BufferSource): Promise<void>; close(): Promise<void> }> }>;
  }
}

export function desktopApi(): DesktopApi | null {
  const bridge = window.pywebview?.api;
  return bridge?.open_external && bridge.save_text ? bridge as DesktopApi : null;
}

export type LinkRoute = "default" | "window" | "external" | "save";

/** What the desktop window does with a click on a link (pure, for tests). */
export function routeLink(href: string, target: string, download: boolean, origin: string): LinkRoute {
  if (download) return "save";
  let url: URL;
  try { url = new URL(href, origin); } catch { return "default"; }
  if (url.protocol === "mailto:") return "external";
  if (url.protocol !== "http:" && url.protocol !== "https:") return "default";
  if (url.origin !== origin) return "external";
  return target === "_blank" ? "window" : "default";
}

function base64(bytes: Uint8Array): string {
  let binary = "";
  for (let start = 0; start < bytes.length; start += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
  }
  return btoa(binary);
}

async function saveLink(bridge: DesktopApi, anchor: HTMLAnchorElement): Promise<void> {
  const response = await fetch(anchor.href);
  if (!response.ok) throw new Error(String(response.status));
  const name = anchor.getAttribute("download") || "";
  if (name.toLowerCase().endsWith(".zip") || response.headers.get("Content-Type")?.startsWith("application/zip")) {
    if (!bridge.save_zip) throw new Error("save_zip");
    saved(await bridge.save_zip(name || "skill.zip", base64(new Uint8Array(await response.arrayBuffer()))));
    return;
  }
  saved(await bridge.save_text(name || "ban-nhap.txt", await response.text()));
}

/** The bridge answers the saved path, or "" when the student closed the Save dialog. */
function saved(path: string): void {
  if (path) showToast(`Đã lưu tệp: ${path}`, "success");
}

const FILE_TYPES: Record<string, string> = {
  ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".pdf": "application/pdf", ".csv": "text/csv", ".txt": "text/plain" };

/**
 * «Lưu về máy» on a script card: the student picks the place each time (owner, 2026-12-28), in the app's own dialog or the
 * browser's. A browser without one saves nothing: it would drop the file in a folder nobody chose. Returns where it was
 * saved, or "" when the dialog was closed. ``load`` fetches the bytes.
 */
export async function saveFile(name: string, load: () => Promise<Uint8Array>): Promise<string> {
  const plain = name.split("/").pop() || name;
  const bridge = desktopApi();
  if (bridge) {
    if (!bridge.save_file) throw new Error("Cửa sổ app đang chạy bản cũ. Hãy đóng rồi mở lại BK-Agent.");
    const result = await bridge.save_file(plain, base64(await load()));
    if (result.error) throw new Error(result.error);
    return result.path;
  }
  if (!window.showSaveFilePicker) throw new Error("Trình duyệt này không cho chọn chỗ lưu. Hãy dùng cửa sổ BK-Agent, Chrome hoặc Edge.");
  const suffix = plain.slice(plain.lastIndexOf(".")).toLowerCase();
  let target;
  try {  // before the bytes: a browser opens the dialog only right after the click
    target = await window.showSaveFilePicker({ suggestedName: plain, excludeAcceptAllOption: true,
      types: [{ accept: { [FILE_TYPES[suffix] ?? "text/plain"]: [suffix] } }] });
  } catch (cause) {
    if ((cause as Error).name === "AbortError") return "";
    throw cause;
  }
  if (!target.name.toLowerCase().endsWith(suffix)) throw new Error(`Chưa lưu: tên tệp phải có đuôi ${suffix}.`);
  const bytes = await load();
  const writer = await target.createWritable();
  await writer.write(bytes);
  await writer.close();
  return target.name;
}

/** «Tải về» of an edited copy (files/SaveCopy.tsx): as ``saveFile``, but in the app's window the app writes the file, and
 *  refuses the one the copy was made from. */
export async function saveCopy(copyId: string, name: string): Promise<string> {
  const bridge = desktopApi();
  if (!bridge) return saveFile(name, () => apiBytes(`/v1/files/copies/${copyId}/download`));
  if (!bridge.save_copy) throw new Error("Cửa sổ app đang chạy bản cũ. Hãy đóng rồi mở lại BK-Agent.");
  const result = await bridge.save_copy(copyId);
  if (result.error) throw new Error(result.error);
  return result.path;
}

/** Installed once at start-up; a capturing listener so it runs before React's handlers and the default action. */
export function installDesktopLinks(doc: Document = document): void {
  doc.addEventListener("click", event => {
    const bridge = desktopApi();
    if (!bridge || event.defaultPrevented || event.button !== 0) return;
    const anchor = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
    if (!anchor) return;
    const route = routeLink(anchor.href, anchor.target, anchor.hasAttribute("download"), window.location.origin);
    if (route === "default") return;
    event.preventDefault();
    if (route === "save") void saveLink(bridge, anchor).catch(() => showToast("Không lưu được tệp.", "error"));
    else if (route === "window") go(anchor.href);
    else void bridge.open_external(anchor.href);
  }, true);
}

export type ConnectResult = { url: string; handoff?: string };
const POLL_MS = 2000;
const WAIT_MS = 10 * 60 * 1000;
const pause = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

/**
 * Continue an OAuth flow that /connect started. In a browser: go to the provider as before. In the desktop window:
 * open the handoff link in the system browser, then wait for the callback and open the page it names.
 */
export async function startOAuth(result: ConnectResult, wait = { poll: POLL_MS, limit: WAIT_MS }): Promise<void> {
  const bridge = desktopApi();
  if (!bridge || !result.handoff) { window.location.assign(result.url); return; }
  if (!await bridge.open_external(new URL(result.handoff, window.location.origin).href)) {
    throw new Error("Không mở được trình duyệt để đăng nhập.");
  }
  const page = window.location.pathname;
  for (let waited = 0; waited < wait.limit; waited += wait.poll) {
    await pause(wait.poll);
    const state = await api<{ done: boolean; next?: string }>(`${result.handoff}/result`);
    if (state.done && state.next) {
      // The student opened another page meanwhile (moving does not reload): say so, do not take them away from it.
      if (window.location.pathname !== page) showToast("Đã đăng nhập xong trong trình duyệt.", "success");
      else window.location.assign(state.next);
      return;
    }
  }
  throw new Error("Hết thời gian chờ đăng nhập trong trình duyệt. Hãy kết nối lại.");
}
