// Connections: Google Calendar, Telegram and (when sending is switched on) the student's mailbox.
// Port of the old app/web/connections.html + connections.js, plus the mailbox rows (plan item K3).
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { api, json } from "../api/client";
import { startOAuth, type ConnectResult } from "../desktop";
import { go } from "../layout/navigate";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { Skeleton } from "../layout/EmptyState";
import { MailSetup } from "./ClientSetup";
import { askConfirm } from "../layout/popup";
import { withViewTransition } from "../layout/motion";
import { busyClass } from "../layout/shimmer";

type Row = {
  id: string; name: string; description: string; icon: ReactNode; connected: boolean;
  expired?: boolean;  // the session died: the row stays under «Của bạn» with «Kết nối lại»
  configured?: boolean; account?: string; kind: "google" | "telegram" | "mail";
};
type GoogleStatus = { configured: boolean; connected: boolean; expired?: boolean };
type TelegramStatus = { connected: boolean };
type MailStatus = { enabled: boolean; providers: { id: string; label: string; configured: boolean; connected: boolean;
                                                   account: string; expired?: boolean;
                                                   school_account?: boolean }[] };
type Tab = "yours" | "discover";

const RESULT: Record<string, string> = {
  connected: "Đã kết nối.", denied: "Bạn chưa cấp quyền nên chưa kết nối.", failed: "Chưa kết nối được. Hãy thử lại.",
};

