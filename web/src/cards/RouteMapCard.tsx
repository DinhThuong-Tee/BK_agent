// The walking-route image of the wayfinding skill (app/skill_runtime/wayfinding/render.py): drawn on this machine from OSM data.
// Pressing the image opens it full size inside the page (in <body>, so the chat's scroll box cannot clip it; focus
// stays on its Đóng button and goes back to the image when it closes); the Google Maps button is only a link.
import { memo, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { CardProps } from "./types";

export function metres(value: number): string {
  if (value >= 1000) return `${(Math.round(value / 100) / 10).toLocaleString("vi-VN")} km`;
  const step = value >= 100 ? 10 : 5;
  return `${Math.max(step, Math.round(value / step) * step)} m`;
}

// Memoised on the action alone: the map reads nothing from ctx, so a new turn (ctx.busy) does not redraw it.
export const RouteMapCard = memo(function RouteMapCard({ action }: CardProps<"route_map">) {
  const [failed, setFailed] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!zoomed) return;
    const opener = document.activeElement as HTMLElement | null;
    closeButton.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setZoomed(false);
      if (event.key === "Tab") { event.preventDefault(); closeButton.current?.focus(); }  // the only control here
    };
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); opener?.focus?.(); };
  }, [zoomed]);
  return (
    <figure className="chat-route-map">
      {failed
        ? <p className="chat-route-map-missing" role="status">Không tải được ảnh bản đồ. Chỉ dẫn bằng chữ ở trên vẫn dùng được.</p>
        : <button type="button" className="chat-route-map-image" onClick={() => setZoomed(true)} aria-label="Xem ảnh bản đồ cỡ lớn">
            <img src={action.image_url} alt={action.alt} width={1200} height={900} loading="lazy" onError={() => setFailed(true)} />
          </button>}
      <figcaption>
        <span>{metres(action.distance_m)} · khoảng {action.minutes} phút đi bộ</span>
        <a className="chat-action" href={action.maps_url} target="_blank" rel="noopener noreferrer">Mở trong Google Maps</a>
      </figcaption>
      {zoomed && createPortal(
        <div className="chat-route-map-zoom" role="dialog" aria-modal="true" aria-label={action.alt} onClick={() => setZoomed(false)}>
          <img src={action.image_url} alt={action.alt} />
          <button ref={closeButton} type="button" className="chat-action" onClick={() => setZoomed(false)}>Đóng</button>
        </div>,
        document.body,
      )}
    </figure>
  );
}, (before, after) => before.action === after.action);
