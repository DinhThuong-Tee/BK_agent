// Telegram pairing dialog and the "Nhắc lịch cần kiểm tra" strip of the chat page. Port of the old chat.js.
// The bot token is the operator's (.env); the student only pairs a Telegram User ID through a one-time start code.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, json } from "../api/client";

type Review = { from_day: string; to_day: string;
                items: { event_id: string; occurrence: string; title?: string | null; status: string }[] };
export type TelegramStatus = {
  configured: boolean; connected: boolean; user_id?: number | null; last_error?: string | null;
  uncertain_deliveries?: number; delivery_review?: Review | null;
};

export const telegramStatus = () => api<TelegramStatus>("/v1/telegram/status");

const occurrenceFormat = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
export function formatOccurrence(value: string): string {
  try {  // an unreadable date shows as it came, instead of a RangeError that breaks the page
    const parts = Object.fromEntries(occurrenceFormat.formatToParts(new Date(value)).map(part => [part.type, part.value]));
    return `${parts.day}/${parts.month} ${parts.hour}:${parts.minute}`;
  } catch {
    return value;
  }
}
const LABELS: Record<string, string> = {
  unknown: "Chưa rõ đã gửi", failed_exhausted: "Gửi lỗi sau 5 lần", skipped: "Bị bỏ vì quá mốc 5 phút" };

