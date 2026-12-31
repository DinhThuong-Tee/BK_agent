// «Ứng dụng» (app/core/app_page.py): the version in use and the next one, and the student's data on this computer (DataCard.tsx).
// The app looks for new versions and fetches them by itself; this page shows where that stands and has the buttons.
import { useCallback, useEffect, useRef, useState } from "react";
import { useAbout } from "../api/about";
import { api, json } from "../api/client";
import type { components } from "../api/schema";
import { Shell } from "../layout/Shell";
import { CheckupCard } from "./CheckupCard";
import { DataCard } from "./DataCard";
import { closing, reopened } from "./reopen";

type Updates = components["schemas"]["Updates"];
type SourceCopy = components["schemas"]["SourceCopy"];
type Published = components["schemas"]["Published"];
const BUSY = new Set<Updates["phase"]>(["checking", "downloading", "waiting", "installing"]);
const OLD_AFTER_DAYS = 183;

/** "2026.12.29" → its date; null for anything else. */
function dateOf(version: string | null | undefined): Date | null {
  const [year, month, day] = (version ?? "").split(".").map(Number);
  return year && month && day ? new Date(year, month - 1, day) : null;
}
const shown = (version: string) => dateOf(version)?.toLocaleDateString("vi-VN") ?? version;
const time = (text: string) => new Date(text).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

/** The owner's lines about a version: a list when they are one. */
function Notes({ text }: { text: string }) {
  const lines = text.split("\n").map(line => line.trim()).filter(Boolean);
  if (!lines.every(line => line.startsWith("- "))) return <p className="app-notes">{text}</p>;
  return <ul className="app-notes">{lines.map(line => <li key={line}>{line.slice(2)}</li>)}</ul>;
}

function useUpdates(pollMs: number) {
  const [state, setState] = useState<Updates | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<number>();
  const call = useCallback((path = "", init?: RequestInit) => {
    window.clearTimeout(timer.current);
    const again = () => { timer.current = window.setTimeout(() => call(), pollMs); };
    return api<Updates>(`/v1/updates${path}`, init).then(next => {
      setState(next);
      setError("");
      if (BUSY.has(next.phase)) again();
    }).catch(cause => {
      if (init) setError((cause as Error).message);  // a button that did not work; a poll just tries again
      again();
    });
  }, [pollMs]);
  useEffect(() => {
    void call();
    return () => window.clearTimeout(timer.current);
  }, [call]);
  return { state, error, call };
}

function Progress({ state }: { state: Updates }) {
  const { phase, message, version, done_mb: done, total_mb: total } = state;
  const app = version && !state.ready;  // the regulations are fetched first, with a line of their own
  if (phase === "installing") {
    return <p className="model-small shimmer" role="status">Đang cài bản {version}. App sẽ tự đóng rồi mở lại trong khoảng một phút.</p>;
  }
  if (phase === "checking" || !app) return <p className="model-small shimmer" role="status">{message || "Đang kiểm tra bản mới…"}</p>;
  return (
    <div className="ollama-progress">
      <div className="ollama-bar" role="progressbar" aria-label={`Tải bản ${version}`} aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
        <span style={{ inlineSize: `${(done * 100) / Math.max(total, 1)}%` }} />
      </div>
      <span className={`model-small${phase === "waiting" ? "" : " shimmer"}`}>
        {phase === "waiting" ? `${message} Đã tải ${done}/${total} MB.` : message || `Đang tải bản ${version}: ${done}/${total} MB. Bạn cứ dùng app bình thường.`}</span>
    </div>
  );
}

/** The app run from the repo (app/core/source_copy.py): its version and commit, and whether a newer one is published. It never
 *  replaces its own code, so a newer version comes with the command to run. */
function SourceCard() {
  const [copy, setCopy] = useState<SourceCopy | null>(null);
  const [published, setPublished] = useState<Published | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<SourceCopy>("/v1/app/source").then(setCopy).catch((cause: Error) => setError(cause.message)); }, []);
  const check = () => {
    setBusy(true);
    setError("");
    setPublished(null);
    api<Published>("/v1/app/source/check", json({})).then(setPublished).catch((cause: Error) => setError(cause.message)).finally(() => setBusy(false));
  };
  return (
    <section className="model-card app-card" aria-labelledby="version-title">
      <header>
        <h2 id="version-title">Phiên bản</h2>
        <span className={`model-pill${published ? (published.newer ? " todo" : " ok") : ""}`}>
          {published ? (published.newer ? `Có bản ${published.version}` : "Mới nhất") : "Chạy từ mã nguồn"}</span>
      </header>
      {copy && (
        <dl className="choice-facts">
          <dt>BK-Agent</dt><dd>{copy.version ?? "không rõ"}</dd>
          {copy.commit && <><dt>Mã nguồn</dt><dd>commit <code>{copy.commit}</code>
            {copy.committed_at && <span className="app-aside">{time(copy.committed_at)}</span>}</dd></>}
          {copy.corpus && <><dt>Quy chế</dt><dd>{shown(copy.corpus)}</dd></>}
          {published && <><dt>Bản đã phát hành</dt><dd>{published.version}</dd></>}
        </dl>
      )}
      {published?.newer && (
        <div className="app-ready">
          <p>Đã có bản {published.version}.</p>
          {published.notes && <Notes text={published.notes} />}
          <p className="model-small">Thoát hẳn app, chạy <code>git pull --ff-only github main</code> trong thư mục mã nguồn, build lại giao diện rồi mở app.</p>
        </div>
      )}
      {error && <p className="model-small model-error" role="alert">{error}</p>}
      <button type="button" className="mbtn" disabled={busy} onClick={check}>{busy ? <span className="shimmer">Đang kiểm tra…</span> : "Kiểm tra bản mới"}</button>
      {copy?.news && <details className="app-news"><summary>Có gì mới ở bản {copy.version}</summary><Notes text={copy.news} /></details>}
      <p className="model-small">BK-Agent đang chạy từ mã nguồn nên không tự cập nhật. Công tắc «Tự cập nhật» chỉ có ở bản cài bằng bộ cài đặt.</p>
    </section>
  );
}