export function ConnectionsPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [tab, setTab] = useState<Tab>("yours");
  const [term, setTerm] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [setup, setSetup] = useState<string | null>(null);  // mailbox provider being set up (ClientSetup.tsx)
  const tabs = useRef<Record<Tab, HTMLButtonElement | null>>({ yours: null, discover: null });

  const load = useCallback(async () => {
    const [google, telegram, mail] = await Promise.allSettled([
      // check=true: the server refreshes an old session now, so a dead one shows here as expired.
      api<GoogleStatus>("/v1/google/status?check=true"), api<TelegramStatus>("/v1/telegram/status"),
      api<MailStatus>("/v1/student-requests/mail/status?check=true"),
    ]);
    const next: Row[] = [];
    if (google.status === "fulfilled") next.push({ id: "google", kind: "google", name: "Google Calendar", icon: "31",
      ...google.value, description: google.value.expired
        ? "Phiên đăng nhập Google đã hết hạn. Kết nối lại để gửi và đọc lịch Google."
        : "Gửi lịch tạo trong chat lên Google Calendar và đọc lịch Google khi bạn hỏi." });
    if (telegram.status === "fulfilled") next.push({ id: "telegram", kind: "telegram", name: "Telegram", icon: "➤",
      description: "Nhận lời nhắc cho lịch cá nhân qua bot Telegram.", connected: telegram.value.connected });
    if (mail.status === "fulfilled" && mail.value.enabled) {
      for (const provider of mail.value.providers) {
        next.push({ id: `mail-${provider.id}`, kind: "mail", name: provider.label, icon: "✉", connected: provider.connected,
          expired: provider.expired, configured: provider.configured, account: provider.account,
          description: provider.expired
            ? `Phiên đăng nhập ${provider.label} đã hết hạn. Kết nối lại để gửi đơn/email.`
            : provider.connected
            ? `Gửi đơn/email bạn đã xác nhận từ ${provider.account}${provider.school_account === false ? " (không phải email trường)" : ""}.`
            : "Gửi đơn/email bạn đã xác nhận qua hộp thư của chính bạn." });
      }
    }
    if ([google, telegram].some(result => result.status === "rejected")) {
      setMessage("Không thể kiểm tra một số kết nối. Hãy tải lại trang.");
    }
    setRows(next);
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const result = params.get("google") ?? params.get("mail");
    if (result) {
      setMessage((params.has("google") ? "Google Calendar: " : "Hộp thư: ") + (RESULT[result] ?? RESULT.failed));
      window.history.replaceState(null, "", window.location.pathname);
    }
    load().catch(error => { setRows([]); setMessage((error as Error).message); });
  }, [load]);

  // remove: «Ngắt kết nối» of a connected row, or «Gỡ» of an expired one (forgets that it expired).
  const manage = async (row: Row, remove = row.connected) => {
    setMessage("");
    if (row.kind === "telegram") { go("/?connect=telegram"); return; }  // pairing dialog lives in the chat
    if (!remove && row.kind === "google" && !row.configured) { go("/connections/google"); return; }
    if (!remove && row.kind === "mail" && !row.configured) { setSetup(row.id.slice(5)); return; }
    const base = row.kind === "google" ? "/v1/google" : `/v1/student-requests/mail/${encodeURIComponent(row.id.slice(5))}`;
    setBusy(row.id);
    try {
      if (remove) {
        const question = !row.connected
          ? `Gỡ ${row.name} khỏi danh sách kết nối của bạn?`
          : row.kind === "google"
            ? "Ngắt kết nối Google Calendar trên máy này? Các sự kiện đã gửi lên Google vẫn được giữ lại."
            : `Ngắt kết nối ${row.name} trên máy này?`;
        if (!await askConfirm(question, { title: row.connected ? "Ngắt kết nối?" : "Gỡ kết nối?",
                                           confirmLabel: row.connected ? "Ngắt kết nối" : "Gỡ", danger: true })) return;
        const result = await api<{ message?: string }>(`${base}/disconnect`, json({}));
        setMessage(row.connected ? (result?.message ?? `Đã ngắt kết nối ${row.name}.`) : `Đã gỡ ${row.name}.`);
        await load();
      } else {
        await startOAuth(await api<ConnectResult>(`${base}/connect`, json({ return_to: "/connections" })));
      }
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const shown = useMemo(() => {
    const needle = term.trim().toLocaleLowerCase("vi");
    return (rows ?? []).filter(row => (tab === "discover" || row.connected || row.expired)
      && `${row.name} ${row.description}`.toLocaleLowerCase("vi").includes(needle));
  }, [rows, tab, term]);

  // The white mark slides to the chosen tab and the list cross-fades (layout/motion.ts, bk-extras.css «conn-tab»).
  const chooseTab = (next: Tab) => { if (next !== tab) withViewTransition(() => setTab(next), "tabs"); };

  const onTabKey = (event: KeyboardEvent) => {  // arrow keys move between the two tabs (WAI-ARIA tabs pattern)
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const next: Tab = tab === "yours" ? "discover" : "yours";
    chooseTab(next);
    tabs.current[next]?.focus();
  };

  return (
    <Shell active="/connections" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content">
          <SettingsTabs active="/connections" />
          <div className="connections-heading"><div>
            <p className="section-label">TÙY CHỈNH</p><h1>Trình kết nối</h1>
            <p>Kết nối những công cụ bạn sử dụng với BK-Agent.</p>
          </div></div>
          <div className="connections-toolbar">
            <div className="tabs" role="tablist" aria-label="Danh sách kết nối" onKeyDown={onTabKey}>
              {(["yours", "discover"] as Tab[]).map(value => (
                <button key={value} ref={node => { tabs.current[value] = node; }} type="button" role="tab" id={`tab-${value}`}
                        aria-selected={tab === value} aria-controls="connection-list" tabIndex={tab === value ? 0 : -1}
                        onClick={() => chooseTab(value)}>{value === "yours" ? "Của bạn" : "Khám phá"}</button>
              ))}
            </div>
            <label className="search-box"><span aria-hidden="true">⌕</span>
              <input type="search" placeholder="Tìm kiếm kết nối" aria-label="Tìm kiếm kết nối" value={term}
                     onChange={event => setTerm(event.target.value)} />
            </label>
          </div>
          <div id="connection-list" className="connection-list" role="tabpanel" aria-labelledby={`tab-${tab}`} aria-live="polite">
            {rows === null ? <Skeleton text="Đang tải các kết nối…" rows={2} />
              : !shown.length
                ? <p className="empty-state">{term ? "Không tìm thấy kết nối phù hợp."
                    : tab === "yours" ? "Chưa có kết nối nào. Chọn “Khám phá” để bắt đầu." : "Chưa có kết nối phù hợp."}</p>
                : shown.map(row => (
                  <article key={row.id} className="connection-row">
                    <div className={`connection-icon ${row.kind === "mail" ? "mail" : row.id}`} aria-hidden="true">{row.icon}</div>
                    <div className="connection-details"><h2>{row.name}</h2><p>{row.description}</p></div>
                    <span className={`connection-status${row.connected ? " connected" : row.expired ? " expired" : ""}`}>
                      {row.connected ? "Đã kết nối" : row.expired ? "Hết phiên đăng nhập" : "Chưa kết nối"}</span>
                    {row.expired ? <>
                      <button type="button" className="connection-action primary" aria-label={`Kết nối lại ${row.name}`}
                              disabled={busy === row.id} onClick={() => manage(row, false)}>Kết nối lại</button>
                      <button type="button" className="connection-action" aria-label={`Gỡ ${row.name}`}
                              disabled={busy === row.id} onClick={() => manage(row, true)}>Gỡ</button>
                    </> : (() => {
                      const label = row.connected ? (row.kind === "telegram" ? "Quản lý" : "Ngắt kết nối") : "Kết nối";
                      return (
                        <button type="button" className="connection-action" aria-label={`${label} ${row.name}`}
                                disabled={busy === row.id} onClick={() => manage(row)}>{label}</button>
                      );
                    })()}
                  </article>
                ))}
          </div>
          {setup && <MailSetup onClose={() => setSetup(null)} onSaved={done => {
            setSetup(null);
            setMessage(done);
            load().catch(error => setMessage((error as Error).message));
          }} />}
          <p className={busyClass("connection-message", message)} role="status">{message}</p>
          <div className="connection-help"><span aria-hidden="true">✳</span><div>
            <strong>Kết nối theo cách của bạn</strong>
            <p>Chỉ cấp quyền cho dịch vụ bạn muốn sử dụng. Bạn có thể ngắt kết nối bất cứ lúc nào.</p>
          </div></div>
        </div>
      </section>
    </Shell>
  );
}
