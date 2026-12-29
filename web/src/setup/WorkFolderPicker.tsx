// Choose, change or give up the work folder: a part of the first page (pages/WelcomePage.tsx) and of Cài đặt → Thư mục.
import { useState } from "react";
import { clearWorkFolder, folderName, pickWorkFolder, useWorkFolder } from "./workFolder";

export function WorkFolderPicker() {
  const state = useWorkFolder();
  const [message, setMessage] = useState("");
  const [waiting, setWaiting] = useState(false);
  const run = async (work: () => Promise<unknown>) => {
    setMessage("");
    setWaiting(true);
    try { await work(); } catch (cause) { setMessage((cause as Error).message); } finally { setWaiting(false); }
  };
  if (!state) return null;
  const { folder } = state;
  return (
    <div className="work-folder">
      {folder && <p className="work-folder-now"><strong>{folderName(folder)}</strong><span title={folder}>{folder}</span></p>}
      {state.problem && <p className="model-small model-error" role="alert">{state.problem}</p>}
      <div className="work-folder-actions">
        <button type="button" className="mbtn" disabled={waiting || !state.can_choose} onClick={() => void run(pickWorkFolder)}>
          {waiting ? <span className="shimmer">Đang chờ bạn chọn…</span> : folder ? "Đổi thư mục" : "Chọn thư mục"}</button>
        {folder && <button type="button" className="mbtn" disabled={waiting} onClick={() => void run(clearWorkFolder)}>Bỏ thư mục</button>}
      </div>
      {!state.can_choose && <p className="model-small">Hộp thoại chọn thư mục chỉ mở được khi BK-Agent chạy dưới dạng app trên máy này.</p>}
      {message && <p className="model-small model-error" role="alert">{message}</p>}
    </div>
  );
}
