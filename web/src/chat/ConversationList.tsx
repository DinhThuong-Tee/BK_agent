// The conversation list of the chat page's sidebar: open, pin, rename, delete. Pinned ones come first (the server
// sorts them), so they stay in the short list too.
import { useState } from "react";
import type { Session } from "../api/chat";
import { Skeleton } from "../layout/EmptyState";
import { Icons } from "../layout/icons";

const RECENT = 8;

export function ConversationList({ sessions, error, activeId, busy, hasMore, loadingMore, onRetry, onMore, onOpen, onPin, onRename, onDelete }: {
  sessions: Session[] | null; error: string; activeId: string; busy: boolean; hasMore: boolean; loadingMore: boolean;
  onRetry: () => void; onMore: () => void; onOpen: (id: string) => void;
  onPin: (item: Session) => void; onRename: (item: Session) => void; onDelete: (item: Session) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? sessions ?? [] : (sessions ?? []).slice(0, RECENT);
  return (
    <section className="conversation-history" aria-label="Các cuộc trò chuyện cũ">
      <h2>{showAll ? "Lịch sử" : "Gần đây"}</h2>
      <div className="conversation-list">
        {sessions === null ? (error ? (
            <p className="conversation-empty">{error}{" "}
              <button type="button" className="conversation-history-toggle" onClick={onRetry}>Thử lại</button></p>
          ) : <Skeleton text="Đang tải các cuộc trò chuyện…" rows={5} kind="line" />)
          : !sessions.length ? <p className="conversation-empty">Chưa có cuộc trò chuyện nào</p>
          : <>
            {showAll && <button type="button" className="conversation-history-toggle" onClick={() => setShowAll(false)}>← Thu gọn</button>}
            {shown.map(item => {
              const pin = item.pinned ? "Bỏ ghim" : "Ghim";
              return (
                <div key={item.id} className={`conversation-row${item.pinned ? " is-pinned" : ""}`}>
                  <button type="button" title={item.title} disabled={busy && item.id !== activeId}
                          className={`conversation-item${item.id === activeId ? " active" : ""}`}
                          aria-current={item.id === activeId ? "true" : undefined} onClick={() => onOpen(item.id)}>{item.title}</button>
                  {item.pinned && <span className="conversation-pinned" title="Đã ghim">{Icons.pin}</span>}
                  <span className="conversation-tools">
                    <button type="button" title={pin} aria-label={`${pin} cuộc trò chuyện ${item.title}`} aria-pressed={Boolean(item.pinned)}
                            onClick={() => onPin(item)}>{Icons.pin}</button>
                    <button type="button" title="Đổi tên" aria-label={`Đổi tên cuộc trò chuyện ${item.title}`}
                            onClick={() => onRename(item)}>{Icons.pencil}</button>
                    <button type="button" title="Xóa cuộc trò chuyện" aria-label={`Xóa cuộc trò chuyện ${item.title}`} disabled={busy}
                            onClick={() => onDelete(item)}>{Icons.trash}</button>
                  </span>
                </div>
              );
            })}
            {!showAll && (sessions.length > RECENT || hasMore) &&
              <button type="button" className="conversation-history-toggle" onClick={() => setShowAll(true)}>Xem tất cả</button>}
            {showAll && hasMore &&
              <button type="button" className="conversation-history-toggle" disabled={loadingMore} onClick={onMore}>
                {loadingMore ? <span className="shimmer">Đang tải…</span> : "Xem thêm"}</button>}
          </>}
      </div>
    </section>
  );
}
