// Text size and density (2026-12-18), chosen in Cá nhân hóa → Hiển thị and in Ctrl+K: per browser, like the theme
// (theme.ts). Each sets an attribute on <html> (data-text, data-density) that bk-extras.css reads; index.html sets them
// before the first paint. The defaults set no attribute, so the page looks as it did.
import { store } from "./storage";

export type TextSize = "small" | "normal" | "large" | "larger";
export type Density = "comfortable" | "compact";
export const TEXT_KEY = "bk-text-size";
export const DENSITY_KEY = "bk-density";
export const TEXT_SIZES: { value: TextSize; label: string }[] = [
  { value: "small", label: "Nhỏ" }, { value: "normal", label: "Vừa" }, { value: "large", label: "Lớn" }, { value: "larger", label: "Rất lớn" },
];
export const DENSITIES: { value: Density; label: string; hint: string }[] = [
  { value: "comfortable", label: "Thoáng", hint: "Khoảng cách rộng, dễ đọc" },
  { value: "compact", label: "Gọn", hint: "Hiện được nhiều nội dung hơn" },
];

export function savedTextSize(): TextSize {
  const value = store.get(TEXT_KEY, "normal");
  return TEXT_SIZES.some(item => item.value === value) ? value as TextSize : "normal";
}

export function savedDensity(): Density {
  return store.get(DENSITY_KEY, "comfortable") === "compact" ? "compact" : "comfortable";
}

export function applyTextSize(size: TextSize, save = true): void {
  if (save) store.set(TEXT_KEY, size);
  if (size === "normal") delete document.documentElement.dataset.text;
  else document.documentElement.dataset.text = size;
}

export function applyDensity(density: Density, save = true): void {
  if (save) store.set(DENSITY_KEY, density);
  if (density === "comfortable") delete document.documentElement.dataset.density;
  else document.documentElement.dataset.density = density;
}
