// The shared page frame: sidebar (collapsible icon rail on desktop, drawer on narrow screens), conversation search
// (Ctrl+K) and the account menu with the theme switch. Ported from the old layout.js with the same markup and
// class names, which styles/styles.css styles.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Icons } from "./icons";
import { SearchDialog } from "./SearchDialog";
import { NAME_KEY, openChat, store } from "./storage";
import { applyTheme, savedTheme, THEMES, type Theme } from "./theme";

export type NavPath = "/" | "/projects" | "/connections" | "/skills" | "/mcp" | "/settings/models" | "/settings/personal";

const NAV: { href: NavPath; label: string; icon: ReactNode }[] = [
  { href: "/", label: "Trò chuyện", icon: Icons.chat },
  { href: "/projects", label: "Dự án", icon: Icons.projects },
  { href: "/connections", label: "Trình kết nối", icon: Icons.connections },
  { href: "/skills", label: "Skills", icon: Icons.skills },
  { href: "/mcp", label: "MCP", icon: Icons.mcp },
  { href: "/settings/models", label: "Cài đặt model", icon: Icons.model },
];
const THEME_ICON: Record<Theme, ReactNode> = { auto: Icons.auto, light: Icons.sun, dark: Icons.moon };
const COLLAPSED_KEY = "bk-sidebar-collapsed";

/** "SV", or the first letters of the last two words of the name set in Cá nhân hóa ("Đỗ Hoàng" → "ĐH"). */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean).slice(-2);
  return words.length ? words.map(word => Array.from(word)[0].toUpperCase()).join("") : "SV";
}
const NARROW = "(max-width: 860px)";

