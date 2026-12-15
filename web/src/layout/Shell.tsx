// The shared page frame (owner 2026-12-15: no sidebar): a thin header with the logo, new conversation, search
// (Ctrl+K) and the student's avatar. The avatar opens a popup menu with the account and status, the pages (chat and
// projects, then the settings pages), the page's own extra content (the chat page's conversation list) and the theme
// choice. The menu is a non-modal popup:
// it closes on Esc (focus back to the avatar), on a click outside it, and after a link or conversation is picked.
// A settings page (the "Cài đặt" group) also gets a left column listing the settings pages (owner 2026-12-15).
import { Fragment, useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { Icons } from "./icons";
import { Logo } from "./Logo";
import { SearchDialog } from "./SearchDialog";
import { NAME_KEY, openChat, store } from "./storage";
import { applyTheme, savedTheme, THEMES, type Theme } from "./theme";

export type NavPath = "/" | "/projects" | "/connections" | "/skills" | "/mcp" | "/settings/models" | "/settings/personal";

/** The pages of the menu: the first two are where the student works, the rest are settings (one column, two groups). */
const NAV: { href: NavPath; label: string; icon: ReactNode }[] = [
  { href: "/", label: "Trò chuyện", icon: Icons.chat },
  { href: "/projects", label: "Dự án", icon: Icons.projects },
  { href: "/connections", label: "Trình kết nối", icon: Icons.connections },
  { href: "/skills", label: "Skills", icon: Icons.skills },
  { href: "/mcp", label: "MCP", icon: Icons.mcp },
  { href: "/settings/models", label: "Cài đặt model", icon: Icons.model },
  { href: "/settings/personal", label: "Cá nhân hóa", icon: Icons.person },
];
/** Where the "Cài đặt" group starts in NAV: those pages also get the left settings column. */
const SETTINGS_FROM = 2;
const SETTINGS = NAV.slice(SETTINGS_FROM);
const THEME_ICON: Record<Theme, ReactNode> = { auto: Icons.auto, light: Icons.sun, dark: Icons.moon };

/** "SV", or the first letters of the last two words of the name set in Cá nhân hóa ("Đỗ Hoàng" → "ĐH"). */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean).slice(-2);
  return words.length ? words.map(word => Array.from(word)[0].toUpperCase()).join("") : "SV";
}

