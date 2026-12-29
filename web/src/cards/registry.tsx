// One card per action type the server can send (app/schemas.py ChatAction). The mapped type makes a new server
// action a type error here until it has a card; ActionCard renders history replays without network calls.
import { memo, useState } from "react";
import { api, ApiError, json } from "../api/client";
import type { ActionType, ChatAction } from "../api/chat";
import { loopbackChat } from "../chat/session";
import { startOAuth, type ConnectResult } from "../desktop";
import { AskUserCard } from "./AskUserCard";
import { ConfirmCard, PendingDraftNote } from "./ConfirmCard";
import { FileChangesCard, FileChangesDoneCard } from "./FileChangesCard";
import { AllowFilesCard, FileCopyCard } from "./FileCopyCard";
import { ManagerCard } from "./ManagerCard";
import { McpCallCard } from "./McpCallCard";
import { MessageDraftCard } from "./MessageDraftCard";
import { RequestCard } from "./RequestCard";
import { RouteMapCard } from "./RouteMapCard";
import { RouteOriginPicker } from "./RouteOriginPicker";
import { ScriptRunCard } from "./ScriptRunCard";
import { TimetableOptionsCard } from "./TimetableOptionsCard";
import type { CardContext, CardProps, CardSpec } from "./types";

function SkillBadge({ action }: CardProps<"builtin_skill">) {
  return <small className="chat-skill-badge">Tích hợp: {action.skill_id}</small>;
}
function UserSkillBadge({ action }: CardProps<"user_skill">) {
  return <small className="chat-skill-badge">Skill: {action.skill_ids.join(", ")}</small>;
}
function ConnectGoogle({ action, ctx }: CardProps<"connect_google">) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [moveTo, setMoveTo] = useState<string | null>(null);
  const connect = async () => {
    setBusy(true);
    try {
      await startOAuth(await api<ConnectResult>("/v1/google/connect", json({ return_to: "/" })));
    } catch (cause) {
      setError((cause as Error).message);
      setMoveTo(cause instanceof ApiError && cause.status === 409 ? loopbackChat(ctx.sessionId) : null);
      setBusy(false);
    }
  };
  return <>
    <button type="button" className="chat-action primary" disabled={busy} onClick={connect}>{action.label || "Đăng nhập Google để tiếp tục"}</button>
    {error && <p className="chat-request-status" role="status">{error}</p>}
    {moveTo && <a className="chat-action" href={moveTo}>Mở cuộc trò chuyện này tại 127.0.0.1</a>}
  </>;
}
/** The replies an answer asks for ("nhắn “vẫn tạo”"), as buttons: a press sends that text as the next message.
 *  Usable once, and only on an answer that arrived in this visit: a replayed one may no longer apply, so it only says
 *  what was offered. */
function QuickReplies({ action, ctx }: CardProps<"quick_replies">) {
  const [sent, setSent] = useState<string | null>(null);
  if (!ctx.live) return <p className="chat-quick-past">Đã gợi ý: {action.options.map(option => option.label).join(" · ")}</p>;
  return (
    <div className="chat-quick-replies" role="group" aria-label="Trả lời nhanh">
      {action.options.map(option => (
        <button key={option.message} type="button" className="chat-action"
          disabled={sent !== null || ctx.busy} aria-pressed={sent === option.message}
          onClick={() => { setSent(option.message); ctx.ask(option.message); }}>
          {option.label}
        </button>
      ))}
    </div>
  );
}
/** A file the app builds on this computer (the class timetable .ics): a plain download link, which the desktop window
 *  saves through its own Save dialog (desktop.ts). Only the app's own /v1/ routes, as the server schema allows. */
function FileDownload({ action }: CardProps<"file_download">) {
  if (!action.url.startsWith("/v1/")) return null;
  return <a className="chat-action primary" href={action.url} download={action.filename}>{action.label}</a>;
}
function SetupGoogle({ action }: CardProps<"setup_google">) {
  return <a className="chat-action primary" href={action.url || "/connections/google"} target="_blank" rel="noopener">{action.label}</a>;
}

export const CARDS: { [T in ActionType]: CardSpec<T> } = {
  builtin_skill: { Card: SkillBadge, replay: "interactive" },
  user_skill: { Card: UserSkillBadge, replay: "interactive" },
  student_request_form: { Card: RequestCard, replay: "static", summary: () => "Thẻ soạn đơn/email" },
  // Replayed: «Mở lại» shows the text and mailto only (MailSendBox needs ctx.live).
  student_message_draft: { Card: MessageDraftCard, replay: "static", summary: () => "Email soạn sẵn" },
  builtin_manager: { Card: ManagerCard, replay: "static", summary: () => "Thẻ quản lý" },
  connect_google: { Card: ConnectGoogle, replay: "interactive" },
  setup_google: { Card: SetupGoogle, replay: "interactive" },
  confirm_draft: { Card: ConfirmCard, replay: "interactive" },   // live only while it is the current draft
  pending_draft: { Card: PendingDraftNote, replay: "interactive" },
  quick_replies: { Card: QuickReplies, replay: "interactive" },  // disabled when replayed (ctx.live false)
  route_map: { Card: RouteMapCard, replay: "static", summary: () => "Bản đồ dẫn đường" },  // the image loads on Mở lại
  route_origin_picker: { Card: RouteOriginPicker, replay: "static", summary: () => "Bản đồ chọn nơi đang đứng" },
  script_run: { Card: ScriptRunCard, replay: "interactive" },  // replayed: shown without buttons (ctx.live false)
  file_download: { Card: FileDownload, replay: "interactive" },  // a link; the file is built when it is pressed
  mcp_call: { Card: McpCallCard, replay: "interactive" },  // replayed: shown without buttons (ctx.live false)
  ask_user: { Card: AskUserCard, replay: "interactive" },  // live while it is ctx.liveQuestion, even replayed
  file_changes: { Card: FileChangesCard, replay: "interactive" },  // replayed: the changes without buttons
  file_changes_done: { Card: FileChangesDoneCard, replay: "interactive" },
  file_copy: { Card: FileCopyCard, replay: "interactive" },  // the app keeps the copy for 30 days; loaded when it is opened
  allow_files: { Card: AllowFilesCard, replay: "interactive" },  // replayed: a link to the settings page
  timetable_options: { Card: TimetableOptionsCard, replay: "interactive" },  // everything is in the action
};

/** The card of one action; a "static" card replayed from history waits for "Mở lại" before it loads anything. */
// Memoised (web goal 10): re-renders only when its props change.
export const ActionCard = memo(function ActionCard({ action, ctx }: { action: ChatAction; ctx: CardContext }) {
  const spec = CARDS[action.type] as CardSpec<ActionType> | undefined;
  const [reopened, setReopened] = useState(false);
  if (!spec) return null;  // an action type newer than this page: skip it rather than break the answer
  const { Card } = spec;
  if (spec.replay === "static" && !ctx.live && !reopened) {
    return (
      <p className="chat-card-replay">
        <span>{spec.summary?.(action as never) ?? "Thẻ"} (đã đóng)</span>
        <button type="button" className="chat-action" onClick={() => setReopened(true)}>Mở lại</button>
      </p>
    );
  }
  return <Card action={action as never} ctx={ctx} />;
});
