// «BK-Agent đã tóm tắt N tin cũ»: where the conversation's older messages were folded into its summary (docs/memory.md §1;
// OpenClaw's "Context compacted" divider). Messages above it stay in the history; the models read their summary.
// How much it saved is only in the tooltip: a student does not count tokens.
import type { Compaction } from "../api/chat";

const number = (value: number) => value.toLocaleString("vi-VN");

export function CompactionDivider({ info }: { info: Compaction }) {
  const saved = info.tokens_before > 0 ? Math.round(100 * (1 - info.tokens_after / info.tokens_before)) : 0;
  return (
    <div className="compaction-divider" role="separator"
         title={"Các tin phía trên vẫn ở đây; BK-Agent đọc bản tóm tắt của chúng thay cho toàn văn."
           + (saved > 0 ? ` Khoảng ${number(info.tokens_before)} → ${number(info.tokens_after)} token (−${saved}%).` : "")}>
      <span>BK-Agent đã tóm tắt {number(info.messages)} tin cũ</span>
    </div>
  );
}
