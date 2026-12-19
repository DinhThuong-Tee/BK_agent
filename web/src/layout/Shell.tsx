// The shared page frame (owner 2026-12-16: a sidebar pinned on the left, replacing the avatar popup and the header of
// 2026-12-15). Top to bottom: the logo, new conversation, search (Ctrl+K), the pages (chat and projects, then the
// "Cài đặt" group), the page's own extra content (the chat page's conversation list), the theme choice, and at the
// bottom the student's avatar, name and status (a link to Cá nhân hóa). Under 860px the sidebar is an icon rail.
// Ctrl+K lists commands beside the conversations (layout/commands.tsx); the skills for its "Dùng skill …" commands are
// read from GET /v1/skills when it first opens on the chat page (``onInsert``).
import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../api/client";
import { buildCommands, type SkillEntry } from "./commands";
import { Icons } from "./icons";
import { Logo } from "./Logo";
import { SearchDialog } from "./SearchDialog";
import { SurfaceSwitch } from "./SurfaceSwitch";
import { NAME_KEY, openChat, store } from "./storage";
import { applyTheme, savedTheme, THEMES, type Theme } from "./theme";

export type NavPath = "/" | "/projects" | "/connections" | "/skills" | "/mcp" | "/settings/models" | "/settings/personal";

/** The pages of the sidebar: the first two are where the student works, the rest are settings (one column, two groups). */
const NAV: { href: NavPath; label: string; icon: ReactNode }[] = [
  { href: "/", label: "Trò chuyện", icon: Icons.chat },
  { href: "/projects", label: "Dự án", icon: Icons.projects },
  { href: "/connections", label: "Trình kết nối", icon: Icons.connections },
  { href: "/skills", label: "Skills", icon: Icons.skills },
  { href: "/mcp", label: "MCP", icon: Icons.mcp },
  { href: "/settings/models", label: "Cài đặt model", icon: Icons.model },
  { href: "/settings/personal", label: "Cá nhân hóa", icon: Icons.person },
];
/** Where the "Cài đặt" group starts in NAV. */
const SETTINGS_FROM = 2;
const THEME_ICON: Record<Theme, ReactNode> = { auto: Icons.auto, light: Icons.sun, dark: Icons.moon };

/** "SV", or the first letters of the last two words of the name set in Cá nhân hóa ("Đỗ Hoàng" → "ĐH"). */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean).slice(-2);
  return words.length ? words.map(word => Array.from(word)[0].toUpperCase()).join("") : "SV";
}

