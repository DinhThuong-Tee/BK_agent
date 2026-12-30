// «Tải công cụ đọc ảnh» (app/skill_runtime/document_reader/ocr_tool.py): Tesseract with Vietnamese, for reading scans.
// The card is there only while this computer has none; the download starts from this button and nowhere else.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";

export type OcrTool = components["schemas"]["OcrTool"];
const RUNNING = new Set<OcrTool["phase"]>(["downloading", "waiting", "checking"]);

export function OcrToolCard({ pollMs = 1500 }: { pollMs?: number }) {
  const [state, setState] = useState<OcrTool | null>(null);
  const [error, setError] = useState("");
  const [asked, setAsked] = useState(false);  // pressed here: say it arrived, instead of the card just going away
  const timer = useRef<number>();
  const call = useCallback((path: string, body?: object) => {
    window.clearTimeout(timer.current);
    api<OcrTool>(`/v1/ocr-tool${path}`, body && json(body)).then(next => {
      setState(next);
      setError("");
      if (RUNNING.has(next.phase)) timer.current = window.setTimeout(() => call(""), pollMs);
    }).catch(cause => {
      setError((cause as Error).message);
      timer.current = window.setTimeout(() => call(""), pollMs * 4);
    });
  }, [pollMs]);
  useEffect(() => {
    call("");
    return () => window.clearTimeout(timer.current);
  }, [call]);

  if (!state?.phase || (state.phase === "ready" && !asked)) return null;
  const { phase, message, done_mb: done, total_mb: total } = state;
  const arrived = `${done}/${total} MB`;
  return (
    <section className="model-card" aria-labelledby="ocr-tool">
      <h2 id="ocr-tool">Công cụ đọc ảnh</h2>
      {phase === "ready" ? <p className="model-small" role="status">Đã có công cụ đọc ảnh. Bản quét giờ đọc được; hãy thêm lại văn bản còn thiếu.</p> : <>
        <p className="model-small">Máy này chưa đọc được chữ trong ảnh, nên văn bản dạng bản quét chưa thêm được vào kho. Công cụ
          (Tesseract, tiếng Việt) chạy ngay trên máy và chỉ tải khi bạn bấm.</p>
        {error && <p className="model-small model-error" role="alert">{error}</p>}
        {RUNNING.has(phase) && (
          <div className="ollama-progress">
            <div className="ollama-bar" role="progressbar" aria-label="Tải công cụ đọc ảnh" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
              <span style={{ inlineSize: `${(done * 100) / total}%` }} />
            </div>
            <span className={`model-small${phase === "waiting" ? "" : " shimmer"}`}>
              {phase === "waiting" ? `${message} Đã tải ${arrived}.` : phase === "checking" ? "Đang cài công cụ đọc ảnh…" : `Đang tải ${arrived}…`}</span>
          </div>
        )}
        {phase === "failed" && <p className="model-small model-error" role="alert">{message}</p>}
        {phase !== "checking" && (RUNNING.has(phase)
          ? <button type="button" className="mbtn" onClick={() => call("/pause", {})}>Tạm dừng</button>
          : <button type="button" className="mbtn" onClick={() => { setAsked(true); call("/download", {}); }}>
              {phase === "failed" ? "Thử lại" : done > 0 ? "Tải tiếp" : `Tải công cụ đọc ảnh (${total} MB)`}</button>)}
      </>}
    </section>
  );
}
