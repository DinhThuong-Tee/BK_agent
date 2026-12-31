// The settings pages, in the groups the sidebar lists them in under «Cài đặt» (layout/Shell.tsx), and Ctrl+K opens them
// by ``label``. ``short`` is what the sidebar says where the page's name is too long or too bare.
import type { ReactNode } from "react";
import { Icons } from "./icons";

export type SettingsPath = "/settings/personal" | "/settings/models" | "/settings/files" | "/settings/school" | "/connections" | "/skills" | "/mcp" | "/settings/app";
type SettingsPage = { href: SettingsPath; label: string; short?: string; icon: ReactNode };

export const SETTINGS_GROUPS: { title: string; pages: SettingsPage[] }[] = [
  { title: "Cá nhân", pages: [{ href: "/settings/personal", label: "Cá nhân hóa", icon: Icons.person }] },
  { title: "Trợ lý AI", pages: [
    { href: "/settings/models", label: "Cài đặt model", short: "Model", icon: Icons.model },
    { href: "/skills", label: "Skills", icon: Icons.skills },
    { href: "/mcp", label: "MCP", short: "Nâng cao (MCP)", icon: Icons.mcp },
  ] },
  { title: "Dữ liệu và kết nối", pages: [
    { href: "/settings/school", label: "Văn bản mới", icon: Icons.download },
    { href: "/settings/files", label: "Tệp trên máy", icon: Icons.folder },
    { href: "/connections", label: "Trình kết nối", icon: Icons.connections },
  ] },
  { title: "Ứng dụng", pages: [{ href: "/settings/app", label: "Ứng dụng và dữ liệu", icon: Icons.app }] },
];

export const SETTINGS: SettingsPage[] = SETTINGS_GROUPS.flatMap(group => group.pages);
