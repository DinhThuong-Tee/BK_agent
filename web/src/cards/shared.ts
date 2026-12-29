// What the approval cards share: the time left of a draft or a request, and Enter in a feedback box.
import { useEffect, useState, type KeyboardEvent } from "react";

const clock = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/** The time now, read again each second while ``active``. */
export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export function remaining(expiresAt: number, now: number): string {
  const seconds = Math.max(0, Math.round((expiresAt - now) / 1000));
  return seconds >= 60 ? `còn ${Math.ceil(seconds / 60)} phút` : `còn ${seconds} giây`;
}

/** "Hết hạn lúc 22:58 (còn 4 phút)". */
export const expiryLine = (expiresAt: number, now: number) => `Hết hạn lúc ${clock.format(expiresAt)} (${remaining(expiresAt, now)})`;

/** Enter sends the box, Shift+Enter breaks the line; a Vietnamese input method composing is not cut short. */
export const onEnter = (send: () => void) => (event: KeyboardEvent<HTMLTextAreaElement>) => {
  if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
  event.preventDefault();
  send();
};
