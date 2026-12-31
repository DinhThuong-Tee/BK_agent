// The shared page frame (owner 2026-12-16: a sidebar pinned on the left, replacing the avatar popup and the header of
// 2026-12-15). Top to bottom: the logo, new conversation, search (Ctrl+K), the pages (chat, projects and «Cài đặt»,
// whose pages unfold under it while one of them is open: settings.tsx), the page's own extra content (the chat page's conversation list), the theme choice, and at the
// bottom the student's avatar, name and status (a link to Cá nhân hóa). Under 860px the sidebar is an icon rail, whose
// list button opens that extra content as a drawer beside it.
// Ctrl+K lists commands beside the conversations (layout/commands.tsx); the skills for its "Dùng skill …" commands are
// read from GET /v1/skills when it first opens on the chat page (``onInsert``).
import { useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { useAbout } from "../api/about";
import { api } from "../api/client";
import { buildCommands, type SkillEntry } from "./commands";
import { Icons } from "./icons";
import { Logo } from "./Logo";
import { withViewTransition } from "./motion";
import { SearchDialog } from "./SearchDialog";
import { SETTINGS, SETTINGS_GROUPS, type SettingsPath } from "./settings";
import { NAME_KEY, openChat, store } from "./storage";
import { applyTheme, savedTheme, THEMES, type Theme } from "./theme";

export type NavPath = "/" | "/projects" | SettingsPath;

/** The sidebar: where the student works, then «Cài đặt», whose pages (settings.tsx) are listed under it on any of them. */
const NAV: { href: NavPath; label: string; icon: ReactNode }[] = [
  { href: "/", label: "Trò chuyện", icon: Icons.chat },
  { href: "/projects", label: "Dự án", icon: Icons.projects },
  { href: "/settings/personal", label: "Cài đặt", icon: Icons.settings },
];
/** Ctrl+K opens every page by its own name. */
const PAGES = [...NAV.slice(0, 2), ...SETTINGS];
const isSettings = (path: NavPath) => SETTINGS.some(item => item.href === path);
const THEME_ICON: Record<Theme, ReactNode> = { auto: Icons.auto, light: Icons.sun, dark: Icons.moon };

/** Focus what follows the sidebar. */
function skipMenu() {
  const page = document.querySelector<HTMLElement>(".shell-main > *");  // .shell-main has no box of its own to focus
  if (!page) return;
  page.tabIndex = -1;
  page.focus();
}

/** "SV", or the first letters of the last two words of the name set in Cá nhân hóa ("Đỗ Hoàng" → "ĐH"). */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean).slice(-2);
  return words.length ? words.map(word => Array.from(word)[0].toUpperCase()).join("") : "SV";
}

