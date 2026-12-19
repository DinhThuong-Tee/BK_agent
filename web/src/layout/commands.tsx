// The commands of Ctrl+K (2026-12-18): beside the conversations, the search dialog runs app actions: a new
// conversation, open a page, theme, text size, density and motion, and on the chat page put a request in the box (/hoi, a
// skill by name). A command only does what a click elsewhere in the app does: nothing is sent, saved on the server or
// approved from here (a skill command fills the box; the student still presses Gửi). Typing ">" first lists only
// commands.
import type { ReactNode } from "react";
import { applyDensity, applyMotion, applyTextSize, DENSITIES, MOTIONS, TEXT_SIZES } from "./display";
import { Icons } from "./icons";
import { go } from "./navigate";
import { THEMES, type Theme } from "./theme";

export type Command = {
  id: string; label: string; icon: ReactNode; run: () => void;
  /** A short second line ("Trang", "Giao diện"). */
  group: string;
  /** More words the search matches (without accents too). */
  keywords?: string;
};
export type SkillEntry = { id: string; name: string; description?: string };

const THEME_ICON: Record<Theme, ReactNode> = { auto: Icons.auto, light: Icons.sun, dark: Icons.moon };
const TEXT_ICON = Icons.text;
const DENSITY_ICON = Icons.density;
const MOTION_ICON = Icons.motion;

/** Lowercase, without Vietnamese accents: "Giao diện tối" and "giao dien toi" match each other. */
export function fold(text: string): string {
  return text.toLocaleLowerCase("vi").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
}

export function matchCommand(command: Command, query: string): boolean {
  const needle = fold(query.trim());
  if (!needle) return true;
  const hay = fold(`${command.label} ${command.group} ${command.keywords ?? ""}`);
  return needle.split(/\s+/).every(word => hay.includes(word));
}

export function buildCommands({ pages, newChat, chooseTheme, insert, skills }: {
  pages: { href: string; label: string; icon: ReactNode }[];
  newChat: () => void;
  chooseTheme: (theme: Theme) => void;
  /** On the chat page: put text in the composer (not sent). Elsewhere absent, and the box commands are left out. */
  insert?: (text: string) => void;
  skills: SkillEntry[];
}): Command[] {
  return [
    { id: "new-chat", label: "Cuộc trò chuyện mới", group: "Trò chuyện", icon: Icons.plus, run: newChat, keywords: "chat moi tao" },
    ...(insert ? [{
      id: "ask-rules", label: "Hỏi theo quy chế (/hoi)", group: "Trò chuyện", icon: Icons.chat,
      run: () => insert("/hoi "), keywords: "quy che hoi dap nguon",
    }] : []),
    ...pages.map(page => ({ id: `page:${page.href}`, label: `Mở ${page.label}`, group: "Trang", icon: page.icon, run: () => go(page.href) })),
    ...THEMES.map(item => ({
      id: `theme:${item.mode}`, label: `Giao diện: ${item.label}`, group: "Hiển thị", icon: THEME_ICON[item.mode],
      run: () => chooseTheme(item.mode), keywords: item.mode === "dark" ? "toi dark" : item.mode === "light" ? "sang light" : "auto he thong",
    })),
    ...TEXT_SIZES.map(item => ({
      id: `text:${item.value}`, label: `Cỡ chữ: ${item.label}`, group: "Hiển thị", icon: TEXT_ICON,
      run: () => applyTextSize(item.value), keywords: "co chu font zoom",
    })),
    ...DENSITIES.map(item => ({
      id: `density:${item.value}`, label: `Độ dày đặc: ${item.label}`, group: "Hiển thị", icon: DENSITY_ICON,
      run: () => applyDensity(item.value), keywords: "gon thoang mat do",
    })),
    ...MOTIONS.map(item => ({
      id: `motion:${item.value}`, label: `Hiệu ứng chuyển động: ${item.label}`, group: "Hiển thị", icon: MOTION_ICON,
      run: () => applyMotion(item.value), keywords: "animation hieu ung chuyen dong",
    })),
    ...(insert ? skills.map(skill => ({
      id: `skill:${skill.id}`, label: `Dùng skill ${skill.name}`, group: "Skill", icon: Icons.skills,
      run: () => insert(`Dùng skill ${skill.name}: `), keywords: `${skill.id} ${skill.description ?? ""}`,
    })) : []),
  ];
}
