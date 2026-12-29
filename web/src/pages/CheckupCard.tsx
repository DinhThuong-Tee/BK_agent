// «Kiểm tra máy» on the page «Ứng dụng» (app/core/checkup.py): each part the app needs, how it is, and the button for what is not.
// Below it the diagnostic file, shown in full before the student saves it: the app sends it nowhere.
import { useCallback, useEffect, useState } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";
import { Icons } from "../layout/icons";

type Part = components["schemas"]["Part"];
const SAID: Record<Part["state"], string> = { ok: "Tốt", off: "Chưa bật", warn: "Chú ý", bad: "Cần sửa" };
const FILE = "BK-Agent-chan-doan.txt";

function Report() {
  const [text, setText] = useState("");
  const load = () => {
    if (text) return;
    fetch("/v1/checkup/report").then(answer => (answer.ok ? answer.text() : Promise.reject(new Error()))).then(setText)
      .catch(() => setText("Chưa đọc được gói chẩn đoán. Đóng mục này rồi mở lại sau ít giây."));
  };
  return (
    <details className="app-news" onToggle={event => { if (event.currentTarget.open) load(); }}>
      <summary>Gói chẩn đoán, để gửi cho người hỗ trợ</summary>
      <p className="model-small">Gồm kết quả kiểm tra ở trên và phần cuối của nhật ký. App đã che key, tên, mail và số điện thoại; hãy đọc lại trước khi gửi. App không tự gửi
        đi đâu.</p>
      <pre className="app-report" tabIndex={0} aria-label="Nội dung gói chẩn đoán">{text || "Đang đọc…"}</pre>
      <a className="mbtn" href="/v1/checkup/report" download={FILE}>Lưu về máy</a>
    </details>
  );
}

export function CheckupCard() {
  const [parts, setParts] = useState<Part[] | null>(null);
  const [busy, setBusy] = useState("");
  const [trouble, setTrouble] = useState("");
  const look = useCallback(async () => {
    setBusy("all");
    setTrouble("");
    try { setParts(await api<Part[]>("/v1/checkup")); } catch (cause) { setTrouble((cause as Error).message); }
    setBusy("");
  }, []);
  useEffect(() => { void look(); }, [look]);
  const fix = async (part: Part) => {
    setBusy(part.id);
    setTrouble("");
    try {
      const now = await api<Part>(`/v1/checkup/${part.id}`, json({}));
      setParts(all => all && all.map(one => (one.id === now.id ? now : one)));
    } catch (cause) { setTrouble((cause as Error).message); }
    setBusy("");
  };
  const wrong = parts?.filter(part => part.state === "bad" || part.state === "warn").length ?? 0;
  return (
    <section className="model-card app-card" aria-labelledby="checkup-title" aria-busy={busy === "all"}>
      <header>
        <h2 id="checkup-title">Kiểm tra máy</h2>
        {parts && <span className={`model-pill${wrong ? " todo" : " ok"}`}>{wrong ? `${wrong} mục cần xem` : "Ổn"}</span>}
      </header>
      {!parts && !trouble && <p className="model-small shimmer" role="status">Đang kiểm tra…</p>}
      {parts && (
        <ul className="app-checks">{parts.map(part => (
          <li key={part.id} className={part.state}>
            <span className="app-check-state">{part.state === "ok" ? Icons.check : part.state === "off" ? Icons.minus : Icons.warning}<span>{SAID[part.state]}</span></span>
            <span><strong>{part.name}</strong><small>{part.text}</small></span>
            {part.fix && (part.fix.href
              ? <a className="mbtn" href={part.fix.href}>{part.fix.label}</a>
              : <button type="button" className="mbtn" disabled={Boolean(busy)} aria-label={`${part.fix.label}: ${part.name}`} onClick={() => void fix(part)}>
                  {busy === part.id ? "Đang làm…" : part.fix.label}</button>)}
          </li>
        ))}</ul>
      )}
      {trouble && <p className="model-small model-error" role="alert">{trouble}</p>}
      <button type="button" className="mbtn" disabled={Boolean(busy)} onClick={() => void look()}>Kiểm tra lại</button>
      <Report />
    </section>
  );
}
