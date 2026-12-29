// Cài đặt → Thư mục (docs/work_folder.md): the folder the agent may work in, what it may do there, and the changes it made,
// each of which can be undone while the app keeps the old files.
import { useState } from "react";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { WorkFolderPicker } from "../setup/WorkFolderPicker";
import { folderName, undoChanges, useWorkFolder, type ChangeSet } from "../setup/workFolder";
import { ChangedFile, visible } from "../cards/FileChangesCard";

const when = (at: number) => new Date(at * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

function Change({ change }: { change: ChangeSet }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const undo = async () => {
    setBusy(true);
    setMessage("");
    try { await undoChanges(change.id); } catch (cause) { setMessage((cause as Error).message); } finally { setBusy(false); }
  };
  return (
    <li>
      <div>
        <strong>{visible(change.summary)}</strong>
        <small>{when(change.at)} · {folderName(change.folder)}{change.state === "writing" && " · ghi dở vì app bị tắt giữa chừng"}</small>
        <ul>{change.files.map(file => <li key={file.path}><ChangedFile file={file} /></li>)}</ul>
        {message && <p className="model-small model-error" role="alert">{message}</p>}
      </div>
      {change.state === "undone" ? <span className="model-pill">Đã hoàn tác</span>
        : <button type="button" className="mbtn" disabled={busy} aria-label={`Hoàn tác: ${change.summary}`} onClick={() => void undo()}>Hoàn tác</button>}
    </li>
  );
}

export function WorkFolderPage() {
  const state = useWorkFolder();
  return (
    <Shell active="/settings/folder" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
          <SettingsTabs active="/settings/folder" />
          <div className="connections-heading"><div>
            <p className="section-label">TỆP CỦA BẠN</p><h1>Thư mục làm việc</h1>
            <p>Chọn một thư mục, ví dụ của một môn học, để BK-Agent đọc và sửa tệp trong đó khi bạn nhờ.</p>
          </div></div>
          <section className="model-card" aria-labelledby="folder-title">
            <h2 id="folder-title">{state?.folder ? "Đang dùng" : "Chưa chọn thư mục"}</h2>
            <WorkFolderPicker />
          </section>
          <section className="model-card" aria-labelledby="folder-rules">
            <h2 id="folder-rules">BK-Agent làm được gì trong thư mục</h2>
            <ul className="work-folder-rules">
              <li>Xem danh sách, tìm và đọc tệp mà không hỏi. Phần đã đọc được gửi tới model bạn chọn, sau khi che tên, số điện
                thoại và mã số.</li>
              <li>Tạo, sửa, xóa tệp chữ, đổi tên và chuyển mọi loại tệp hay thư mục con, chỉ sau khi bạn xem từng thay đổi và bấm «Cho phép một lần».</li>
              <li>Không ra ngoài thư mục này, không đọc tệp giữ khóa hay mật khẩu, không chạy lệnh hay chương trình nào.</li>
            </ul>
          </section>
          {state && state.changes.length > 0 && (
            <section className="model-card" aria-labelledby="folder-changes">
              <h2 id="folder-changes">Thay đổi gần đây</h2>
              <p className="model-small">App giữ bản cũ của các tệp này trong 30 ngày.</p>
              <ul className="work-folder-changes">{state.changes.map(change => <Change key={change.id} change={change} />)}</ul>
            </section>
          )}
        </div>
      </section>
    </Shell>
  );
}
