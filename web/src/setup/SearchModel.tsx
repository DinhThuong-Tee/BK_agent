// The search model's download (app/skill_runtime/student_qa/search_model.py): it starts from this button only, runs in the
// app's background and goes on by itself after a lost connection.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";

export type SearchModel = components["schemas"]["SearchModel"];
const RUNNING = new Set<SearchModel["phase"]>(["downloading", "waiting", "checking"]);

export function SearchModelDownload({ onState, pollMs = 1500 }: { onState?: (state: SearchModel) => void; pollMs?: number }) {
  const [state, setState] = useState<SearchModel | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<number>();
  const call = useCallback((path: string, body?: object) => {
    window.clearTimeout(timer.current);
    api<SearchModel>(`/v1/search-model${path}`, body && json(body)).then(next => {
      setState(next);
      setError("");
      onState?.(next);
      if (RUNNING.has(next.phase)) timer.current = window.setTimeout(() => call(""), pollMs);
    }).catch(cause => {
      setError((cause as Error).message);
      timer.current = window.setTimeout(() => call(""), pollMs);  // the app may be starting again
    });
  }, [onState, pollMs]);
  useEffect(() => {
    call("");
    return () => window.clearTimeout(timer.current);
  }, [call]);

  if (error) return <p className="model-small model-error" role="alert">{error}</p>;
  if (!state) return null;
  const { phase, message, done_mb: done, total_mb: total } = state;
  if (phase === "ready") return <span className="model-ready">Đã có mô hình tìm kiếm.</span>;
  const arrived = `${done}/${total} MB`;
  return (
    <div className="ollama-setup">
      {RUNNING.has(phase) && (
        <div className="ollama-progress">
          <div className="ollama-bar" role="progressbar" aria-label="Tải mô hình tìm kiếm" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
            <span style={{ inlineSize: `${(done * 100) / total}%` }} />
          </div>
          <span className={`model-small${phase === "waiting" ? "" : " shimmer"}`}>
            {phase === "waiting" ? `${message} Đã tải ${arrived}.` : phase === "checking" ? "Đang mở mô hình tìm kiếm…" : `Đang tải ${arrived}…`}</span>
        </div>
      )}
      {phase === "failed" && <p className="model-small model-error" role="alert">{message}</p>}
      {phase === "missing" && done > 0 && <p className="model-small">Đã tải {arrived}.</p>}
      {phase !== "checking" && (RUNNING.has(phase)
        ? <button type="button" className="mbtn" onClick={() => call("/pause", {})}>Tạm dừng</button>
        : <button type="button" className="mbtn" onClick={() => call("/download", {})}>
            {phase === "failed" ? "Thử lại" : done > 0 ? "Tải tiếp" : `Tải về (${total} MB)`}</button>)}
    </div>
  );
}