export function Shell({ active, className = "", status, sidebarExtra, onNewChat, onOpenChat, onDeletedChat, projectId = null, children }: {
  active: NavPath; className?: string; status?: ReactNode; children: ReactNode;
  /** In a project's chat, the search lists that project's conversations only (others belong to another chat). */
  projectId?: string | null;
  /** Extra content of the avatar menu under the pages (the chat page's conversation list). */
  sidebarExtra?: ReactNode;
  /** The chat page switches conversations in place; other pages open the chat page. */
  onNewChat?: () => void;
  onOpenChat?: (sessionId: string) => void;
  /** A conversation was deleted from the search dialog. */
  onDeletedChat?: (sessionId: string) => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const userName = store.get(NAME_KEY, "").trim();
  const menu = useRef<HTMLElement>(null);
  const avatar = useRef<HTMLButtonElement>(null);

  const closeMenu = useCallback((refocus: boolean) => {
    setMenuOpen(false);
    if (refocus) window.setTimeout(() => avatar.current?.focus());
  }, []);
  const openMenu = () => {
    setMenuOpen(true);
    // after the render that lifts `inert`: focus the menu itself (no ring on a link the student did not pick); Tab goes on
    window.setTimeout(() => menu.current?.focus());
  };

  useEffect(() => { menu.current?.toggleAttribute("inert", !menuOpen); }, [menuOpen]);  // React 18 has no typed `inert`
  useEffect(() => applyTheme(theme, false), [theme]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setMenuOpen(false);
        setSearchOpen(true);
      }
      if (event.key === "Escape" && menuOpen && !document.querySelector("dialog[open]")) {
        event.preventDefault();  // the chat page's Esc (Dừng) leaves a handled Esc alone
        closeMenu(true);
      }
    };
    // composedPath() is taken at dispatch: a button the click replaced (Xem tất cả → Thu gọn) still counts as inside.
    const onClick = (event: MouseEvent) => {
      if (!menuOpen) return;
      const path = event.composedPath();
      if (!path.includes(menu.current as EventTarget) && !path.includes(avatar.current as EventTarget)) closeMenu(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("click", onClick);
    };
  }, [menuOpen, closeMenu]);

  const chooseTheme = (mode: Theme) => {
    applyTheme(mode, true);
    setTheme(mode);
  };
  // A link or a conversation picked in the menu closes it; other buttons (delete, Xem tất cả, theme) keep it open.
  const closeOnPick = (event: ReactMouseEvent) => {
    if ((event.target as Element).closest?.("a, .conversation-item")) setMenuOpen(false);
  };
  const shownName = userName || "Sinh viên";

  return (
    <>
      <main className={["shell", className, menuOpen ? "menu-open" : ""].filter(Boolean).join(" ")}>
        <header className="app-header">
          <a className="app-brand" href="/" title="BK-Agent · Trò chuyện"><Logo /><span>BK<b>Agent</b></span></a>
          <div className="app-header-actions">
            {/* A real new conversation from every page (the old pages only linked to "/", which reopened the last chat). */}
            <button type="button" className="app-header-btn app-new-chat" title="Cuộc trò chuyện mới"
                    onClick={() => { setMenuOpen(false); (onNewChat ? onNewChat() : openChat(null)); }}>
              {Icons.plus}<span>Cuộc trò chuyện mới</span>
            </button>
            <button type="button" className="app-header-btn icon" title="Tìm cuộc trò chuyện (Ctrl+K)" aria-label="Tìm cuộc trò chuyện (Ctrl+K)"
                    onClick={() => { setMenuOpen(false); setSearchOpen(true); }}>{Icons.search}</button>
            <button ref={avatar} type="button" className="app-avatar" aria-haspopup="true" aria-expanded={menuOpen}
                    aria-controls="app-menu" aria-label={`${shownName} · Mở menu`} title={`${shownName} · Menu`}
                    onClick={() => (menuOpen ? closeMenu(false) : openMenu())}>
              {initials(userName)}
            </button>
          </div>
        </header>
        <aside id="app-menu" ref={menu} className="app-menu" aria-label="Menu ứng dụng" tabIndex={-1} onClick={closeOnPick}>
          <div className="app-menu-account">
            <span className="app-menu-avatar" aria-hidden="true">{initials(userName)}</span>
            <div>
              <strong>{shownName}</strong>
              <span className="app-menu-status">{status ?? "Ứng dụng cá nhân · Lưu trên máy"}</span>
            </div>
          </div>
          <nav className="app-nav" aria-label="Điều hướng chính">
            {NAV.map((item, index) => <Fragment key={item.href}>
              {index === SETTINGS_FROM && <span className="app-menu-label">Cài đặt</span>}
              <a href={item.href} className={item.href === active ? "active" : undefined}
                 aria-current={item.href === active ? "page" : undefined}>
                {item.icon}<span>{item.label}</span>
              </a>
            </Fragment>)}
          </nav>
          {sidebarExtra && <div className="app-menu-extra">{sidebarExtra}</div>}
          <div className="app-menu-theme" role="group" aria-label="Giao diện">
            <span className="app-menu-label">Giao diện</span>
            <div className="theme-options">
              {THEMES.map(item => (
                <button key={item.mode} type="button" aria-pressed={item.mode === theme}
                        data-mode={item.mode} onClick={() => chooseTheme(item.mode)}>
                  {THEME_ICON[item.mode]}<span>{item.label}</span>
                </button>
              ))}
            </div>
          </div>
        </aside>
        {SETTINGS.some(item => item.href === active) ? (
          <div className="settings-layout">
            <nav className="settings-nav" aria-label="Cài đặt">
              <span className="settings-nav-label">Cài đặt</span>
              {SETTINGS.map(item => (
                <a key={item.href} href={item.href} className={item.href === active ? "active" : undefined}
                   aria-current={item.href === active ? "page" : undefined}>
                  {item.icon}<span>{item.label}</span>
                </a>
              ))}
            </nav>
            {children}
          </div>
        ) : children}
      </main>
      <SearchDialog open={searchOpen} projectId={projectId} onClose={() => setSearchOpen(false)}
                    onOpen={id => { setSearchOpen(false); (onOpenChat ?? openChat)(id); }} onDeleted={onDeletedChat} />
    </>
  );
}
