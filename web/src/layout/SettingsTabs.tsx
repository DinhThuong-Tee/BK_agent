// The settings pages as tabs at the top of each of them; the sidebar has one «Cài đặt» entry (layout/Shell.tsx).
// They are links (each page has its own address), so this is a nav, not an ARIA tablist.
import type { ReactNode } from "react";
import { Icons } from "./icons";

export type SettingsPath = "/settings/personal" | "/settings/models" | "/settings/files" | "/settings/school" | "/connections" | "/skills" | "/mcp" | "/settings/app";

/** ``label`` is the page's name (also in Ctrl+K), ``tab`` a shorter or clearer one for the tab. */
export const SETTINGS: { href: SettingsPath; label: string; tab?: string; icon: ReactNode }[] = [
  { href: "/settings/personal", label: "Cá nhân hóa", icon: Icons.person },
  { href: "/settings/models", label: "Cài đặt model", tab: "Model", icon: Icons.model },
  { href: "/settings/files", label: "Tệp trên máy", icon: Icons.folder },
  { href: "/settings/school", label: "Văn bản mới", icon: Icons.download },
  { href: "/connections", label: "Trình kết nối", icon: Icons.connections },
  { href: "/skills", label: "Skills", icon: Icons.skills },
  { href: "/mcp", label: "MCP", tab: "Nâng cao (MCP)", icon: Icons.mcp },
  { href: "/settings/app", label: "Ứng dụng và dữ liệu", tab: "Ứng dụng", icon: Icons.app },
];

export function SettingsTabs({ active }: { active: SettingsPath }) {
  return (
    <nav className="settings-tabs" aria-label="Các trang cài đặt">
      {SETTINGS.map(item => (
        <a key={item.href} href={item.href} className={item.href === active ? "active" : undefined}
           aria-current={item.href === active ? "page" : undefined}
           onClick={event => { if (window.location.pathname === item.href) event.preventDefault(); }}>
          {item.icon}<span>{item.tab ?? item.label}</span>
        </a>
      ))}
    </nav>
  );
}