function useNarrow(): boolean {
  // One MediaQueryList for the component's life: a new one per render re-attached the listener every time.
  const query = useMemo(() => (typeof window.matchMedia === "function" ? window.matchMedia(NARROW) : null), []);
  const [narrow, setNarrow] = useState(query?.matches ?? false);
  useEffect(() => {
    if (!query) return;
    const update = () => setNarrow(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, [query]);
  return narrow;
}

export function Shell({ active, className = "", status, sidebarExtra, onNewChat, onOpenChat, onDeletedChat, projectId = null, children }: {
  active: NavPath; className?: string; status?: ReactNode; children: ReactNode;
  /** In a project's chat, the search lists that project's conversations only (others belong to another chat). */
  projectId?: string | null;
  /** Extra sidebar content under the navigation (the chat page's conversation list). */
  sidebarExtra?: ReactNode;
  /** The chat page switches conversations in place; other pages open the chat page. */
  onNewChat?: () => void;
  onOpenChat?: (sessionId: string) => void;
  /** A conversation was deleted from the search dialog. */
  onDeletedChat?: (sessionId: string) => void;
}) {
  const narrow = useNarrow();
  const [collapsed, setCollapsed] = useState(() => store.get(COLLAPSED_KEY, "0") === "1");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const userName = store.get(NAME_KEY, "").trim();
  const sidebar = useRef<HTMLElement>(null);
  const frame = useRef<HTMLElement>(null);
  const insideToggle = useRef<HTMLButtonElement>(null);
  const floatingToggle = useRef<HTMLButtonElement>(null);
  const open = narrow ? drawerOpen : !collapsed;

  const setOpen = useCallback((value: boolean) => {
    if (narrow) {
      setDrawerOpen(value);
      // drawer: keep focus inside it; after the render that lifts `inert` from where the focus goes
      window.setTimeout(() => (value ? insideToggle : floatingToggle).current?.focus());
    } else {
      setCollapsed(!value);
      store.set(COLLAPSED_KEY, value ? "0" : "1");
    }
  }, [narrow]);

  useEffect(() => setDrawerOpen(false), [narrow]);
  useEffect(() => {  // React 18 has no typed `inert` prop
    sidebar.current?.toggleAttribute("inert", narrow && !open);
    // The open drawer is modal: the page behind it (everything in <main> but the sidebar) cannot take focus.
    for (const node of Array.from(frame.current?.children ?? [])) {
      if (node !== sidebar.current) node.toggleAttribute("inert", narrow && open);
    }
  }, [narrow, open]);
  useEffect(() => applyTheme(theme, false), [theme]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (narrow) setDrawerOpen(false);
        setSearchOpen(true);
      }
      if (event.key !== "Escape") return;
      if (accountOpen) setAccountOpen(false);
      else if (narrow && drawerOpen) setOpen(false);
    };
    const onClick = (event: MouseEvent) => {
      if (!(event.target as Element | null)?.closest?.(".sidebar-account")) setAccountOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("click", onClick);
    };
  }, [accountOpen, drawerOpen, narrow, setOpen]);

  const chooseTheme = (mode: Theme) => {
    applyTheme(mode, true);
    setTheme(mode);
  };
  const themeLabel = THEMES.find(item => item.mode === theme)?.label ?? "Tự động";
  const classes = ["shell", className, !narrow && collapsed ? "sidebar-collapsed" : "", narrow && drawerOpen ? "sidebar-open" : ""];

  return (
    <>
      <main ref={frame} className={classes.filter(Boolean).join(" ")}>
        <aside className="sidebar" id="app-sidebar" ref={sidebar}>
          <div className="sidebar-head">
            <button ref={insideToggle} type="button" className="sidebar-toggle sidebar-toggle-inside"
                    aria-label="Thu gọn / mở thanh bên" title="Thu gọn / mở thanh bên" aria-controls="app-sidebar"
                    aria-expanded={open} onClick={() => setOpen(narrow ? false : collapsed)}>{Icons.panel}</button>
            <a className="brand" href="/"><span>BK</span> BK-Copilot</a>
          </div>
          {/* A real new conversation from every page (the old pages only linked to "/", which reopened the last chat). */}
          <button type="button" className="new-chat" title="Cuộc trò chuyện mới" onClick={() => (onNewChat ? onNewChat() : openChat(null))}>
            {Icons.plus}<span className="nav-label">Cuộc trò chuyện mới</span>
          </button>
          <button type="button" className="nav-item search-open" title="Tìm cuộc trò chuyện (Ctrl+K)"
                  onClick={() => { if (narrow) setDrawerOpen(false); setSearchOpen(true); }}>
            {Icons.search}<span className="nav-label">Tìm kiếm</span>
          </button>
          <nav className="main-nav" aria-label="Điều hướng chính">
            {NAV.map(item => (
              <a key={item.href} href={item.href} title={item.label} className={item.href === active ? "active" : undefined}
                 aria-current={item.href === active ? "page" : undefined}>
                {item.icon}<span className="nav-label">{item.label}</span>
              </a>
            ))}
          </nav>
          {sidebarExtra}
          <div className="sidebar-account">
            <button type="button" className="account-chip" aria-expanded={accountOpen}
                    aria-controls="account-menu" onClick={() => setAccountOpen(value => !value)}>
              <span className="account-avatar" aria-hidden="true">{initials(userName)}</span>
              <span className="account-name nav-label">{userName || "Sinh viên"} <span>· HUST</span></span>
              <span className="account-chevron" aria-hidden="true">{Icons.chevron}</span>
            </button>
            <button type="button" className="theme-quick" title={`Giao diện: ${themeLabel} (bấm để đổi)`}
                    aria-label={`Giao diện: ${themeLabel} (bấm để đổi)`}
                    onClick={() => chooseTheme(THEMES[(THEMES.findIndex(item => item.mode === theme) + 1) % THEMES.length].mode)}>
              {THEME_ICON[theme]}
            </button>
            <div id="account-menu" className="account-menu" role="group" aria-label="Tài khoản và giao diện" hidden={!accountOpen}>
              <div className="account-status">{status ?? "Ứng dụng cá nhân · Lưu trên máy"}</div>
              <div className="account-group" role="group" aria-label="Giao diện">
                <span className="account-label">Giao diện</span>
                <div className="theme-options">
                  {THEMES.map(item => (
                    <button key={item.mode} type="button" aria-pressed={item.mode === theme}
                            data-mode={item.mode} onClick={() => chooseTheme(item.mode)}>
                      {THEME_ICON[item.mode]}<span>{item.label}</span>
                    </button>
                  ))}
                </div>
              </div>
              <a href="/settings/personal">{Icons.person}<span>Cá nhân hóa</span></a>
              <a href="/connections">{Icons.connections}<span>Trình kết nối</span></a>
              <a href="/skills">{Icons.skills}<span>Skills</span></a>
              <a href="/mcp">{Icons.mcp}<span>MCP</span></a>
              <a href="/settings/models">{Icons.model}<span>Cài đặt model</span></a>
            </div>
          </div>
        </aside>
        <button ref={floatingToggle} type="button" className="sidebar-toggle sidebar-toggle-floating"
                aria-label="Mở thanh bên" title="Mở thanh bên" aria-controls="app-sidebar" aria-expanded={open}
                onClick={() => setOpen(true)}>{Icons.panel}</button>
        {children}
      </main>
      <div className="sidebar-backdrop" hidden={!(narrow && drawerOpen)} onClick={() => setOpen(false)} />
      <SearchDialog open={searchOpen} projectId={projectId} onClose={() => setSearchOpen(false)}
                    onOpen={id => { setSearchOpen(false); (onOpenChat ?? openChat)(id); }} onDeleted={onDeletedChat} />
    </>
  );
}
