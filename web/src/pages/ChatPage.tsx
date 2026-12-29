// The chat page (port of the old app/web/index.html + chat.js). Differences from the old page:
// - history is replayed without network calls: form and manager cards wait for "Mở lại", and only the
//   conversation's current draft gets Xác nhận/Hủy buttons (plan items W2, W4);
// - a typed question carries the current draft only, never one shown earlier (W2);
// - errors are Vietnamese and a failed turn keeps a "Thử lại" button that resends the same request_id (W3, W6);
// - switching or starting a conversation happens in place.
import { Fragment, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  DELETE_CHAT, deleteQuestion, deleteSession, health, labelSession, listSessionPage, loadHistory, mergeSessions, mergeStep, STOPPED, stopChat,
  uploadAttachment,
  type AnsweredQuestion, type ChatAnswer, type ChatBody, type ClosedDraft, type Compaction, type HistoryEntry, type Session, type TurnStep, type WaitingQuestion,
} from "../api/chat";
import { getProject, type Project } from "../api/projects";
import type { CardContext } from "../cards/types";
import { CompactionDivider } from "../chat/CompactionDivider";
import { questionToRepeat } from "../chat/again";
import { Composer, TASKS, type ComposerHandle } from "../chat/Composer";
import { ConversationList } from "../chat/ConversationList";
import { failureOf } from "../chat/failure";
import { useFollow } from "../chat/follow";
import { Message, type Turn } from "../chat/Message";
import { ModelHint, type Readiness } from "../chat/ModelHint";
import { AUTO, ModelPicker, type ModelChoices } from "../chat/ModelPicker";
import { api } from "../api/client";
import { runChat } from "../chat/runs";
import { chooseSession, currentSession, newId, pendingRequest, takeLaunchQuestion, unsentText } from "../chat/session";
import { stepLabel } from "../chat/Steps";
import { TodayCard } from "../chat/TodayCard";
import { Icons } from "../layout/icons";
import { onMenuKey, useMenu } from "../layout/menu";
import { Shell } from "../layout/Shell";
import { SurfaceSwitch } from "../layout/SurfaceSwitch";
import { NAME_KEY, store } from "../layout/storage";
import { askConfirm, askText, showToast } from "../layout/popup";
import { busyClass } from "../layout/shimmer";

const THINKING = "Đang suy nghĩ…";
// Under the home page's box, one row: questions to try, then work to ask for (the first of the composer's "+" menu).
const SUGGESTIONS = ["Điều kiện xét tốt nghiệp là gì?", "Đọc lịch cá nhân của tôi tuần này"];
const HOME_TASKS = TASKS.slice(0, 3);
const count = new Intl.NumberFormat("vi-VN");
/** Turns of a loaded history rendered at first; MORE more each time the student scrolls near the top. */
export const WINDOW = 60;
export const MORE = 40;
const REVEAL_AT = 200;  // px from the top of the list
const BOT_TOKEN = /\b[0-9]{5,20}:[A-Za-z0-9_-]{20,100}\b/;
const PASSWORD = /(?:mật khẩu|mat khau|password|passwd)\s*[:=]/i;
const MAIL_RESULT: Record<string, string> = {
  connected: "Đã kết nối tài khoản email. Mở lại mẫu đơn/email để xem trước và gửi; thư chỉ được gửi khi bạn bấm «Xác nhận gửi».",
  denied: "Bạn đã không cấp quyền; BK-Agent chưa kết nối tài khoản email.",
  failed: "Chưa kết nối được tài khoản email. Hãy thử lại hoặc dùng nút mở ứng dụng email.",
};

/** Where the student was in the conversation when they opened another page (px from the bottom). */
let lastPlace: { sessionId: string; fromBottom: number } | null = null;

/** The draft an answer leaves waiting (its Xác nhận/Hủy or reminder), or null. */
export function draftOf(answer: ChatAnswer | undefined): string | null {
  const action = (answer?.actions ?? []).find(item => item.type === "confirm_draft" || item.type === "pending_draft");
  return action && "draft_id" in action ? action.draft_id : null;
}

/** The question card an answer leaves waiting (ask_user), or null. */
export function questionOf(answer: ChatAnswer | undefined): WaitingQuestion | null {
  const action = (answer?.actions ?? []).find(item => item.type === "ask_user");
  return action && action.type === "ask_user" ? { question_id: action.question_id, expires_at: action.expires_at, expired: false } : null;
}

/** What became of each draft of a loaded conversation, by draft id: the last answer that says so counts (a draft allowed
 *  before a sign-in is finished by a later turn). */
export function closedOf(entries: HistoryEntry[]): Record<string, ClosedDraft> {
  return Object.fromEntries(entries.flatMap(entry => entry.payload?.closed_draft ? [[entry.payload.closed_draft.draft_id, entry.payload.closed_draft]] : []));
}

