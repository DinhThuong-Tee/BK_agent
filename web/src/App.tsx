import { Component, lazy, Suspense, useEffect, useLayoutEffect, type ErrorInfo, type ReactNode } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { installNavigation } from "./layout/navigate";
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
const SchoolUpdatesPage = lazy(() => import("./pages/SchoolUpdatesPage").then(m => ({ default: m.SchoolUpdatesPage })));
const AppPage = lazy(() => import("./pages/AppPage").then(m => ({ default: m.AppPage })));
const PersonalizationPage = lazy(() => import("./pages/PersonalizationPage").then(m => ({ default: m.PersonalizationPage })));
const FilesPage = lazy(() => import("./pages/FilesPage").then(m => ({ default: m.FilesPage })));
const WelcomePage = lazy(() => import("./pages/WelcomePage").then(m => ({ default: m.WelcomePage })));
const ProjectsPage = lazy(() => import("./pages/ProjectsPage").then(m => ({ default: m.ProjectsPage })));
const ProjectHomePage = lazy(() => import("./pages/ProjectHomePage").then(m => ({ default: m.ProjectHomePage })));

// Pages move here one by one (Phase 6 of docs/lich_su/improvement_plan.md): F1 Skills, F2 Connections, F3 Projects (done),
// F4 Chat; since F5 they are served at the site root, and the old pages were removed in F7.
export function App() {
  return (
    <ErrorBoundary>
    {/* v7_startTransition: the page in view stays until the next one's chunk has loaded, no blank page between. */}
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Suspense fallback={<p className="sr-only" role="status">Đang tải trang…</p>}>
      <Pages />
      </Suspense>
    </BrowserRouter>
    </ErrorBoundary>
  );
}

const TITLE = document.title;

/** The routes. Each move mounts its page anew (the key): pages read their address once, as when every move reloaded. */
function Pages() {
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => installNavigation(to => navigate(to)), [navigate]);
  useLayoutEffect(() => {  // before the new page's own effects, which may set a title (a project's name)
    document.title = TITLE;
    window.scrollTo?.(0, 0);
  }, [location.key]);
  return (
      <Routes key={location.key}>
        <Route path="/" element={<ChatPage />} />
        <Route path="/welcome" element={<WelcomePage />} />
        <Route path="/skills" element={<SkillsPage />} />
        <Route path="/mcp" element={<McpPage />} />
        <Route path="/connections" element={<ConnectionsPage />} />
        <Route path="/connections/google" element={<GoogleSetupPage />} />
        <Route path="/settings/models" element={<ModelSettingsPage />} />
        <Route path="/settings/personal" element={<PersonalizationPage />} />
        <Route path="/settings/app" element={<AppPage />} />
        <Route path="/settings/files" element={<FilesPage />} />
        <Route path="/settings/school" element={<SchoolUpdatesPage />} />
        <Route path="/projects" element={<ProjectsPage />} />
        <Route path="/projects/:projectId" element={<ProjectHomePage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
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
