// Moving between the app's pages without loading the document again. A plain click on any <a href> to a page of the
// app is taken here (App.tsx AppNavigation installs it), so links stay ordinary links: Ctrl+click, middle click,
// target, download and other sites keep the browser's behaviour. Code uses go(href) instead of location.assign.
type Navigator = (to: string) => void;
let navigator: Navigator | null = null;

/** The pages of App.tsx; any other path of this origin (/v1/…, /docs, a file) loads as before. */
const PAGES = /^\/(?:|welcome|skills|mcp|connections(?:\/google)?|settings\/(?:models|personal|files|school)|projects(?:\/[^/]+)?)\/?$/;

/** "/projects?edit=1" when ``href`` is a page of this app, else null. */
export function appPage(href: string, origin = window.location.origin): string | null {
  let url: URL;
  try { url = new URL(href, origin); } catch { return null; }
  return url.origin === origin && PAGES.test(url.pathname) ? url.pathname + url.search + url.hash : null;
}

/** Open a page: in place when it is one of the app's, else a normal load. */
export function go(href: string): void {
  const page = appPage(href);
  if (page && navigator) navigator(page);
  else window.location.assign(href);
}

function onClick(event: MouseEvent): void {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const anchor = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
  if (!anchor || anchor.hasAttribute("download") || (anchor.target && anchor.target !== "_self")) return;
  if (anchor.getAttribute("href")!.startsWith("#")) return;
  const page = appPage(anchor.href);
  if (!page || !navigator) return;
  event.preventDefault();
  navigator(page);
}

/** Installed by the router; returns the removal. Bubble phase: a handler that called preventDefault wins. */
export function installNavigation(navigate: Navigator): () => void {
  navigator = navigate;
  document.addEventListener("click", onClick);
  return () => { navigator = null; document.removeEventListener("click", onClick); };
}
