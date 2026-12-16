import { Component, lazy, Suspense, type ErrorInfo, type ReactNode } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "./layout/Shell";
import { ChatPage } from "./pages/ChatPage";

// Only the chat page is in the first bundle; the settings and project pages are separate chunks loaded when opened
// (their CSS stays in main.tsx, so the cascade order is the same as before). A chunk that fails to load (an old tab
// after a rebuild) falls to ErrorBoundary, which offers a reload.
const SkillsPage = lazy(() => import("./skills/SkillsPage").then(m => ({ default: m.SkillsPage })));
const McpPage = lazy(() => import("./mcp/McpPage").then(m => ({ default: m.McpPage })));
const ConnectionsPage = lazy(() => import("./pages/ConnectionsPage").then(m => ({ default: m.ConnectionsPage })));
const GoogleSetupPage = lazy(() => import("./pages/GoogleSetupPage").then(m => ({ default: m.GoogleSetupPage })));
const ModelSettingsPage = lazy(() => import("./pages/ModelSettingsPage").then(m => ({ default: m.ModelSettingsPage })));
const PersonalizationPage = lazy(() => import("./pages/PersonalizationPage").then(m => ({ default: m.PersonalizationPage })));
const ProjectsPage = lazy(() => import("./pages/ProjectsPage").then(m => ({ default: m.ProjectsPage })));
const ProjectHomePage = lazy(() => import("./pages/ProjectHomePage").then(m => ({ default: m.ProjectHomePage })));

// Pages move here one by one (Phase 6 of docs/improvement_plan.md): F1 Skills, F2 Connections, F3 Projects (done),
// F4 Chat; since F5 they are served at the site root, and the old pages were removed in F7.
export function App() {
  return (
    <ErrorBoundary>
    <BrowserRouter>
      <Suspense fallback={<p className="sr-only" role="status">Đang tải trang…</p>}>
      <Routes>
        <Route path="/" element={<ChatPage />} />
        <Route path="/skills" element={<SkillsPage />} />
        <Route path="/mcp" element={<McpPage />} />
        <Route path="/connections" element={<ConnectionsPage />} />
        <Route path="/connections/google" element={<GoogleSetupPage />} />
        <Route path="/settings/models" element={<ModelSettingsPage />} />
        <Route path="/settings/personal" element={<PersonalizationPage />} />
        <Route path="/projects" element={<ProjectsPage />} />
        <Route path="/projects/:projectId" element={<ProjectHomePage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
    </BrowserRouter>
    </ErrorBoundary>
  );
}

function NotFound() {
  return (
    <Shell active="/" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content">
          <div className="connections-heading">
            <div>
              <h1>Không tìm thấy trang</h1>
              <p>Địa chỉ này không có trong BK-Agent. <a href="/">Quay về trò chuyện</a>.</p>
            </div>
          </div>
        </div>
      </section>
    </Shell>
  );
}

/** A render error shows a way back instead of a blank page (the conversation itself is kept by the server). */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error(error, info.componentStack); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="app-error" role="alert">
        <h1>Trang gặp lỗi khi hiển thị</h1>
        <p>Cuộc trò chuyện và dữ liệu của bạn vẫn được lưu trên máy. Hãy tải lại trang.</p>
        <p><button type="button" onClick={() => window.location.reload()}>Tải lại trang</button> hoặc <a href="/">quay về trò chuyện</a>.</p>
      </main>
    );
  }
}
