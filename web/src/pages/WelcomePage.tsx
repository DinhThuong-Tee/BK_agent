// The first page of an installed app (GET / leads here until its button is pressed, app/core/about.py), also opened from the
// home page's status card later: a model, the search model, Google Calendar. Every part can be skipped; the line beside the
// button says what is still missing.
import { useCallback, useEffect, useState } from "react";
import { useAbout } from "../api/about";
import { api, json } from "../api/client";
import { OllamaSetup, type Ollama, type Readiness } from "../chat/ModelHint";
import { startOAuth, type ConnectResult } from "../desktop";
import { Logo } from "../layout/Logo";
import { go } from "../layout/navigate";
import { Choice, ProviderList } from "../setup/Providers";
import { WorkFolderPicker } from "../setup/WorkFolderPicker";
import { useWorkFolder } from "../setup/workFolder";
import { SearchModelDownload, type SearchModel } from "../setup/SearchModel";

type Machine = { level: "good" | "slow" | "no"; why: string };
type Google = { configured: boolean; connected: boolean; expired?: boolean };
const GOOGLE_RESULT: Record<string, string> = {
  denied: "Bạn chưa cấp quyền nên chưa kết nối.", failed: "Chưa kết nối được. Hãy thử lại.",
};

function Part({ id, title, text, pill, done, children }: { id: string; title: string; text: string; pill: string; done: boolean; children: React.ReactNode }) {
  return (
    <section className="model-card first-run-part" aria-labelledby={id}>
      <header><h2 id={id}>{title}</h2><span className={`model-pill${done ? " ok" : ""}`}>{pill}</span></header>
      <p className="model-small">{text}</p>
      {children}
    </section>
  );
}

function GoogleCalendar({ onConnected }: { onConnected: (connected: boolean) => void }) {
  const [status, setStatus] = useState<Google | null>(null);
  const [message, setMessage] = useState("");
  const [waiting, setWaiting] = useState(false);
  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("google");  // back from the sign-in
    if (result) {
      setMessage(GOOGLE_RESULT[result] ?? "");
      window.history.replaceState(null, "", window.location.pathname);
    }
    api<Google>("/v1/google/status").then(next => { setStatus(next); onConnected(next.connected); })
      .catch(cause => setMessage((cause as Error).message));
  }, [onConnected]);
  const connect = async () => {
    setMessage("");
    setWaiting(true);
    try {
      await startOAuth(await api<ConnectResult>("/v1/google/connect", json({ return_to: "/welcome" })));
    } catch (cause) {
      setMessage((cause as Error).message);
    } finally {
      setWaiting(false);
    }
  };
  if (status?.connected) return <span className="model-ready">Đã kết nối Google Calendar.</span>;
  return (
    <div className="ollama-setup">
      {status?.configured && <p className="model-small">Google có thể báo ứng dụng chưa được xác minh: bấm «Nâng cao» rồi chọn đi tiếp tới BK-Agent.</p>}
      {status && (status.configured
        ? <button type="button" className="mbtn" disabled={waiting} onClick={connect}>
            {waiting ? <span className="shimmer">Đang chờ bạn đăng nhập trong trình duyệt…</span> : status.expired ? "Kết nối lại" : "Kết nối"}</button>
        : <a className="mbtn" href="/connections/google">Thiết lập kết nối Google</a>)}
      {message && <p className="model-small model-error" role="alert">{message}</p>}
    </div>
  );
}

