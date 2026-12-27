// The button menus of the chat page (the composer's «+», the conversation's title): one behaviour for both. Opened by
// the keyboard the menu takes the focus; ↑ ↓ Home End move in it, Esc closes it and goes back to its button (and is
// marked handled, so it does not also stop the running turn), a click or a focus elsewhere closes it.
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";

const itemsOf = (menu: HTMLElement | null) => [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)') ?? [])];

export function onMenuKey(event: KeyboardEvent<HTMLElement>): void {
  const items = itemsOf(event.currentTarget);
  const at = items.indexOf(document.activeElement as HTMLElement);
  const moves: Record<string, number> = { ArrowDown: at + 1, ArrowUp: at < 0 ? -1 : at - 1, Home: 0, End: -1 };
  const next = moves[event.key];
  if (next === undefined || !items.length) return;
  event.preventDefault();
  items[(next + items.length) % items.length].focus();
}

export function useMenu() {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  const show = useCallback((focus: boolean) => {
    setOpen(true);
    if (focus) window.setTimeout(() => itemsOf(menu.current)[0]?.focus());
  }, []);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => { if (!wrap.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("click", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("click", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return useMemo(() => ({
    open, close, wrap, trigger, menu,
    onTriggerClick: (event: MouseEvent) => (open ? setOpen(false) : show(event.detail === 0)),  // detail 0: Enter or Space
    onTriggerKey: (event: KeyboardEvent) => { if (event.key === "ArrowDown") { event.preventDefault(); show(true); } },
  }), [open, close, show]);
}
