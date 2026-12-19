// Motion helpers (2026-12-18): the switch of Cá nhân hóa → Hiển thị (display.ts, data-motion="off") and View
// Transitions for changes inside one page: the theme cross-fades, the «Của bạn / Khám phá» tab's mark slides. Pages
// change by a full load (<a href>), so these are not used between pages (bk-extras.css fades the new page in instead).
import { flushSync } from "react-dom";

/** False when the student turned the motion off. */
export function motionOn(): boolean {
  return document.documentElement.dataset.motion !== "off";
}

/** Run ``update`` (DOM or React state; React's is flushed at once) inside a View Transition when the motion is on
 *  and the browser has them; otherwise run it as it is. ``kind`` names the transition on <html> (data-vt) while it
 *  runs, so bk-extras.css can time each kind. */
export function withViewTransition(update: () => void, kind = ""): void {
  if (!motionOn() || typeof document.startViewTransition !== "function") {
    update();
    return;
  }
  const root = document.documentElement;
  if (kind) root.dataset.vt = kind;
  try {
    const transition = document.startViewTransition(() => flushSync(update));
    transition.finished.finally(() => { if (root.dataset.vt === kind) delete root.dataset.vt; });
  } catch {
    delete root.dataset.vt;
    update();
  }
}
