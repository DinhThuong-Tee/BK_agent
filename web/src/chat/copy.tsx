// Copying to the clipboard with a short answer on the button itself (the answer's and each code block's copy button).
import { useEffect, useRef, useState } from "react";

export const COPY_ICONS = {
  copy: <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" aria-hidden="true"><rect x="6.5" y="6.5" width="10" height="10" rx="2" /><path d="M13.5 6.5V5A1.5 1.5 0 0 0 12 3.5H5A1.5 1.5 0 0 0 3.5 5v7A1.5 1.5 0 0 0 5 13.5h1.5" /></svg>,
  done: <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4.5 10.5 3.5 3.5 7.5-8" /></svg>,
};

/** [the button's label now, copied just now, copy()]. */
export function useCopy(text: string, idle: string): [string, boolean, () => Promise<void>] {
  const [state, setState] = useState<"" | "done" | "blocked">("");
  const timer = useRef<number>();
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setState("done"); } catch { setState("blocked"); }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState(""), 1600);
  };
  return [state === "done" ? "Đã sao chép" : state === "blocked" ? "Trình duyệt chặn sao chép" : idle, state === "done", copy];
}
