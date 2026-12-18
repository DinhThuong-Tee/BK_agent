// A status line moves while its work runs (owner, 2026-12-16): "Đang …" text ending in "…" gets the `.shimmer` class (styles.css),
// a finished or failed message ("Đã lưu.", an error) stays still.

/** True for a line that says work is still running: "Đang tải…", "Đang gửi…". */
export function isBusyText(text: string | null | undefined): boolean {
  // Ends with "…": "Đang bật" (a model's switch) and "Đang kết nối · 12 đoạn" (health) are states, not running work.
  return !!text && /^Đang\s.*…$/su.test(text.trim());
}

/** `base` plus "shimmer" while `text` says work is running. */
export function busyClass(base: string, text: string | null | undefined): string {
  return isBusyText(text) ? `${base} shimmer` : base;
}