export function Shell({ active, className = "", status, sidebarExtra, onNewChat, onOpenChat, onDeletedChat, onInsert, projectId = null, skip, children }: {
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
  /** The link Tab reaches first, over the sidebar (seen only while focused): by default it goes to the page itself. */
  skip?: { label: string; run: () => void };
}) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [skills, setSkills] = useState<SkillEntry[] | null>(null);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const userName = store.get(NAME_KEY, "").trim();
  const update = useAbout()?.update;
  // Already on this page: no reload (it reloaded the chat, which flashed the home page before the history came back). A
  // project's chat (?project_id=) still goes to the main chat.
  const stay = (href: string) => (event: ReactMouseEvent) => {
    if (window.location.pathname === href && !window.location.search) event.preventDefault();
  };
  const [drawer, setDrawer] = useState(false);  // the rail's list (under 860px; wider, the list is always there)
  const drawerButton = useRef<HTMLButtonElement>(null);
  const extra = useRef<HTMLDivElement>(null);
  const subnav = useRef<HTMLDivElement>(null);

  // In a low window the list under «Cài đặt» scrolls: the page that is open is brought into view.
  useEffect(() => { subnav.current?.querySelector('[aria-current="page"]')?.scrollIntoView?.({ block: "nearest" }); }, [active]);

  useEffect(() => {
    if (!drawer) return;
    (extra.current?.querySelector<HTMLElement>('[aria-current="true"]') ?? extra.current?.querySelector<HTMLElement>("button"))?.focus();
    const outside = (event: MouseEvent) => {  // the questions its rows ask (đổi tên, xóa) are dialogs over the page
      const target = event.target as Element;
      if (!extra.current?.contains(target) && !drawerButton.current?.contains(target) && target.isConnected && !target.closest("dialog, .bk-toasts")) setDrawer(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      event.preventDefault();  // handled: it does not also stop the running turn
      setDrawer(false);
      drawerButton.current?.focus();
    };
    document.addEventListener("click", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("click", outside); document.removeEventListener("keydown", escape); };
  }, [drawer]);
  const onExtraClick = (event: ReactMouseEvent) => { if ((event.target as Element).closest(".conversation-item")) setDrawer(false); };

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

  // The page cross-fades to the new colours (motion.ts; at once when the motion is off).
  const chooseTheme = (mode: Theme) => withViewTransition(() => {
    applyTheme(mode, true);
    setTheme(mode);
  }, "theme");
  const shownName = userName || "Sinh viên";

  useEffect(() => {  // once, the first time Ctrl+K opens where a skill can be put in the box
    if (!searchOpen || !onInsert || skills !== null) return;
    setSkills([]);
    api<{ skills?: (SkillEntry & { enabled?: boolean })[]; builtins?: (SkillEntry & { enabled?: boolean })[] }>("/v1/skills")
      .then(data => setSkills([...(data.builtins ?? []), ...(data.skills ?? [])].filter(item => item.enabled !== false)))
      .catch(() => { /* the other commands stay */ });
  }, [searchOpen, onInsert, skills]);
  const commands = useMemo(() => {
    return buildCommands({
      pages: PAGES, newChat: () => (onNewChat ? onNewChat() : openChat(null)), chooseTheme, insert: onInsert, skills: skills ?? [],
    });
  }, [onNewChat, onInsert, skills]);  // chooseTheme only sets state and applies the theme

  return (
    <>
      <button type="button" className="skip-link" onClick={skip?.run ?? skipMenu}>{skip?.label ?? "Bỏ qua menu"}</button>
      <div className={["shell", className].filter(Boolean).join(" ")}>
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
            {sidebarExtra && (
              <button ref={drawerButton} type="button" className={`app-side-btn app-drawer-btn${drawer ? " is-open" : ""}`} title="Các cuộc trò chuyện" aria-label="Các cuộc trò chuyện"
                      aria-expanded={drawer} aria-controls="app-menu-extra" onClick={() => setDrawer(value => !value)}>{Icons.panel}</button>
            )}
          </div>
          <nav className={`app-nav${isSettings(active) ? " has-sub" : ""}`} aria-label="Điều hướng chính">
            {NAV.map(item => {
              const settings = item.href === "/settings/personal";
              const current = settings ? isSettings(active) : item.href === active;
              return <a key={item.href} href={item.href} title={item.label} className={current ? "active" : undefined}
                 aria-current={current ? (settings ? "true" : "page") : undefined} onClick={stay(item.href)}>
                {item.icon}<span>{item.label}</span>
              </a>;
            })}
            {isSettings(active) && (
              <div ref={subnav} className="app-subnav" role="group" aria-label="Các trang cài đặt">
                {SETTINGS_GROUPS.map(group => (
                  <div key={group.title} role="group" aria-label={group.title}>
                    <span className="app-subnav-title" aria-hidden="true">{group.title}</span>
                    {group.pages.map(page => (
                      <a key={page.href} href={page.href} title={page.short ?? page.label} className={page.href === active ? "active" : undefined}
                         aria-current={page.href === active ? "page" : undefined} onClick={stay(page.href)}>
                        {page.icon}<span>{page.short ?? page.label}</span>
                      </a>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </nav>
          {sidebarExtra && <div id="app-menu-extra" ref={extra} className={`app-menu-extra${drawer ? " is-open" : ""}`} onClick={onExtraClick}>{sidebarExtra}</div>}
          {update && <a className="app-side-btn app-update" href="/settings/app" title={`Có bản ${update}`}>{Icons.download}<span>Có bản {update}</span></a>}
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
        <main className="shell-main">{children}</main>
      </div>
      <SearchDialog open={searchOpen} projectId={projectId} commands={commands} onClose={() => setSearchOpen(false)}
                    onOpen={id => { setSearchOpen(false); (onOpenChat ?? openChat)(id); }} onDeleted={onDeletedChat} />
    </>
  );
}
