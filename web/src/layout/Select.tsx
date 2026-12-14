// A dropdown in the app's own colours, for every choice list (owner, 2026-11-30): the native <select> list follows
// Windows' colours, not the theme, and cannot be styled. ARIA "select-only combobox": a button (role combobox) opens a
// listbox; ↑ ↓ Home End move, Enter / Space choose, Esc / Tab close, typing a letter jumps to the next option starting
// with it. The list is fixed to the window (under the button, or above it when there is no room), so a card or a dialog
// that scrolls never cuts it off; scrolling or resizing the window closes it.
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";

export type SelectOption = { value: string; label: string; hint?: string };

const CHEVRON = <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5.5 8 4.5 4.5L14.5 8" /></svg>;
const CHECK = <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4.5 10.5 3.5 3.5 7.5-8" /></svg>;
const LIST_MAX = 300;   // px, the list's own max height
const GAP = 4;

export function Select({ value, options, onChange, label, placeholder = "— Chọn —", disabled = false, className = "", listWidth = 0 }: {
  value: string; options: SelectOption[]; onChange: (value: string) => void; label: string;
  placeholder?: string; disabled?: boolean; className?: string;
  /** The list's least width, for a small button (the chat's model picker); it stays inside the window. */
  listWidth?: number;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [place, setPlace] = useState<{ left: number; width: number; top?: number; bottom?: number; maxHeight: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const chosen = options.findIndex(option => option.value === value);
  const current = chosen >= 0 ? options[chosen] : null;

  const close = useCallback((focus = true) => {
    setOpen(false);
    if (focus) button.current?.focus();
  }, []);
  const show = (at = chosen >= 0 ? chosen : 0) => {
    if (disabled || !options.length) return;
    setActive(at);
    setOpen(true);
  };
  const choose = (index: number) => {
    const option = options[index];
    if (option && option.value !== value) onChange(option.value);
    close();
  };

  useLayoutEffect(() => {  // place the list under the button, or above it when the window has no room below
    if (!open || !button.current) return;
    const rect = button.current.getBoundingClientRect();
    const below = window.innerHeight - rect.bottom - GAP - 8;
    const above = rect.top - GAP - 8;
    const up = below < Math.min(LIST_MAX, 160) && above > below;
    const width = Math.min(Math.max(rect.width, listWidth), window.innerWidth - 16);
    setPlace({ left: Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)), width, maxHeight: Math.max(120, Math.min(LIST_MAX, up ? above : below)),
               ...(up ? { bottom: window.innerHeight - rect.top + GAP } : { top: rect.bottom + GAP }) });
  }, [open, listWidth]);
  useEffect(() => {  // keep the active option in view
    if (open) list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [open, active]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      const target = event.target as Node;
      if (!button.current?.contains(target) && !list.current?.contains(target)) close(false);
    };
    const away = (event: Event) => { if (!list.current?.contains(event.target as Node)) close(false); };
    document.addEventListener("mousedown", outside);
    window.addEventListener("resize", away);
    window.addEventListener("scroll", away, true);
    return () => {
      document.removeEventListener("mousedown", outside);
      window.removeEventListener("resize", away);
      window.removeEventListener("scroll", away, true);
    };
  }, [open, close]);

  const onKey = (event: KeyboardEvent) => {
    const last = options.length - 1;
    const move = (to: number) => { event.preventDefault(); if (open) setActive(Math.max(0, Math.min(last, to))); else show(Math.max(0, Math.min(last, to))); };
    switch (event.key) {
      case "ArrowDown": return move(open ? active + 1 : chosen >= 0 ? chosen : 0);
      case "ArrowUp": return move(open ? active - 1 : chosen >= 0 ? chosen : 0);
      case "Home": return open ? move(0) : undefined;
      case "End": return open ? move(last) : undefined;
      case "Enter": case " ":
        event.preventDefault();
        return open ? choose(active) : show();
      case "Escape":
        if (open) { event.preventDefault(); event.stopPropagation(); close(); }
        return;
      case "Tab":
        if (open) close(false);
        return;
      default:
        if (event.key.length === 1 && /\S/.test(event.key)) {  // a letter: the next option that starts with it
          const letter = event.key.toLocaleLowerCase("vi");
          const from = open ? active : chosen;
          for (let step = 1; step <= options.length; step++) {
            const index = (from + step + options.length) % options.length;
            if (options[index].label.toLocaleLowerCase("vi").startsWith(letter)) { move(index); break; }
          }
        }
    }
  };

  return (
    <div className={`bk-select ${className}`.trim()}>
      <button ref={button} type="button" role="combobox" className="bk-select-button" aria-label={label}
              aria-haspopup="listbox" aria-expanded={open} aria-controls={`${id}-list`} disabled={disabled}
              aria-activedescendant={open ? `${id}-${active}` : undefined}
              title={current?.label} onClick={() => (open ? close() : show())} onKeyDown={onKey}>
        <span className={`bk-select-value${current ? "" : " placeholder"}`}>{current?.label ?? placeholder}</span>
        {CHEVRON}
      </button>
      {open && (
        <ul ref={list} id={`${id}-list`} role="listbox" aria-label={label} className="bk-select-list" tabIndex={-1}
            style={place ? { left: place.left, width: place.width, top: place.top, bottom: place.bottom, maxHeight: place.maxHeight } : { visibility: "hidden" }}>
          {options.map((option, index) => (
            <li key={option.value} id={`${id}-${index}`} role="option" data-index={index}
                aria-selected={option.value === value} title={option.label}
                className={`bk-select-option${index === active ? " active" : ""}`}
                onMouseMove={() => setActive(index)} onMouseDown={event => event.preventDefault()} onClick={() => choose(index)}>
              <span className="bk-select-check">{option.value === value ? CHECK : null}</span>
              <span className="bk-select-text">{option.label}{option.hint && <small>{option.hint}</small>}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
