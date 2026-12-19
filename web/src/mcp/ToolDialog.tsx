// The popup of one MCP tool: the list on the MCP page shows only a tool's name, «Sửa» / «＋ Thêm tool» open this
// modal <dialog> with the whole tool (ToolEditor), «Xem» of a tool outside the app opens it with its description and
// input schema, «Xem» of a tool of mcp_servers with ToolDetails. Escape, × and «Hủy» close it.
import { useEffect, useRef, type ReactNode } from "react";

export function ToolDialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal?.();
    return () => node?.close?.();
  }, []);
  return (
    <dialog ref={dialog} className="bk-dialog mcp-tool-dialog" aria-labelledby="mcp-tool-dialog-title"
            onClose={onClose} onCancel={event => { event.preventDefault(); onClose(); }}>
      <div className="bk-dialog-head">
        <h2 id="mcp-tool-dialog-title">{title}</h2>
        <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={onClose}>×</button>
      </div>
      {children}
    </dialog>
  );
}