export function DeliveryReview({ review, onChange }: { review: Review; onChange: () => Promise<unknown> }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const acknowledge = async (item: Review["items"][number]) => {
    setBusy(item.event_id + item.occurrence);
    setError("");
    try {
      await api("/v1/telegram/delivery-review/acknowledgements", json({ event_id: item.event_id, occurrence: item.occurrence }));
      await onChange();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(null);
    }
  };
  return (
    <section className="telegram-delivery-review" aria-label="Nhắc lịch cần kiểm tra">
      <strong>Nhắc lịch cần kiểm tra</strong>
      <p>Chỉ tính trong khoảng {review.from_day} đến {review.to_day}.</p>
      <p>Mở Telegram kiểm tra; nếu đã nhận, bấm Đã kiểm tra. Nút chỉ ẩn mục đã đối chiếu, không xác nhận hệ thống đã gửi tin.</p>
      {error && <p id="telegram-delivery-error" role="alert">{error}</p>}
      <ul>
        {!review.items.length ? <li>Không có nhắc lịch cần kiểm tra trong khoảng này.</li> : review.items.map(item => (
          <li key={item.event_id + item.occurrence} className="telegram-delivery-item">
            <span>{formatOccurrence(item.occurrence)} · {item.title || "Sự kiện không còn trong lịch"} · {LABELS[item.status] ?? item.status}</span>
            <button type="button" disabled={busy === item.event_id + item.occurrence} onClick={() => acknowledge(item)}>Đã kiểm tra</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function TelegramDialog({ open, status, refresh, onClose, onPaired }: {
  open: boolean; status: TelegramStatus | null; refresh: () => Promise<TelegramStatus>;
  onClose: () => void; onPaired: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState("");
  const [pairing, setPairing] = useState<{ url: string; start_command: string } | null>(null);
  const [userId, setUserId] = useState("");
  const [pairLabel, setPairLabel] = useState("Đã bấm Start · Lấy ID / Kết nối");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) {
      setMessage("");
      node.showModal?.();
      refresh().catch(error => setMessage((error as Error).message));
    } else if (!open && node.open) node.close?.();
  }, [open, refresh]);
  useEffect(() => { if (status?.user_id) setUserId(String(status.user_id)); }, [status?.user_id]);

  const notes = [
    status && !status.configured ? "Chủ ứng dụng cần đặt TELEGRAM_BOT_TOKEN trong tệp .env và khởi động lại app. Bạn không cần nhập token bot." : "",
    status?.last_error ?? "",
    status?.uncertain_deliveries && !status.delivery_review ? `Có ${status.uncertain_deliveries} lần gửi chưa rõ kết quả; kiểm tra tin nhắn Telegram.` : "",
  ].filter(Boolean);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    try { await work(); } catch (error) { setMessage((error as Error).message); } finally { setBusy(false); }
  };
  const setup = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      const result = await api<{ url: string; start_command: string; message: string; reused?: boolean }>("/v1/telegram/setup", json({}));
      if (!result.reused) setUserId("");
      setPairing(result);
      setPairLabel("Đã bấm Start · Lấy ID / Kết nối");
      setMessage(result.message);
    });
  };
  const pair = () => run(async () => {
    const raw = userId.trim();
    if (raw && !/^[1-9][0-9]{0,15}$/.test(raw)) throw new Error("Telegram User ID phải là số nguyên dương.");
    const result = await api<{ connected: boolean; user_id?: number; message: string; bot?: string }>(
      "/v1/telegram/pair", json({ user_id: raw ? Number(raw) : null }));
    if (!result.connected) {
      if (result.user_id) { setUserId(String(result.user_id)); setPairLabel("Lưu ID và kết nối"); }
      setMessage(result.message);
      return;
    }
    setPairing(null);
    setMessage(`Đã kết nối @${result.bot}. Bạn có thể gửi thử thông báo.`);
    await refresh();
    onPaired();
  });
  const copyStart = async () => {
    try {
      await navigator.clipboard.writeText(pairing?.start_command ?? "");
      setMessage("Đã sao chép. Dán và gửi lệnh này vào @bk_copilot_bot trong Telegram, rồi quay lại bấm Kết nối.");
    } catch {
      setMessage("Hãy chọn lệnh trong ô, nhấn Ctrl+C để sao chép, rồi dán và gửi vào @bk_copilot_bot.");
    }
  };

  return (
    <dialog ref={dialog} className="bk-dialog telegram-dialog" aria-labelledby="telegram-title" onClose={onClose}>
      <form onSubmit={setup}>
        <div className="bk-dialog-head"><h2 id="telegram-title">Kết nối Telegram</h2>
          <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={onClose}>×</button></div>
        {status?.connected ? (
          <section>
            <p>Đã kết nối. Các lịch đã lưu sẽ được nhắc khi ứng dụng local đang chạy và máy có mạng.</p>
            <button type="button" className="mbtn primary" disabled={busy}
                    onClick={() => run(async () => { await api("/v1/telegram/test", json({}));
                      setMessage("Đã gửi thông báo thử. Hãy kiểm tra Telegram trên điện thoại."); })}>Gửi thử thông báo</button>
            <button type="button" className="mbtn danger" disabled={busy}
                    onClick={() => run(async () => { await api("/v1/telegram/disconnect", json({}));
                      setMessage("Đã xóa ID người nhận. Cấu hình bot và lịch cá nhân vẫn được giữ trên máy.");
                      setUserId(""); setPairing(null); await refresh(); })}>Xóa ID người nhận</button>
          </section>
        ) : <>
          <div>
            <p>Thông báo được gửi từ <strong>BK copilot — @bk_copilot_bot</strong>. Lần đầu, mở bot bằng liên kết bên dưới và bấm <strong>Start</strong>,
              rồi cung cấp Telegram User ID. ID được lưu cho các lần sau.</p>
            <button type="submit" className="mbtn primary" disabled={busy || !status?.configured}>Tạo liên kết kết nối</button>
          </div>
          {pairing && (
            <section>
              <p><a href={pairing.url} target="_blank" rel="noopener noreferrer">Mở bot Telegram và bấm Start ↗</a></p>
              <p>Nếu không thấy nút Start, sao chép lệnh này và gửi vào cuộc trò chuyện với <strong>@bk_copilot_bot</strong>:</p>
              <input type="text" readOnly aria-label="Lệnh Start kết nối Telegram" value={pairing.start_command} onFocus={event => event.target.select()} />
              <button type="button" className="mbtn" onClick={copyStart}>Sao chép lệnh Start</button>
              <label htmlFor="telegram-user-id">Telegram User ID</label>
              <input id="telegram-user-id" type="text" inputMode="numeric" autoComplete="off" value={userId}
                     placeholder="Nhập ID hoặc bấm lấy ID sau khi Start" onChange={event => setUserId(event.target.value)} />
              <button type="button" className="mbtn primary" disabled={busy} onClick={pair}>{pairLabel}</button>
            </section>
          )}
        </>}
        <p id="telegram-status" role="status">{[message, ...notes].filter(Boolean).join("\n")}</p>
      </form>
    </dialog>
  );
}
