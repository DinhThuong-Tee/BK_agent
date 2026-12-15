import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { installDesktopLinks } from "./desktop";
// The stylesheets of the claude.ai-style layout (styles.css: light; theme-tokens.css: the --c-* tokens and the dark
// theme), then the page and card styles.
import "./styles/styles.css";
import "./styles/theme-tokens.css";
import "./styles/project-home.css";
import "./styles/student_requests.css";
import "./styles/route-map.css";
import "./chat/chat.css";
// Giao diện BK (trang chủ, thanh bên trắng, khung câu trả lời): nạp cuối để đè lên các lớp trên.
import "./styles/bk-ui.css";

installDesktopLinks();  // no-op outside the BK-Agent desktop window

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