export function WelcomePage() {
  const [model, setModel] = useState<Readiness | null>(null);
  const [ollama, setOllama] = useState<Ollama & { machine?: Machine } | null>(null);
  const [search, setSearch] = useState<SearchModel | null>(null);
  const [google, setGoogle] = useState(false);
  const version = useAbout()?.version;
  const folder = useWorkFolder()?.folder;
  const load = useCallback(() => {
    api<Readiness>("/v1/models/status").then(setModel).catch(() => undefined);
    api<{ ollama?: Ollama & { machine?: Machine } }>("/v1/models/settings").then(state => setOllama(state.ollama ?? null)).catch(() => undefined);
  }, []);
  useEffect(load, [load]);

  const leave = async () => {
    await api("/v1/app/welcomed", json({})).catch(() => undefined);  // not remembered: this page opens again next time
    go("/?new=1");
  };
  const ready = Boolean(model?.ready);
  const loading = search !== null && ["downloading", "waiting", "checking"].includes(search.phase);
  const missing = !ready ? "Chưa có model nên chưa hỏi hay nhờ việc được. Bạn có thể thêm sau trong Cài đặt model."
    : search?.phase === "ready" ? "Mọi thứ cần để hỏi đã sẵn sàng."
    : loading ? "Đã hỏi được. Mô hình tìm kiếm tải tiếp ở nền, xong là app dùng ngay."
    : "Đã hỏi được. Chưa có mô hình tìm kiếm nên app tìm quy chế theo từ khóa.";

  return (
    <main className="first-run">
      <div className="first-run-inner">
        <header className="first-run-head">
          <Logo size={44} />
          <h1>Chào mừng bạn đến với BK-Agent</h1>
          <p>Trợ lý học tập chạy trên máy của bạn: hỏi quy chế có dẫn nguồn, xem lịch học, lập kế hoạch ôn thi. Dưới đây là các phần
            cần thiết lập. Phần nào cũng bỏ qua được và làm lại sau.</p>
          <p className="first-run-note">{version && `Bản ${version}. `}BK-Agent không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội.</p>
        </header>

        <Part id="welcome-model" title="Model AI" pill={ready ? "Sẵn sàng" : "Cần để hỏi"} done={ready}
              text="Model đọc câu hỏi và viết câu trả lời. Chọn một nơi rồi dán key; key được mã hóa và chỉ lưu trên máy này.">
          <ProviderList openFirst onSaved={load}>
            <Choice title="Ollama trên máy này" note="Miễn phí, dữ liệu không rời máy. Cần tải khoảng 6,5 GB.">
              {ollama?.machine && <p className={`model-small${ollama.machine.level === "good" ? "" : " model-error"}`}>{ollama.machine.why}</p>}
              <OllamaSetup ollama={ollama} onDone={load} />
            </Choice>
          </ProviderList>
        </Part>

        <Part id="welcome-search" title="Mô hình tìm kiếm quy chế" pill={search?.phase === "ready" ? "Đã có" : loading ? "Đang tải" : "Nên có"}
              done={search?.phase === "ready"}
              text="Giúp tìm đúng quy định khi bạn hỏi bằng từ khác với văn bản. Tải một lần, chạy trên máy này; cứ dùng app trong lúc tải.">
          <SearchModelDownload onState={setSearch} />
        </Part>

        <Part id="welcome-google" title="Google Calendar" pill={google ? "Đã kết nối" : "Không bắt buộc"} done={google}
              text="Để Google nhắc lịch học, lịch thi trên điện thoại của bạn. App chỉ ghi lên Google sau khi bạn bấm xác nhận.">
          <GoogleCalendar onConnected={setGoogle} />
        </Part>

        <Part id="welcome-folder" title="Thư mục làm việc" pill={folder ? "Đã chọn" : "Không bắt buộc"} done={Boolean(folder)}
              text="Để BK-Agent đọc và sửa tệp trong một thư mục của bạn, ví dụ của một môn học. App chỉ ghi sau khi bạn xem từng thay đổi và cho phép.">
          <WorkFolderPicker />
        </Part>
      </div>
      <footer className="first-run-end">
        <div>
          <p role="status">{model && missing}</p>
          <button type="button" className={`mbtn${ready ? " primary" : ""}`} onClick={() => void leave()}>{ready ? "Bắt đầu dùng" : "Để sau, vào app"}</button>
        </div>
      </footer>
    </main>
  );
}

export default WelcomePage;