export function Shell({ active, className = "", status, sidebarExtra, onNewChat, onOpenChat, onDeletedChat, onInsert, projectId = null, surface, children }: {
  active: NavPath; className?: string; status?: ReactNode; children: ReactNode;
  /** In a project's chat, the search lists that project's conversations only (others belong to another chat). */
  projectId?: string | null;
  /** Extra content of the sidebar under the pages (the chat page's conversation list). */
  sidebarExtra?: ReactNode;
  /** The chat page switches conversations in place; other pages open the chat page. */
  onNewChat?: () => void;
  onOpenChat?: (sessionId: string) => void;
  /** A conversation was deleted from the search dialog. */
  onDeletedChat?: (sessionId: string) => void;
  /** The chat page: put text in the composer (Ctrl+K's /hoi and skill commands). */
  onInsert?: (text: string) => void;
  /** «Mở trên web» / «Mở trong app» at the top right (SurfaceSwitch.tsx): by default the plain button; the chat page
   *  gives its own (with the open conversation), or false when the button sits in its header instead. */
  surface?: ReactNode | false;
}) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [skills, setSkills] = useState<SkillEntry[] | null>(null);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const userName = store.get(NAME_KEY, "").trim();

  useEffect(() => applyTheme(theme, false), [theme]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const chooseTheme = (mode: Theme) => {
    applyTheme(mode, true);
    setTheme(mode);
  };
  const shownName = userName || "Sinh viên";

  useEffect(() => {  // once, the first time Ctrl+K opens where a skill can be put in the box
    if (!searchOpen || !onInsert || skills !== null) return;
    setSkills([]);
    api<{ skills?: (SkillEntry & { enabled?: boolean })[]; builtins?: (SkillEntry & { enabled?: boolean })[] }>("/v1/skills")
      .then(data => setSkills([...(data.builtins ?? []), ...(data.skills ?? [])].filter(item => item.enabled !== false)))
      .catch(() => { /* the other commands stay */ });
  }, [searchOpen, onInsert, skills]);
  const commands = useMemo(() => {
    const list = buildCommands({
      pages: NAV, newChat: () => (onNewChat ? onNewChat() : openChat(null)), chooseTheme, insert: onInsert, skills: skills ?? [],
    });
    // «Mở trên web» / «Mở trong app»: the page's own button when it shows one (SurfaceSwitch knows which side it is).
    const button = searchOpen ? document.querySelector<HTMLButtonElement>(".surface-switch:not(:disabled)") : null;
    if (button?.textContent) {
      list.splice(1, 0, { id: "surface", label: button.textContent.replace(/^Mở /u, "Mở trang này "), group: "Trang", icon: Icons.web,
        run: () => button.click(), keywords: "web app trinh duyet cua so chuyen" });
    }
    return list;
  }, [onNewChat, onInsert, skills, searchOpen]);  // chooseTheme only sets state and applies the theme

  return (
    <>
      <main className={["shell", className].filter(Boolean).join(" ")}>
        <aside id="app-menu" className="app-menu" aria-label="Menu ứng dụng">
          <a className="app-brand" href="/" title="BK-Agent · Trò chuyện"><Logo /><span>BK<b>Agent</b></span></a>
          <div className="app-menu-actions">
            {/* A real new conversation from every page (the old pages only linked to "/", which reopened the last chat). */}
            <button type="button" className="app-side-btn app-new-chat" title="Cuộc trò chuyện mới"
                    onClick={() => (onNewChat ? onNewChat() : openChat(null))}>
              {Icons.plus}<span>Cuộc trò chuyện mới</span>
            </button>
            <button type="button" className="app-side-btn" title="Tìm cuộc trò chuyện (Ctrl+K)" aria-label="Tìm cuộc trò chuyện (Ctrl+K)"
                    onClick={() => setSearchOpen(true)}>{Icons.search}<span>Tìm kiếm</span><kbd>Ctrl K</kbd></button>
          </div>
          <nav className="app-nav" aria-label="Điều hướng chính">
            {NAV.map((item, index) => <Fragment key={item.href}>
              {index === SETTINGS_FROM && <span className="app-menu-label">Cài đặt</span>}
              <a href={item.href} title={item.label} className={item.href === active ? "active" : undefined}
                 aria-current={item.href === active ? "page" : undefined} onClick={event => {
                   // Already on this page: no reload (it reloaded the chat, which flashed the home page before the
                   // history came back). A project's chat (?project_id=) still goes to the main chat.
                   if (window.location.pathname === item.href && !window.location.search) event.preventDefault();
                 }}>
                {item.icon}<span>{item.label}</span>
              </a>
            </Fragment>)}
          </nav>
          {sidebarExtra && <div className="app-menu-extra">{sidebarExtra}</div>}
          <div className="app-menu-theme" role="group" aria-label="Giao diện">
            <span className="app-menu-label">Giao diện</span>
            <div className="theme-options">
              {THEMES.map(item => (
                <button key={item.mode} type="button" aria-pressed={item.mode === theme} title={item.label}
                        data-mode={item.mode} onClick={() => chooseTheme(item.mode)}>
                  {THEME_ICON[item.mode]}<span>{item.label}</span>
                </button>
              ))}
            </div>
          </div>
          <a className="app-menu-account" href="/settings/personal" title={`${shownName} · Cá nhân hóa`}>
            <span className="app-avatar" aria-hidden="true">{initials(userName)}</span>
            <span className="app-menu-who">
              <strong>{shownName}</strong>
              <span className="app-menu-status">{status ?? "Ứng dụng cá nhân · Lưu trên máy"}</span>
            </span>
          </a>
        </aside>
        {children}
        {/* After the page (absolute, top right): the page stays right after the menu, Tab reaches it last. */}
        {surface !== false && <div className="surface-corner">{surface ?? <SurfaceSwitch />}</div>}
      </main>
      <SearchDialog open={searchOpen} projectId={projectId} commands={commands} onClose={() => setSearchOpen(false)}
                    onOpen={id => { setSearchOpen(false); (onOpenChat ?? openChat)(id); }} onDeleted={onDeletedChat} />
    </>
  );
}
