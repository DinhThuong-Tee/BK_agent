// The ward base map the wayfinding skill shows when it does not know where the student is (app/skill_runtime/wayfinding/render.py
// basemap()). Pressing the map (or the arrow keys, then Enter) picks a point; «Vị trí của tôi» asks the browser for
// the device position. Either one sends "Chỉ đường đến <destination> từ <lat>,<lon>" as the student's next message: the
// position never leaves this machine except in that message to the local app.
import { memo, useState, type KeyboardEvent, type MouseEvent } from "react";
import type { CardProps } from "./types";

type Point = { lat: number; lon: number };

export function pointAt(bounds: { south: number; west: number; north: number; east: number }, x: number, y: number): Point {
  return { lat: bounds.north - y * (bounds.north - bounds.south), lon: bounds.west + x * (bounds.east - bounds.west) };
}

export function command(destination: string, point: Point): string {
  return `Chỉ đường đến ${destination} từ ${point.lat.toFixed(6)},${point.lon.toFixed(6)}`;
}

// Memoised (web goal 10): re-renders only when its props change.
export const RouteOriginPicker = memo(function RouteOriginPicker({ action, ctx }: CardProps<"route_origin_picker">) {
  const [point, setPoint] = useState<Point | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [failed, setFailed] = useState(false);
  const spanLat = action.north - action.south;
  const spanLon = action.east - action.west;
  const place = (p: Point) => ({ left: `${((p.lon - action.west) / spanLon) * 100}%`, top: `${((action.north - p.lat) / spanLat) * 100}%` });
  const send = (p: Point) => ctx.ask(command(action.destination, p));

  const pick = (event: MouseEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    if (!box.width || !box.height) return;
    setPoint(pointAt(action, (event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height));
    setNote(null);
  };
  // About 15 m a step; the first arrow press starts at the destination.
  const keys = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Enter" && point && !ctx.busy) { event.preventDefault(); send(point); return; }
    const move: Record<string, [number, number]> = { ArrowUp: [1, 0], ArrowDown: [-1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    const step = move[event.key];
    if (!step) return;
    event.preventDefault();
    const from = point ?? { lat: action.target_lat, lon: action.target_lon };
    setPoint({ lat: from.lat + step[0] * spanLat / 70, lon: from.lon + step[1] * spanLon / 90 });
  };
  const here = () => {
    if (!("geolocation" in navigator)) { setNote("Ứng dụng không lấy được vị trí của máy này. Bạn bấm vào bản đồ thay thế."); return; }
    setLocating(true);
    setNote(null);
    navigator.geolocation.getCurrentPosition(
      (found) => { setLocating(false); send({ lat: found.coords.latitude, lon: found.coords.longitude }); },
      () => { setLocating(false); setNote("Không lấy được vị trí (máy chưa cho phép hoặc không có định vị). Bạn bấm vào bản đồ thay thế."); },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  };

  return (
    <figure className="chat-route-map chat-route-picker">
      {failed
        ? <p className="chat-route-map-missing" role="status">Không tải được bản đồ. Bạn ghi nơi đang đứng (cổng, tòa, số nhà) vào ô chat.</p>
        : <div className="chat-route-picker-map" tabIndex={0} role="group" onClick={pick} onKeyDown={keys}
            aria-label={`Bản đồ phường Bách Khoa để chọn nơi bạn đang đứng; mũi tên để di chuyển điểm, Enter để chỉ đường đến ${action.target_label}`}>
            <img src={action.image_url} alt="" width={1200} height={900} loading="lazy" draggable={false} onError={() => setFailed(true)} />
            <span className="chat-route-picker-dot chat-route-picker-target" style={place({ lat: action.target_lat, lon: action.target_lon })}
              title={action.target_label} />
            {point && <span className="chat-route-picker-dot chat-route-picker-start" style={place(point)} data-testid="picked-point" />}
          </div>}
      <figcaption>
        <span>{point ? "Đã chọn điểm xanh lá." : `Bấm vào nơi bạn đang đứng để chỉ đường đến ${action.target_label}.`}</span>
        <span className="chat-route-picker-buttons">
          <button type="button" className="chat-action" disabled={ctx.busy || locating} onClick={here}>
            {locating ? <span className="shimmer">Đang lấy vị trí…</span> : "Vị trí của tôi"}
          </button>
          <button type="button" className="chat-action primary" disabled={!point || ctx.busy} onClick={() => point && send(point)}>
            Chỉ đường từ điểm đã chọn
          </button>
        </span>
      </figcaption>
      {note && <p className="chat-route-map-missing" role="status">{note}</p>}
    </figure>
  );
});
