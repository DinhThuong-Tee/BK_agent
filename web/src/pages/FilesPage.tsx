// Cài đặt → Tệp trên máy (docs/computer_files.md): the switch, what the agent may do, the edited copies it made, and what it
// moved or deleted, each of which can be undone while the app keeps the old files.
import { useState } from "react";
import { visible } from "../cards/ChangedLines";
import { ChangedFile } from "../cards/FileChangesCard";
import { CopyViewer } from "../files/CopyViewer";
import { discardCopy, undoChanges, useFiles, type ChangeSet, type FileCopy } from "../files/computerFiles";
import { FilesSwitch } from "../files/FilesSwitch";
import { SaveCopy } from "../files/SaveCopy";
import { askConfirm } from "../layout/popup";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";

const when = (at: number) => new Date(at * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });

function Copy({ copy, onView }: { copy: FileCopy; onView: () => void }) {
  const [message, setMessage] = useState("");
  const drop = async () => {
    if (!await askConfirm(`Bỏ «${copy.name}» khỏi app? Tệp gốc và bản bạn đã tải về vẫn còn.`, { title: "Bỏ bản sửa", confirmLabel: "Bỏ", danger: true })) return;
    try { await discardCopy(copy.id); } catch (cause) { setMessage((cause as Error).message); }
  };
  return (
    <li>
      <div>
        <strong>{visible(copy.name)}</strong>
        <small>{when(copy.at)} · {visible(copy.summary)}</small>
        {copy.source && <small>Từ {visible(copy.source)}</small>}
        {message && <p className="model-small model-error" role="alert">{message}</p>}
      </div>
      <div className="files-actions">
        <button type="button" className="mbtn" aria-label={`Xem: ${copy.name}`} onClick={onView}>Xem</button>
        <SaveCopy id={copy.id} name={copy.name} className="mbtn" />
        <button type="button" className="mbtn" aria-label={`Bỏ: ${copy.name}`} onClick={() => void drop()}>Bỏ</button>
      </div>
    </li>
  );
}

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
        <small>{when(change.at)}{change.state === "writing" && " · làm dở vì app bị tắt giữa chừng"}</small>
        <ul>{change.files.map(file => <li key={file.path}><ChangedFile file={file} /></li>)}</ul>
        {message && <p className="model-small model-error" role="alert">{message}</p>}
      </div>
      {change.state === "undone" ? <span className="model-pill">Đã hoàn tác</span>
        : <button type="button" className="mbtn" disabled={busy} aria-label={`Hoàn tác: ${change.summary}`} onClick={() => void undo()}>Hoàn tác</button>}
    </li>
  );
}

export function FilesPage() {
  const state = useFiles();
  const [viewed, setViewed] = useState<string | null>(null);
  return (
    <Shell active="/settings/files" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content model-settings">
          <SettingsTabs active="/settings/files" />
          <div className="connections-heading"><div>
            <h1>Tệp trên máy</h1>
            <p>Hỏi «trong máy tôi có tài liệu về xác suất không?», BK-Agent tìm trên cả máy. Chỉ vào một tệp và nói cần sửa gì, bạn
              nhận một bản sửa để xem trong app rồi tải về.</p>
          </div></div>
          <section className="model-card" aria-label="Cho phép xem tệp"><FilesSwitch /></section>
          <section className="model-card" aria-labelledby="files-rules">
            <h2 id="files-rules">Khi bật, BK-Agent làm được gì</h2>
            <ul className="files-rules">
              <li>Tìm theo tên và nội dung rồi đọc tệp Word, PDF, PowerPoint, Excel và tệp chữ mà không hỏi. Phần đã đọc được gửi tới model bạn chọn,
                sau khi che tên, số điện thoại và mã số.</li>
              <li>Không bao giờ sửa vào tệp gốc: mỗi lần sửa là một bản riêng, chỉ lưu ra máy khi bạn bấm «Tải về» và chọn chỗ.</li>
              <li>Đổi tên, chuyển hay xóa tệp chỉ sau khi bạn bấm «Cho phép một lần» trên thẻ liệt kê từng tệp, và hoàn tác được trong 30 ngày.</li>
              <li>Không vào thư mục của Windows, của các chương trình và của chính BK-Agent, không đọc tệp giữ khóa hay mật khẩu, không chạy lệnh nào.</li>
            </ul>
          </section>
          {state && state.copies.length > 0 && (
            <section className="model-card" aria-labelledby="files-copies">
              <h2 id="files-copies">Bản sửa</h2>
              <p className="model-small">App giữ mỗi bản trong 30 ngày. Muốn giữ lâu hơn thì tải về.</p>
              <ul className="files-list">{state.copies.map(copy => <Copy key={copy.id} copy={copy} onView={() => setViewed(copy.id)} />)}</ul>
            </section>
          )}
          {state && state.changes.length > 0 && (
            <section className="model-card" aria-labelledby="files-changes">
              <h2 id="files-changes">Đã đổi tên, chuyển, xóa</h2>
              <p className="model-small">Hoàn tác được trong 30 ngày.</p>
              <ul className="files-list">{state.changes.map(change => <Change key={change.id} change={change} />)}</ul>
            </section>
          )}
        </div>
      </section>
      {viewed && <CopyViewer id={viewed} onClose={() => setViewed(null)} />}
    </Shell>
  );
}