function VersionCard({ pollMs, now = new Date() }: { pollMs: number; now?: Date }) {
  const about = useAbout();
  const { state, error, call } = useUpdates(pollMs);
  const [closed, setClosed] = useState("");
  if (!about || !state) return error ? <p className="model-small model-error" role="alert">{error}</p> : null;
  if (!about.packaged) return <SourceCard />;
  if (!state.here) {
    return (
      <section className="model-card" aria-labelledby="version-title">
        <h2 id="version-title">Phiên bản</h2>
        <p className="model-small">BK-Agent {about.version}. Bản này không có nơi tải bản mới.</p>
      </section>
    );
  }
  const busy = BUSY.has(state.phase);
  const current = state.checked_at && !state.trouble;  // after a failure nobody knows
  const corpus = dateOf(about.corpus);
  const old = corpus && (now.getTime() - corpus.getTime()) / 86_400_000 > OLD_AFTER_DAYS;
  const install = () => call("/install", json({}));
  const reopen = () => closing("/v1/app/reopen", {}, setClosed);
  return (
    <section className="model-card app-card" aria-labelledby="version-title">
      <header>
        <h2 id="version-title">Phiên bản</h2>
        <span className={`model-pill${state.version ? " todo" : current ? " ok" : ""}`}>
          {state.version ? `Có bản ${state.version}` : current ? "Mới nhất" : state.trouble ? "Chưa kiểm tra được" : "Chưa kiểm tra"}</span>
      </header>
      <dl className="choice-facts">
        <dt>BK-Agent</dt><dd>{about.version}{state.checked_at && <span className="app-aside">kiểm tra lúc {time(state.checked_at)}</span>}</dd>
        <dt>Quy chế</dt><dd>{about.corpus && shown(about.corpus)}
          {old && <span className="app-aside">đã hơn 6 tháng, quy định có thể đã đổi: hãy đối chiếu với trang của Trường</span>}</dd>
      </dl>
      {busy && <Progress state={state} />}
      {state.ready && !busy && (
        <div className="app-ready">
          <p>Bản {state.version} đã tải xong.</p>
          {state.notes && <Notes text={state.notes} />}
          <button type="button" className="mbtn primary" onClick={() => void install()}>Cài và mở lại</button>
          <p className="model-small">App đóng khoảng một phút rồi tự mở lại; dữ liệu của bạn giữ nguyên.{state.auto && " Hoặc cứ để đó: app tự cài khi bạn chọn «Thoát hẳn», hay khi cửa sổ đã đóng xuống khay khoảng 10 phút và không có việc gì dở."}</p>
        </div>
      )}
      {!busy && (state.trouble || error) && <p className="model-small model-error" role="alert">{error || state.trouble}</p>}
      {state.next_corpus && !busy && (
        <div className="app-line">
          <p className="model-small">Quy chế ngày {shown(state.next_corpus)} đã tải xong, dùng từ lần mở app sau.</p>
          <button type="button" className="mbtn" disabled={Boolean(closed)} onClick={() => void reopen()}>Mở lại app</button>
        </div>
      )}
      {closed && <p className={`model-small${closed === reopened ? " shimmer" : " model-error"}`} role="status">{closed}</p>}
      {!busy && !state.ready && <button type="button" className="mbtn" onClick={() => void call("/check", json({}))}>Kiểm tra bản mới</button>}
      {state.news && !state.version && (
        <details className="app-news"><summary>Có gì mới ở bản {about.version}</summary><Notes text={state.news} /></details>
      )}
      <div className="app-line app-auto">
        <label className="model-toggle">
          <input type="checkbox" checked={state.auto} aria-labelledby="auto-label" aria-describedby="auto-note"
                 onChange={event => void call("", { method: "PUT", body: JSON.stringify({ auto: event.target.checked }) })} />
          <span />
        </label>
        <div>
          <p id="auto-label">Tự cập nhật</p>
          <p id="auto-note" className="model-small">Mỗi ngày app kiểm tra một lần, tải bản mới ở nền, rồi cài khi bạn chọn «Thoát hẳn» hoặc khi app nằm ở khay mà không có việc gì dở. App chỉ tải tệp về, không gửi đi thông tin gì
            về bạn.</p>
        </div>
      </div>
    </section>
  );
}

export function AppPage({ pollMs = 1500, now }: { pollMs?: number; now?: Date }) {
  return (
    <Shell active="/settings/app" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
          <div className="connections-heading"><div>
            <h1>Ứng dụng</h1>
            <p>Phiên bản đang dùng, dữ liệu của bạn và những gì app cần trên máy này.</p>
          </div></div>
          <VersionCard pollMs={pollMs} now={now} />
          <DataCard />
          <CheckupCard />
        </div>
      </section>
    </Shell>
  );
}
