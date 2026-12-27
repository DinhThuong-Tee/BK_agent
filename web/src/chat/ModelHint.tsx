// A hint, never a gate: when no model can answer yet. Nothing is installed by itself (chủ dự án, 2026-12-09): a fresh
// install asks the student to add a model with a key or to download Ollama in Cài đặt model («Tải về Ollama», which is
// ``OllamaSetup``). When Ollama is the default but not ready, the hint shows its button and progress too. What
// needs no model (the saved schedule, reminders) works meanwhile; /hoi does not, its answer is written by a model.
// GET /v1/models/status; progress GET /v1/models/ollama/setup (docs/model_settings.md).
import { useCallback, useEffect, useRef, useState } from "react";
import { api, json } from "../api/client";
import { Icons } from "../layout/icons";

export type Ollama = { state: "ready" | "no_model" | "not_running" | "missing"; models: string[]; suggested_model?: string };
export type Readiness = { router: boolean; ready: boolean; default_is_ollama: boolean; ollama: Ollama | null };
type Job = { phase: "idle" | "installing" | "starting" | "pulling" | "done" | "failed"; message: string; percent: number | null };

const HIDDEN_KEY = "bk-model-hint-hidden";
const RUNNING = new Set(["installing", "starting", "pulling"]);
const POLL_MS = 1500;

function hidden(): boolean {
  try { return localStorage.getItem(HIDDEN_KEY) === "1"; } catch { return false; }
}
function hide(): void {
  try { localStorage.setItem(HIDDEN_KEY, "1"); } catch { /* private window: shown again next time */ }
}

/** What the button does for each Ollama state; the download starts only from this button. */
export function setupLabel(ollama: Ollama | null, failed = false): string {
  if (failed) return "Thử lại";
  switch (ollama?.state) {
    case "ready": return "";
    case "no_model": return "Tải model";
    case "not_running": return "Mở Ollama";
    default: return "Tải về Ollama";
  }
}

/** The install's progress (polled), and one button to start it again. */
export function OllamaSetup({ ollama, onDone, pollMs = POLL_MS }: { ollama: Ollama | null; onDone?: () => void; pollMs?: number }) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<number>();

  const poll = useCallback(() => {
    api<Job>("/v1/models/ollama/setup").then(next => {
      setJob(next);
      if (RUNNING.has(next.phase)) timer.current = window.setTimeout(poll, pollMs);
      else if (next.phase === "done") onDone?.();
    }).catch(cause => setError((cause as Error).message));
  }, [onDone, pollMs]);
  useEffect(() => {  // a download started earlier (another page, before a reload) keeps showing its progress
    poll();
    return () => window.clearTimeout(timer.current);
  }, [poll]);

  const busy = job !== null && RUNNING.has(job.phase);
  if (ollama?.state === "ready" && !busy) return <span className="model-ready">Ollama đã sẵn sàng.</span>;
  const label = setupLabel(ollama, job?.phase === "failed");
  const start = async () => {
    setError("");
    try {
      setJob(await api<Job>("/v1/models/ollama/setup", json({})));
      timer.current = window.setTimeout(poll, pollMs);
    } catch (cause) {
      setError((cause as Error).message);
    }
  };
  return (
    <div className="ollama-setup">
      {busy && (
        <div className="ollama-progress" role="status">
          <div className="ollama-bar" aria-hidden="true">
            <span style={{ inlineSize: `${job.percent ?? 8}%` }} className={job.percent === null ? "indeterminate" : ""} />
          </div>
          <span className="model-small">{job.message}{job.percent !== null ? ` ${job.percent}%` : ""}</span>
        </div>
      )}
      {job && !busy && job.phase !== "idle" && (
        <span className={`model-small ${job.phase === "failed" ? "model-error" : ""}`} role="status">{job.message}</span>
      )}
      {!busy && job?.phase !== "done" && label && <button type="button" className="mbtn primary" onClick={start}>{label}</button>}
      {error && <span className="model-small model-error" role="alert">{error}</span>}
    </div>
  );
}

const CLOSE = <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15" /></svg>;

/** ``onStatus``: the page's «Tình trạng hệ thống» shows the same status, also after the hint was hidden. */
export function ModelHint({ onStatus }: { onStatus?: (status: Readiness) => void }) {
  const [ready, setReady] = useState<Readiness | null>(null);
  const [closed, setClosed] = useState(false);
  const load = useCallback(() => {
    api<Readiness>("/v1/models/status").then(status => { setReady(status); onStatus?.(status); }).catch(() => { /* no hint */ });
  }, [onStatus]);
  useEffect(() => { load(); }, [load]);
  if (!ready || ready.ready || !ready.router || closed || hidden()) return null;
  const close = () => { hide(); setClosed(true); };
  return (
    <aside className="model-hint" aria-label="Model AI">
      <header className="model-hint-head">
        {Icons.warning}
        <div>
          <strong>{ready.default_is_ollama ? "Ollama chưa sẵn sàng" : "Chưa có model AI để trả lời"}</strong>
          <p>{ready.default_is_ollama
            ? "Model mặc định là Ollama nhưng nó chưa chạy hoặc chưa có model. Bấm nút bên dưới, hoặc dùng model khác. Trong lúc đó chưa hỏi hay nhờ việc được; lịch đã lưu và nhắc lịch vẫn chạy."
            : "Vào Cài đặt model để thêm key API của một model, hoặc tải Ollama về máy (khoảng 6,5 GB, không cần key, dữ liệu không rời máy). Trong lúc đó chưa hỏi hay nhờ việc được; lịch đã lưu và nhắc lịch vẫn chạy."}</p>
        </div>
        <button type="button" className="model-hint-close" aria-label="Ẩn gợi ý" title="Ẩn gợi ý" onClick={close}>{CLOSE}</button>
      </header>
      <div className="model-hint-actions">
        {ready.default_is_ollama && <OllamaSetup ollama={ready.ollama} onDone={load} />}
        <a className={`mbtn${ready.default_is_ollama ? "" : " primary"}`} href="/settings/models">{ready.default_is_ollama ? "Dùng model khác" : "Mở Cài đặt model"}</a>
      </div>
    </aside>
  );
}
