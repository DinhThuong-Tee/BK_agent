import { store } from "./storage";

export type Theme = "auto" | "light" | "dark";
export const THEME_KEY = "bk-theme";
export const THEMES: { mode: Theme; label: string }[] = [
  { mode: "auto", label: "Tự động" },
  { mode: "light", label: "Sáng" },
  { mode: "dark", label: "Tối" },
];

export function savedTheme(): Theme {
  const value = store.get(THEME_KEY, "auto");
  return value === "light" || value === "dark" ? value : "auto";
}

export function applyTheme(mode: Theme, save = true): void {
  if (save) store.set(THEME_KEY, mode);
  if (mode === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = mode;
}
