import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { installDesktopLinks } from "./desktop";
import { installUnsaved } from "./layout/unsaved";
// The styles of the lazily loaded Skills and MCP pages, here rather than in the pages so they keep their place before
// the layout styles below (bk-ui.css overrides some of their rules; a lazy chunk's CSS would land after it).
import "./skills/skills.css";
import "./mcp/mcp.css";
// The stylesheets of the claude.ai-style layout (styles.css: light; theme-tokens.css: the --c-* tokens and the dark
// theme), then the page and card styles.
import "./styles/styles.css";
import "./styles/theme-tokens.css";
import "./styles/project-home.css";
import "./styles/student_requests.css";
import "./styles/route-map.css";
import "./styles/timetable.css";
import "./chat/chat.css";
// Giao diện BK (trang chủ, thanh bên trắng, khung câu trả lời): nạp cuối để đè lên các lớp trên.
import "./styles/bk-ui.css";
// Phần thêm (bước có thời gian, thẻ duyệt, Ctrl+K, «Hôm nay», Nguồn ghim, cỡ chữ): sau bk-ui.css để đè lên nó.
import "./styles/bk-extras.css";
// Danh sách nơi cung cấp model và màn hình lần đầu: dùng lại các lớp .model-* ở trên.
import "./styles/setup.css";
// Tệp trên máy: thẻ bản sửa và thẻ thay đổi tệp trong chat, cửa sổ xem bản sửa, trang cài đặt.
import "./styles/computer-files.css";

installDesktopLinks();  // no-op outside the BK-Agent desktop window
installUnsaved();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
