// «Cho BK-Agent xem tệp trên máy này»: a part of the first page (pages/WelcomePage.tsx) and of Cài đặt → Tệp trên máy.
import { useState } from "react";
import { allowFiles, useFiles } from "./computerFiles";

export function FilesSwitch() {
  const state = useFiles();
  const [message, setMessage] = useState("");
  const [waiting, setWaiting] = useState(false);
  if (!state) return null;
  const change = async (on: boolean) => {
    setMessage("");
    setWaiting(true);
    try { await allowFiles(on); } catch (cause) { setMessage((cause as Error).message); } finally { setWaiting(false); }
  };
  return (
    <div className="files-switch">
      <label className="model-toggle">
        <input type="checkbox" checked={state.on} disabled={waiting} aria-labelledby="files-on" aria-describedby="files-on-note"
               onChange={event => void change(event.target.checked)} />
        <span />
      </label>
      <div>
        <p id="files-on">Cho BK-Agent xem tệp trên máy này</p>
        <p id="files-on-note" className="model-small">
          {state.on ? `Đang bật${state.drives.length ? `, gồm các ổ ${state.drives.map(letter => `${letter}:`).join(", ")}` : ""}. Tắt lúc nào cũng được.`
            : "Đang tắt: BK-Agent không thấy tệp nào, trừ tệp bạn đính kèm vào chat."}
        </p>
        {message && <p className="model-small model-error" role="alert">{message}</p>}
      </div>
    </div>
  );
}