function historyTurns(entries: HistoryEntry[]): Turn[] {
  // A hidden question is one the page sent itself to go on after a sign-in («resume»): only its answer shows.
  return entries.flatMap((entry, index): Turn[] => entry.hidden ? [] : [entry.role === "user"
    ? { id: `h${index}`, role: "user", text: entry.text }
    : { id: `h${index}`, role: "assistant", text: entry.text, payload: entry.payload, live: false }]);
}

export function ChatPage() {
  const projectId = useMemo(() => new URLSearchParams(window.location.search).get("project_id"), []);
  // ?session_id= carries the conversation to another address of the app (localhost → 127.0.0.1 for Google sign-in),
  // whose browser storage does not have it.
  // ?new=1 (the desktop window's first page, owner 2026-12-02) opens a new conversation.
  const [sessionId, setSessionId] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    const carried = params.get("session_id");
    if (carried) return chooseSession(projectId, carried);
    return params.get("new") === "1" ? chooseSession(projectId, null) : currentSession(projectId);
  });
  const [turns, setTurns] = useState<Turn[]>([]);
  // False until this conversation's history has answered: the home page is not shown meanwhile, or opening a
  // conversation (a reload, another session) would flash the home page before its messages.
  const [historyReady, setHistoryReady] = useState(false);
  // The oldest turns of a long history are not rendered until the student scrolls up to them (WINDOW, then MORE at a
  // time). Turns already shown stay mounted, so a card's state (a mail being edited) is never lost.
  const [hidden, setHidden] = useState(0);
  /** The «BK-Agent đã tóm tắt … tin cũ» divider: before turn number ``turn`` of the loaded history. */
  const [compaction, setCompaction] = useState<(Compaction & { turn: number }) | null>(null);
  const revealFrom = useRef<number | null>(null);  // distance from the bottom to keep while earlier turns appear
  const [liveDraftId, setLiveDraftId] = useState<string | null>(null);
  const [closedDrafts, setClosedDrafts] = useState<Record<string, ClosedDraft>>({});  // what the closed cards say
  // The agent's question card that still waits (cards/AskUserCard.tsx) and how the last ones closed (GET …/messages).
  const [liveQuestion, setLiveQuestion] = useState<WaitingQuestion | null>(null);
  const [answeredQuestions, setAnsweredQuestions] = useState<Record<string, AnsweredQuestion>>({});
  const [busy, setBusy] = useState(false);
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [sessionsError, setSessionsError] = useState("");
  const [sessionsNext, setSessionsNext] = useState<number | null>(null);  // offset of the next page, null: none
  const [loadingMore, setLoadingMore] = useState(false);
  const [project, setProject] = useState<Project | null>(null);
  const [healthText, setHealthText] = useState<{ text: string; hint?: string; error?: boolean; documents?: number; search?: boolean }>({ text: "Đang kiểm tra hệ thống…" });
  // Google Calendar on the home card: shown once connected, and still shown when its session expired; never connected → hidden.
  const [google, setGoogle] = useState<{ connected: boolean; expired?: boolean } | null>(null);
  const [modelStatus, setModelStatus] = useState<Readiness | null>(null);  // read by the home page's ModelHint
  const titleMenu = useMenu();
  const closeTitleMenu = titleMenu.close;
  const [copyLabel, setCopyLabel] = useState("Sao chép cuộc trò chuyện");
  const [announcement, setAnnouncement] = useState("");
  const busyRef = useRef(false);
  const waiting = useRef<AbortController | null>(null);  // aborts the stream (an upload, or a Dừng the server missed)
  const stopCurrent = useRef<(() => void) | null>(null);  // Dừng / Esc for the turn that is running
  const sessionRef = useRef(sessionId);
  const draftRef = useRef(liveDraftId);
  const questionRef = useRef(liveQuestion);
  const emptyRef = useRef(false);  // no message in this conversation yet
  const counter = useRef(0);
  const messages = useRef<HTMLDivElement>(null);
  const { away, track, toBottom, toTurn, settle, follow } = useFollow(messages);
  const backTo = useRef(lastPlace?.sessionId === sessionId ? lastPlace.fromBottom : 0);
  const returned = useRef(lastPlace?.sessionId === sessionId);  // back from another page, to where they were reading
  const opening = useRef(true);  // the next turns to show are a conversation just opened, not one come back to
  const composer = useRef<ComposerHandle>(null);
  const started = useRef(false);
  const touched = useRef(false);  // something was shown in this conversation before its history arrived
  const [modelChoices, setModelChoices] = useState<ModelChoices | null>(null);
  const [model, setModel] = useState(AUTO);  // this conversation's model (chat/ModelPicker.tsx)
  const modelRef = useRef(model);
  const pickerShown = Boolean(modelChoices?.active && modelChoices.models.length);
  const pickerRef = useRef(pickerShown);  // ask() is memoised: it reads the picker through refs
  modelRef.current = model;
  pickerRef.current = pickerShown;
  sessionRef.current = sessionId;
  draftRef.current = liveDraftId;
  questionRef.current = liveQuestion;
  emptyRef.current = historyReady && !turns.length;

  const nextId = () => `t${++counter.current}`;
  const push = (...added: Turn[]) => { touched.current = true; setTurns(current => [...current, ...added]); };
  const notice = useCallback((text: string) => {
    touched.current = true;
    follow();
    setTurns(current => [...current, { id: `t${++counter.current}`, role: "assistant", text, live: true }]);
  }, [follow]);

  // The first page (50, newest activity first); older ones come with "Xem thêm".
  const refreshSessions = useCallback(() => listSessionPage(projectId)
    .then(page => { setSessions(page.sessions); setSessionsNext(page.nextOffset); setSessionsError(""); })
    .catch(error => setSessionsError((error as Error).message)), [projectId]);
  const loadMoreSessions = () => {
    if (sessionsNext === null || loadingMore) return;
    setLoadingMore(true);
    listSessionPage(projectId, sessionsNext)
      .then(page => { setSessions(current => mergeSessions(current ?? [], page.sessions)); setSessionsNext(page.nextOffset); })
      .catch(error => notice(`Chưa tải thêm được cuộc trò chuyện: ${(error as Error).message}`))
      .finally(() => setLoadingMore(false));
  };
  /** The question card the server still waits on, and the last answers, read again after a turn that may have closed
   *  it in a way the page cannot tell (a typed message, a refused answer). */
  const refreshQuestions = useCallback((session: string) => {
    loadHistory(session, projectId).then(data => {
      if (sessionRef.current !== session) return;
      setLiveQuestion(data.question ?? null);
      setAnsweredQuestions(data.answered_questions ?? {});
    }).catch(() => { /* the cards keep what they show */ });
  }, [projectId]);

  const ask = useCallback(async (question: string, options: {
    file?: File | null; replay?: ChatBody; control?: Pick<ChatBody, "control" | "draft_id" | "draft_hash" | "mcp_call" | "ask_user">;
    /** Show the question even though it is a replay (the conversation's history does not have it). */
    echo?: boolean;
    /** Go on with the waiting work after a sign-in: no message shows, the server saves the question hidden. */
    resume?: boolean;
  } = {}): Promise<boolean> => {
    if (busyRef.current) return false;
    const { file = null, replay, control, echo = false } = options;
    const resume = replay ? Boolean(replay.resume) : Boolean(options.resume);
    if (!replay && !control) {
      if (BOT_TOKEN.test(question)) {
        notice("Không gửi token hay khóa bí mật vào chat.");
        return false;
      }
      if (PASSWORD.test(question)) {
        notice("Hãy nhập mật khẩu trực tiếp trong cửa sổ đăng nhập, thay vì tin nhắn hội thoại.");
        return false;
      }
    }
    busyRef.current = true;
    setBusy(true);
    closeTitleMenu();
    const session = sessionRef.current;
    const typing = nextId();
    if (!replay || !returned.current) follow();  // a stream picked up again on returning to the page leaves the student where they were reading
    if ((!replay || echo) && !resume) push({ id: nextId(), role: "user", text: question + (file ? `\n[Tệp: ${file.name}]` : ""), fresh: true, pressed: Boolean(control) });
    // "Đang suy nghĩ…" until the first step arrives; each step then shows as it starts, named by the server from what
    // this turn does ("Tra cứu quy chế sinh viên: “…”"), not a fixed sentence (owner, 2026-11-30).
    push({ id: typing, role: "typing", text: file ? "Đang đọc nội dung ảnh/tệp…" : THINKING, fresh: true });
    const setTyping = (text: string) => setTurns(current => current.map(turn => (turn.id === typing ? { ...turn, text } : turn)));
    const setDraft = (draft: string) => setTurns(current => current.map(turn => (turn.id === typing ? { ...turn, draft } : turn)));
    const onStep = (step: TurnStep) => {
      setTurns(current => current.map(turn =>
        (turn.id === typing && turn.role === "typing" ? { ...turn, steps: mergeStep(turn.steps ?? [], step) } : turn)));
      if (step.state === "running" && sessionRef.current === session) setAnnouncement(`Bước ${step.id}: ${stepLabel(step)}`);
    };
    const draft = draftRef.current;
    const body: ChatBody = replay ?? {
      question, session_id: session, request_id: newId(),
      ...(projectId ? { project_id: projectId } : {}),
      ...(control ?? (draft ? { draft_id: draft } : {})),
      ...(pickerRef.current ? { model: modelRef.current } : {}),  // the picker's choice, saved by the server
      ...(resume ? { resume: true } : {}),
    };
    let uploaded = false;
    const controller = new AbortController();  // made before the upload, so Dừng also stops an upload
    waiting.current = controller;
    let stopping = false;
    // Dừng asks the server to stop at its next safe point (nothing written yet); the turn then answers "stopped".
    // When the server is not running it (an upload still going, or it already finished) the wait is aborted instead.
    stopCurrent.current = () => {
      if (stopping) return;
      stopping = true;
      setTurns(current => current.map(turn => (turn.id === typing ? { ...turn, stopping: true } : turn)));
      stopChat(body.request_id).then(running => { if (!running) controller.abort(); }).catch(() => controller.abort());
    };
    try {
      if (file && !replay) {
        const result = await uploadAttachment(file, session, projectId, question => askConfirm(question, { title: "Gửi ảnh ra ngoài?", confirmLabel: "Gửi ảnh" }), controller.signal);
        body.attachment_id = result.attachment_id;
        uploaded = true;
        if (result.truncated) {
          showToast(`${file.name} dài quá ${(result.limit ?? 30000).toLocaleString("vi-VN")} ký tự: BK-Agent chỉ đọc phần đầu tệp.`, "info");
        }
        setTyping(result.saved_to_project ? `Đã thêm ${file.name} vào tài liệu dự án. Đang trả lời câu hỏi…`
          : result.timetable ? `Đã đọc file thời khóa biểu${result.timetable.term ? ` kỳ ${result.timetable.term}` : ""} (${result.timetable.classes.toLocaleString("vi-VN")} lớp). Đang trả lời…`
          : THINKING);
      }
      pendingRequest.save(projectId, body);
      const answer = await runChat(body, { onStatus: setTyping, onText: setDraft, onStep }, controller.signal);
      pendingRequest.clear(projectId, body.request_id);
      if (sessionRef.current !== session) return uploaded;  // the student moved to another conversation meanwhile
      if (answer.task_status === "stopped") {
        // Nothing was done or saved, and the open draft stays live. No «Thử lại» (owner, 2026-12-03): the student
        // stopped it, and sends again when they want to.
        setTurns(current => current.filter(turn => turn.id !== typing)
          .concat({ id: nextId(), role: "error", text: answer.answer, stopped: true }));
        return uploaded;
      }
      setTurns(current => current.filter(turn => turn.id !== typing)
        .concat({ id: nextId(), role: "assistant", text: answer.answer, payload: answer, live: true }));
      setLiveDraftId(draftOf(answer));
      const closed = answer.closed_draft;
      if (closed) setClosedDrafts(current => ({ ...current, [closed.draft_id]: closed }));
      const asked = questionOf(answer);
      if (asked) setLiveQuestion(asked);
      else if (questionRef.current || body.ask_user) refreshQuestions(session);
      setAnnouncement(answer.answer);
      refreshSessions();
    } catch (error) {
      pendingRequest.clear(projectId, body.request_id);
      const sent = uploaded || !file;  // an upload that failed keeps the file in the box instead of a retry
      const stopped = (error as Error).message === STOPPED || controller.signal.aborted;
      const failure = failureOf(error as Error, body.request_id);
      const message = stopped && !sent ? "Đã dừng tải tệp lên; tệp và câu hỏi vẫn nằm trong ô soạn tin."
        : stopped
        ? "Đã dừng chờ. BK-Agent có thể vẫn đang xử lý; nếu xong, câu trả lời có trong cuộc trò chuyện này khi bạn mở lại."
        : sent ? failure.text : (error as Error).message;
      setTurns(current => current.filter(turn => turn.id !== typing).concat({
        id: nextId(), role: "error", retry: sent && !stopped && failure.retry && !body.ask_user ? body : undefined, text: message, stopped,
        report: sent && !stopped ? failure.report : undefined,
      }));
      if (body.ask_user) refreshQuestions(session);  // a refused answer: the card opens again if it still waits
    } finally {
      waiting.current = null;
      stopCurrent.current = null;
      busyRef.current = false;
      setBusy(false);
      // Back to the box, unless the student went on elsewhere meanwhile (a pressed button that is gone leaves the body).
      const at = document.activeElement;
      if (!at || at === document.body || at.closest(".composer")) composer.current?.focus();
    }
    return uploaded;
  }, [closeTitleMenu, follow, notice, projectId, refreshSessions, refreshQuestions]);

  // Load the conversation; on the first load also act on what brought the student here (OAuth return, a request
  // interrupted by a reload, the question typed on the project page).
  useEffect(() => {  // the models the picker lists, and this conversation's saved choice
    let current = true;
    setModel(AUTO);
    api<ModelChoices>(`/v1/models/choices?session_id=${encodeURIComponent(sessionId)}`)
      .then(value => { if (current) { setModelChoices(value); setModel(value.chosen ?? AUTO); } })
      .catch(() => { if (current) setModelChoices(null); });
    return () => { current = false; };
  }, [sessionId]);
  useEffect(() => {
    let current = true;
    setTurns([]);
    setHidden(0);
    setHistoryReady(false);
    touched.current = false;
    opening.current = !returned.current;
    follow();
    setLiveDraftId(null);
    setClosedDrafts({});
    setLiveQuestion(null);
    setAnsweredQuestions({});
    setCompaction(null);
    let loaded: HistoryEntry[] = [];
    // Read before the history: a turn left running may finish in between, and its answer is then asked for again.
    const interrupted = pendingRequest.take(projectId);
    loadHistory(sessionId, projectId).then(data => {
      if (!current) return;
      loaded = data.messages;
      // History that arrives after the student already sent something goes before it, never over it.
      const earlier = historyTurns(data.messages);
      setTurns(shown => [...earlier, ...shown]);
      setClosedDrafts(shown => ({ ...closedOf(data.messages), ...shown }));
      const folded = data.compaction?.folded ?? 0;
      setCompaction(data.compaction && folded > 0 && folded < data.messages.length
        ? { ...data.compaction, turn: historyTurns(data.messages.slice(0, folded)).length } : null);
      setHidden(Math.max(0, earlier.length - WINDOW));
      if (!touched.current) {
        setLiveDraftId(data.pending?.draft_id ?? null);
        setLiveQuestion(data.question ?? null);
        setAnsweredQuestions(data.answered_questions ?? {});
      }
    }).catch(() => { /* a new or unknown conversation starts empty */ }).finally(() => {
      if (current) setHistoryReady(true);
      if (!current || started.current) return;
      started.current = true;
      const params = new URLSearchParams(window.location.search);
      const google = params.get("google");
      const mail = params.get("mail");
      if ([...params.keys()].some(key => key !== "project_id")) {
        window.history.replaceState(window.history.state, "", window.location.pathname + (projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""));
      }
      if (mail) notice(MAIL_RESULT[mail] ?? MAIL_RESULT.failed);
      const launch = takeLaunchQuestion(projectId) ?? (projectId ? params.get("question") : null);
      if (google === "connected") ask("Tiếp tục công việc đang chờ", { resume: true });
      else if (google) notice("Chưa kết nối được Google Calendar. Bạn có thể nhắn “kết nối Google” để thử lại.");
      else if (interrupted && interrupted.session_id === sessionId) {
        // A reload during the answer: the history may already end with it (then nothing is resent), or may not have
        // the question yet (then it is shown again above the answer).
        const lastAsked = loaded.map(entry => entry.role).lastIndexOf("user");
        const sameQuestion = lastAsked >= 0 && loaded[lastAsked].text.trim() === interrupted.question.trim();
        if (sameQuestion && loaded.slice(lastAsked + 1).some(entry => entry.role === "assistant")) pendingRequest.clear(projectId, interrupted.request_id);
        else ask(interrupted.question, { replay: interrupted, echo: !sameQuestion });
      }
      else if (launch) ask(launch);
    });
    return () => { current = false; };
  }, [sessionId, projectId, ask, notice, follow]);

  useEffect(() => {
    refreshSessions();
    health().then(data => setHealthText(data.documents
      ? { text: `Sẵn sàng · ${count.format(data.documents)} đoạn quy chế`, documents: data.documents, search: data.search_model }
      : { text: "Chưa có dữ liệu quy chế", error: true, documents: 0 }))
      .catch(() => setHealthText({ text: "Mất kết nối", hint: "Không kết nối được tới BK-Agent trên máy", error: true }));
    // check=true as on the connections page: an old session is refreshed now, so a dead one shows as expired.
    api<{ connected: boolean; expired?: boolean }>("/v1/google/status?check=true").then(setGoogle).catch(() => setGoogle(null));
    if (projectId) {
      getProject(projectId).then(value => { setProject(value); document.title = `${value.name} | BK-Agent`; })
        .catch(() => notice("Không tìm thấy dự án học tập."));
    }
  }, [projectId, refreshSessions, notice]);

  useEffect(() => {
    if (!messages.current) return;
    // A conversation just opened starts at its last question, not at the end of a long answer or past a card's first line.
    const asked = opening.current && !touched.current ? [...messages.current.querySelectorAll<HTMLElement>(".message.user")].pop() : undefined;
    const fromBottom = backTo.current ? toBottom(backTo.current) : asked ? toTurn(asked) : settle();
    if (!turns.length) return;
    backTo.current = 0;
    opening.current = false;
    lastPlace = { sessionId, fromBottom };
  }, [turns, sessionId, settle, toBottom, toTurn]);
  const showEarlier = useCallback(() => {
    const node = messages.current;
    if (revealFrom.current !== null) return;
    revealFrom.current = node ? node.scrollHeight - node.scrollTop : 0;
    setHidden(value => Math.max(0, value - MORE));
  }, []);
  useLayoutEffect(() => {  // earlier turns go above the ones in view, which stay where they were
    const node = messages.current;
    if (node && revealFrom.current !== null) node.scrollTop = node.scrollHeight - revealFrom.current;
    revealFrom.current = null;
  }, [hidden]);
  const onScroll = () => {
    const fromBottom = track();
    if (messages.current && turns.length) lastPlace = { sessionId, fromBottom };
    if (hidden && (messages.current?.scrollTop ?? 0) < REVEAL_AT) showEarlier();
  };

  const switchTo = useCallback((id: string | null) => {
    if (id === sessionRef.current) return;
    if (busyRef.current) {
      showToast("BK-Agent đang trả lời ở cuộc trò chuyện này. Đợi xong hoặc dừng lại rồi chuyển.", "info",
                { label: "Dừng", run: () => stopCurrent.current?.() });
      return;
    }
    returned.current = false;
    if (emptyRef.current) unsentText.park(projectId, sessionRef.current);
    const next = chooseSession(projectId, id);
    if (id === null) unsentText.unpark(projectId, next);
    setSessionId(next);
  }, [projectId]);

  // After a delete (here or in the search dialog): the open conversation that was deleted gives way to a new one.
  const afterDelete = useCallback((id: string) => {
    setSessions(current => current?.filter(item => item.id !== id) ?? current);
    unsentText.save(projectId, id, "");
    if (id === sessionRef.current) setSessionId(chooseSession(projectId, null));
    refreshSessions();
  }, [projectId, refreshSessions]);

  const removeSession = async (item: Session) => {
    if (busyRef.current || !await askConfirm(deleteQuestion(item.title, projectId), DELETE_CHAT)) return;
    try {
      await deleteSession(item.id, projectId);
    } catch (error) {
      notice(`Chưa xóa được cuộc trò chuyện “${item.title}”: ${(error as Error).message}`);
      return;
    }
    afterDelete(item.id);
  };

  /** Save a conversation's title or pin, then read the list again (the server sorts the pinned ones first). */
  const label = async (item: Session, change: { title?: string; pinned?: boolean }) => {
    try {
      await labelSession(item.id, projectId, change);
    } catch (error) {
      showToast(`Chưa lưu được: ${(error as Error).message}`, "error");
      return;
    }
    await refreshSessions();
  };
  const pinSession = (item: Session) => label(item, { pinned: !item.pinned });
  const renameSession = async (item: Session) => {
    const title = await askText("Tên mới (để trống thì lấy lại câu hỏi đầu tiên):", item.title, { title: "Đổi tên cuộc trò chuyện", maxLength: 80 });
    if (title !== null && title.trim() !== item.title) await label(item, { title });
  };

  const ctx: Omit<CardContext, "live"> = useMemo(() => ({
    liveDraftId, closedDrafts, busy, sessionId, liveQuestion, answeredQuestions,
    control: (control, draft, label) => ask(label, { control: { control, draft_id: draft.draft_id, draft_hash: draft.draft_hash ?? undefined } }),
    answerCall: (answer, label) => ask(label, { control: { mcp_call: answer } }),
    answerQuestion: (answer, label) => ask(label, { control: { ask_user: answer } }),
    ask: question => { ask(question); },
  }), [ask, busy, liveDraftId, closedDrafts, sessionId, liveQuestion, answeredQuestions]);

  const stop = useCallback(() => stopCurrent.current?.(), []);
  const insertText = useCallback((text: string) => composer.current?.insert(text), []);
  useEffect(() => {  // Esc stops the running turn (the title menu's own Esc only closes the menu)
    if (!busy) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented && !document.querySelector("dialog[open]")) stop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, stop]);
  const retry = useCallback((body: ChatBody, turnId: string) => {
    setTurns(current => current.filter(item => item.id !== turnId));
    ask(body.question, { replay: body });
  }, [ask]);

  const repeat = busy || liveDraftId || liveQuestion ? null : questionToRepeat(turns);
  const again = useCallback(() => { if (repeat) ask(repeat); }, [ask, repeat]);

  const copyTranscript = async () => {
    const text = turns.filter(turn => turn.role === "user" || turn.role === "assistant")
      .map(turn => `${turn.role === "user" ? "Bạn" : "BK-Agent"}: ${turn.text}`).join("\n\n");
    try { await navigator.clipboard.writeText(text); setCopyLabel("Đã sao chép"); } catch { setCopyLabel("Trình duyệt chặn sao chép"); }
    window.setTimeout(() => { setCopyLabel("Sao chép cuộc trò chuyện"); closeTitleMenu(); }, 1200);
  };

  const saved = sessions?.find(item => item.id === sessionId);
  const title = project?.name ?? saved?.title ?? "Cuộc trò chuyện mới";
  const asked = turns.some(turn => turn.role === "user");
  const home = historyReady && !turns.length;
  // The main chat's home page hides its header (bk-ui.css), so «Mở trên web / trong app» goes to the page's corner.
  const headerHidden = home && !projectId;
  // The given name is the last word of a Vietnamese name ("Nguyễn Văn An" → "An"), set in Cá nhân hóa.
  const givenName = store.get(NAME_KEY, "").trim().split(/\s+/).pop() ?? "";
  const googleMissing = google !== null && !google.connected;  // only Google Calendar reminds
  // router false: the developer's .env models, which this status does not describe (docs/model_settings.md).
  const modelMissing = Boolean(modelStatus?.router && !modelStatus.ready);

  const homeBelow = home && !projectId && (
    <div className="home-below">
      <div className="suggestions" role="group" aria-label="Gợi ý">
        {SUGGESTIONS.map(text => <button key={text} type="button" disabled={busy} onClick={() => insertText(text)}>{text}</button>)}
        {HOME_TASKS.map(item => (
          <button key={item.title} type="button" className="suggestion-task" title={item.hint} disabled={busy} onClick={() => insertText(item.prompt)}>{item.icon}{item.title}</button>
        ))}
      </div>
      {healthText.error && healthText.documents === undefined ? (
        <div className="home-notice" role="status">
          {Icons.warning}
          <p><strong>BK-Agent để ý thấy:</strong> chưa kết nối được ứng dụng local, nên chưa tra cứu được tài liệu. Hãy mở lại app rồi tải lại trang.</p>
          <button type="button" className="mbtn primary" onClick={() => window.location.reload()}>Tải lại trang</button>
        </div>
      ) : googleMissing && (modelMissing ? (
        // Without a model nothing can be asked: that hint comes first, and this waits as a plain line.
        <p className="home-note">Google Calendar chưa kết nối nên lịch cá nhân chưa có nhắc hẹn. <a href="/connections">Kết nối Google Calendar</a></p>
      ) : (
        <div className="home-notice" role="status">
          {Icons.warning}
          <p><strong>BK-Agent để ý thấy:</strong> Google Calendar chưa kết nối, nên lịch cá nhân sẽ không có thông báo nhắc hẹn.</p>
          <a className="mbtn primary" href="/connections">Kết nối Google Calendar</a>
        </div>
      ))}
      {/* «Hôm nay»: the school week, today's events and the next reminders (chat/TodayCard.tsx); not while the app is unreachable. */}
      {!(healthText.error && healthText.documents === undefined) && <TodayCard onInsert={insertText} busy={busy} />}
      <section className="home-card home-system" aria-label="Tình trạng hệ thống">
        <h2>Tình trạng hệ thống</h2>
        <ul className="home-status">
          <li className={healthText.error ? "bad" : healthText.documents ? "good" : ""}>
            <span>Tài liệu quy chế</span><b>{healthText.documents ? "sẵn sàng" : healthText.documents === 0 ? "chưa có dữ liệu" : healthText.error ? "mất kết nối" : "đang kiểm tra…"}</b>
          </li>
          {healthText.search === false && (  // questions are searched by their words alone until it is downloaded
            <li className="bad"><span>Mô hình tìm kiếm</span><b><a href="/welcome">chưa có</a></b></li>
          )}
          {modelStatus?.router && (
            <li className={modelStatus.ready ? "good" : "bad"}>
              <span>Model trả lời</span>
              <b>{modelStatus.ready ? "sẵn sàng" : <a href="/settings/models">{modelStatus.default_is_ollama ? "Ollama chưa sẵn sàng" : "chưa có"}</a>}</b>
            </li>
          )}
          {(google?.connected || google?.expired) && (
            <li className={google.connected ? "good" : "bad"}>
              <span>Google Calendar</span><b>{google.connected ? "đã kết nối" : "hết phiên đăng nhập"}</b>
            </li>
          )}
        </ul>
        <a className="home-card-link" href="/connections"><span>Quản lý kết nối</span><span aria-hidden="true">→</span></a>
      </section>
    </div>
  );

  /** From the top of the page past the sidebar: to the card that waits, or the newest message, or the empty box. */
  const skip = {
    label: liveDraftId || liveQuestion ? "Tới thẻ đang chờ bạn" : turns.length ? "Tới tin nhắn mới nhất" : "Tới ô soạn tin",
    run: () => {
      const last = [...(messages.current?.querySelectorAll<HTMLElement>(".message") ?? [])].pop();
      const target = turns.length ? last?.querySelector<HTMLElement>(".chat-confirm, .chat-ask:not(.is-closed)") ?? last : null;
      if (!target) { composer.current?.focus(); return; }
      target.tabIndex = -1;
      target.focus();
    },
  };

  const sidebar = <>
    <ConversationList sessions={sessions} error={sessionsError} activeId={sessionId} busy={busy}
                      hasMore={sessionsNext !== null} loadingMore={loadingMore} onRetry={() => void refreshSessions()} onMore={loadMoreSessions}
                      onOpen={switchTo} onPin={item => { void pinSession(item); }} onRename={item => { void renameSession(item); }}
                      onDelete={item => { void removeSession(item); }} />
    {/* The status is shown under the student's name (Shell ``status``); a project adds its subject and goal. */}
    {project && <p className="sidebar-note">{`${project.subject || "Dự án học tập"} · ${project.student_goal || "Chưa đặt mục tiêu"}`}</p>}
  </>;

  return (
    <Shell active={projectId ? "/projects" : "/"} projectId={projectId} sidebarExtra={sidebar}
           status={<span className={`app-menu-health${healthText.error ? " error" : ""}`} title={healthText.hint}>
             <span className={busyClass("app-menu-health-text", healthText.text)}>{healthText.text}</span></span>}
           skip={skip}
           onNewChat={() => switchTo(null)} onOpenChat={id => switchTo(id)} onDeletedChat={afterDelete} onInsert={insertText}
           surface={headerHidden && <SurfaceSwitch sessionId={sessionId} busy={busy} />}>
      <section className={`chat-panel${projectId ? " in-project" : ""}${home ? " is-home" : ""}`} aria-label="Trò chuyện tư vấn sinh viên">
        <header className="topbar">
          <div className="chat-title-wrap" ref={titleMenu.wrap}>
            <h1 className="chat-title">
              <button ref={titleMenu.trigger} type="button" aria-haspopup="menu" aria-expanded={titleMenu.open} aria-controls="chat-title-menu"
                      onClick={titleMenu.onTriggerClick} onKeyDown={titleMenu.onTriggerKey}>
                <span>{title}</span>
                <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m6 8 4 4 4-4" /></svg>
              </button>
            </h1>
            <div id="chat-title-menu" ref={titleMenu.menu} className="title-menu" role="menu" aria-label="Tùy chọn cuộc trò chuyện" hidden={!titleMenu.open} onKeyDown={onMenuKey}>
              <button type="button" role="menuitem" onClick={copyTranscript}><span>{copyLabel}</span></button>
              {saved && <>
                <button type="button" role="menuitem" onClick={() => { closeTitleMenu(); void renameSession(saved); }}><span>Đổi tên</span></button>
                <button type="button" role="menuitem" onClick={() => { closeTitleMenu(); void pinSession(saved); }}><span>{saved.pinned ? "Bỏ ghim" : "Ghim lên đầu"}</span></button>
              </>}
              <button type="button" role="menuitem" onClick={() => { closeTitleMenu(); switchTo(null); }}><span>Cuộc trò chuyện mới</span></button>
            </div>
          </div>
          {projectId && <a className="topbar-link" href={`/projects/${encodeURIComponent(projectId)}`}>Tổng quan dự án</a>}
          {!headerHidden && <SurfaceSwitch sessionId={sessionId} busy={busy} />}
        </header>
        <div ref={messages} className="messages" onScroll={onScroll}>
          {!turns.length && !projectId && <ModelHint onStatus={setModelStatus} />}
          {home && (
            <article className={`message assistant welcome${projectId ? " in-project" : ""}`}>
              <div className="avatar">BK</div>
              <div className="bubble">
                {projectId ? <p className="home-greeting">Cùng học trong dự án này nhé. Bạn muốn bắt đầu từ đâu?</p> : <>
                  <h1 className="home-greeting">{givenName ? `Xin chào ${givenName}, hôm nay cần gì?` : "Xin chào! Hôm nay cần gì?"}</h1>
                  <p className="home-lead">Hỏi về quy chế, hoặc nhờ làm một việc: tạo lịch, soạn đơn/email, gửi tài liệu… không cần hỏi chính xác.</p>
                </>}
              </div>
            </article>
          )}
          {hidden > 0 && (
            <button type="button" className="chat-action chat-earlier" onClick={showEarlier}>
              Hiện tin nhắn cũ hơn
            </button>
          )}
          {(hidden ? turns.slice(hidden) : turns).map((turn, index) => (
            <Fragment key={turn.id}>
              {compaction && compaction.turn === index + hidden && compaction.turn > 0 && <CompactionDivider info={compaction} />}
              <Message turn={turn} ctx={ctx} onRetry={retry} onEdit={busy ? undefined : insertText}
                       onAgain={repeat && turn.id === turns[turns.length - 1].id ? again : undefined} />
            </Fragment>
          ))}
        </div>
        {away && !home && (
          <button type="button" className="chat-to-end" onClick={() => { toBottom(); composer.current?.focus(); }}>{Icons.down}Xuống cuối</button>
        )}
        {/* Only the newest answer is read aloud by screen readers, not the whole history again (plan item W8). */}
        <p className="sr-only" role="status" aria-live="polite">{announcement}</p>
        <Composer key={sessionId} ref={composer} projectId={projectId} sessionId={sessionId} busy={busy} onNotice={notice} onStop={stop}
                  placeholder={projectId ? "Hỏi về môn học hoặc tải tài liệu để thêm vào dự án…"
                    : liveQuestion && !liveQuestion.expired ? "Trả lời câu hỏi ở trên, hoặc nhắn điều bạn muốn…"
                    : asked ? "Trả lời BK-Agent…" : "Ví dụ: CPA bao nhiêu thì bị cảnh báo học tập?"}
                  onSend={(question, file) => ask(question, { file })}
                  modelPicker={pickerShown ? <ModelPicker choices={modelChoices} value={model} onChange={setModel} disabled={busy} /> : undefined} />
        {homeBelow}
      </section>
    </Shell>
  );
}
