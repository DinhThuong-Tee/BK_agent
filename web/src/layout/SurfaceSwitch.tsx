// «Mở trên web» / «Mở trong app» (owner, 2026-12-18): one button at the top right of every page. In the desktop
// window it opens this page in the system browser (the window stays, owner's choice); in a browser it asks the
// desktop window to show this page, and only when this server runs inside the app (GET /v1/desktop/status). The
// open conversation and the display settings go along (desktop.ts surfacePath). Disabled while a turn runs: its
// answer streams only where it was asked.
import { useEffect, useState } from "react";
import { appIsRunning, desktopApi, openInApp, openOnWeb, surfacePath } from "../desktop";
import { savedDensity, savedMotion, savedTextSize } from "./display";
import { Icons } from "./icons";
import { showToast } from "./popup";
import { savedTheme } from "./theme";

/** In the window the bridge (window.pywebview.api) comes a moment after the page; until then a page that the server
 *  says runs in the app cannot tell the window from a browser, so it waits this long before offering «Mở trong app». */
export const BRIDGE_WAIT_MS = 1500;

type Side = "web" | "app";

export function displaySettings(): Record<string, string> {
  return { theme: savedTheme(), text: savedTextSize(), density: savedDensity(), motion: savedMotion() };
}

export function SurfaceSwitch({ sessionId = null, busy = false, className = "" }: {
  /** The chat page's open conversation; the other pages have none. */
  sessionId?: string | null;
  /** A turn is running on this page. */
  busy?: boolean;
  className?: string;
}) {
  // "web": this is the window, the button opens the browser; "app": a browser with the app running; null: no button.
  const [side, setSide] = useState<Side | null>(() => (desktopApi() ? "web" : null));
  const [working, setWorking] = useState(false);

  useEffect(() => {  // once: which side this page is on
    if (desktopApi()) return;
    let alive = true;
    let timer = 0;
    const ready = () => { if (alive && desktopApi()) setSide("web"); };
    window.addEventListener("pywebviewready", ready);
    void appIsRunning().then(running => {
      if (!alive || !running || desktopApi()) return;
      timer = window.setTimeout(() => { if (alive && !desktopApi()) setSide(current => current ?? "app"); }, BRIDGE_WAIT_MS);
    });
    return () => { alive = false; window.clearTimeout(timer); window.removeEventListener("pywebviewready", ready); };
  }, []);

  if (!side) return null;
  const label = side === "web" ? "Mở trên web" : "Mở trong app";
  const switchOver = async () => {
    const path = surfacePath(window.location, sessionId, displaySettings());
    setWorking(true);
    try {
      if (side === "web") {
        const bridge = desktopApi();
        if (!bridge) throw new Error("Không mở được trình duyệt.");
        await openOnWeb(bridge, path);
        showToast("Đã mở trang này trong trình duyệt.", "success");
      } else {
        await openInApp(path);
        showToast("Đã mở trang này trong app BK-Agent. Bạn có thể đóng tab này.", "success");
      }
    } catch (error) {
      showToast((error as Error).message || "Chưa chuyển được. Hãy thử lại.", "error");
    } finally {
      setWorking(false);
    }
  };
  return (
    <button type="button" className={`surface-switch ${className}`.trim()} disabled={busy || working} onClick={switchOver}
            title={busy ? "Chờ câu trả lời xong rồi hãy chuyển" : side === "web"
              ? "Mở trang này trong trình duyệt (cửa sổ app vẫn giữ nguyên)" : "Mở trang này trong cửa sổ app BK-Agent"}>
      {side === "web" ? Icons.web : Icons.app}<span>{label}</span>
    </button>
  );
}
