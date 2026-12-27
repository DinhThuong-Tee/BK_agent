// The agent stopped to ask the student (app/core/agent/questions.py, docs/ask_user.md): 1–4 questions, each a choice
// (single or multiple), text, a number or yes/no. Every choice question (yes/no too) is the same list: one row per
// choice with a round mark (one answer) or a square one (several), and a last row «Khác…» for the student's own
// words; a row without a mark is a button that sends at once (below); text and number are a box. The whole card can be skipped («Bỏ qua»). Gửi sends a chat turn with ask_user {question_id, answers}; the run goes on
// with that answer. One question of one choice (or yes/no) sends on the press itself: its rows
// are plain buttons, without the round mark that means «chosen, not sent yet».
//
// Only the card the conversation still waits on (ctx.liveQuestion, from the answer or GET …/messages) takes an
// answer, so a reloaded page shows it waiting; any other card is read only, with the answer it got
// (ctx.answeredQuestions) or why it closed. A card never sends twice: it turns read only as soon as it sends.
import { memo, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { AskQuestion, QuestionAnswer } from "../api/chat";
import type { CardProps } from "./types";

type Draft = { value: QuestionAnswer["value"]; other: string; otherOpen: boolean; text: string };
const EMPTY: Draft = { value: null, other: "", otherOpen: false, text: "" };
const YES = "Đồng ý";
const NO = "Không";

type Choice = { label: string; value: QuestionAnswer["value"]; recommended?: boolean; description?: string | null };
/** The rows of a choice question: its options, or Đồng ý / Không for a yes/no one; null for text and number. */
function choices(question: AskQuestion): Choice[] | null {
  if (question.type === "confirm") return [{ label: YES, value: true }, { label: NO, value: false }];
  if (question.type !== "single_choice" && question.type !== "multi_choice") return null;
  return (question.options ?? []).map(option => ({ ...option, value: option.label }));
}

/** How a row answers: ``send`` sends on the press (no mark), ``radio`` chooses one, ``checkbox`` several. */
type Kind = "send" | "radio" | "checkbox";

/** One row of the list every choice question uses: its mark, the label, «Nên chọn», the description; ``children`` go
 *  under it (the «Khác…» box). ``tab``: false for the rows of a radio group that the arrow keys reach instead of Tab. */
function Row({ kind, own = false, tab = true, chosen, disabled, focus, label, recommended, description, onPress, children }: {
  kind: Kind; own?: boolean; tab?: boolean; chosen: boolean; disabled: boolean; focus?: (node: HTMLElement | null) => void; label: string;
  recommended?: boolean; description?: string | null; onPress: () => void; children?: ReactNode;
}) {
  return (
    <div className={`chat-ask-row${chosen ? " is-chosen" : ""}${kind === "send" ? " is-send" : ""}`}>
      <button type="button" {...(kind === "send" ? (own ? { "aria-expanded": chosen } : {}) : { role: kind, "aria-checked": chosen })}
              tabIndex={tab ? undefined : -1} data-own={own || undefined} disabled={disabled} ref={focus}
              className="chat-ask-option" onClick={onPress}>
        {kind !== "send" && <span className={`chat-ask-mark ${kind === "checkbox" ? "is-check" : "is-radio"}`} aria-hidden="true" />}
        <span className="chat-ask-text">
          <span><strong>{label}</strong>{recommended && <em className="chat-ask-recommended">Nên chọn</em>}</span>
          {description && <small>{description}</small>}
        </span>
      </button>
      {children}
    </div>
  );
}

/** The arrow keys in a radio group: to the next row, which is then chosen. «Khác…» is only reached (Space opens it): its
 *  box would take the focus out of the group. */
function onRadioKey(event: KeyboardEvent<HTMLElement>) {
  const step = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : event.key === "ArrowUp" || event.key === "ArrowLeft" ? -1 : 0;
  const rows = [...event.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]:not(:disabled)')];
  const at = rows.indexOf(event.target as HTMLElement);  // -1 in the «Khác…» box, where the arrows move its caret
  if (!step || at < 0) return;
  event.preventDefault();
  const next = rows[(at + step + rows.length) % rows.length];
  next.focus();
  if (!next.dataset.own && next.getAttribute("aria-checked") !== "true") next.click();
}

const sendsOnPress = (questions: AskQuestion[]) =>
  questions.length === 1 && (questions[0].type === "single_choice" || questions[0].type === "confirm");

/** The answer of one question as sent, or null when nothing was given; an error message when it does not fit. */
export function answerOf(question: AskQuestion, draft: Draft): QuestionAnswer | null | string {
  const other = draft.otherOpen ? draft.other.trim() : "";
  let value: QuestionAnswer["value"] = null;
  if (question.type === "text") value = draft.text.trim() || null;
  else if (question.type === "number") {
    if (draft.text.trim()) {
      const number = Number(draft.text.replace(",", "."));
      if (!Number.isFinite(number)) return "Hãy nhập một số.";
      if ((question.min ?? -Infinity) > number || (question.max ?? Infinity) < number) return `Hãy nhập số ${bounds(question)}.`;
      value = number;
    }
  } else if (question.type === "multi_choice") value = Array.isArray(draft.value) && draft.value.length ? draft.value : null;
  else value = draft.value ?? null;
  if (value === null && !other) return question.required ? "Câu này cần câu trả lời." : null;
  return { ...(value !== null ? { value } : {}), ...(other ? { other } : {}) };
}

function bounds(question: AskQuestion): string {
  if (question.min != null && question.max != null) return `từ ${question.min} đến ${question.max}`;
  if (question.min != null) return `từ ${question.min} trở lên`;
  return question.max != null ? `tối đa ${question.max}` : "";
}

/** The answer in words: the chat turn's text and the read-only card. */
export function said(answer: QuestionAnswer | undefined): string {
  if (!answer || (answer.value == null && !answer.other)) return "Không trả lời";
  const value = answer.value;
  const shown = value === true ? YES : value === false ? NO : Array.isArray(value) ? value.join(", ") : value == null ? "" : String(value);
  return [shown, answer.other].filter(Boolean).join(" · ") || "Không trả lời";
}

function labelOf(questions: AskQuestion[], answers: Record<string, QuestionAnswer>): string {
  if (questions.length === 1) return said(answers[questions[0].id]);
  return questions.map(question => `${question.header || question.question}: ${said(answers[question.id])}`).join("\n");
}

const CLOSED: Record<string, string> = {
  skipped: "Bạn đã bỏ qua câu hỏi; BK-Agent tự chọn mặc định và nói rõ trong câu trả lời.",
  message: "Bạn đã trả lời bằng tin nhắn.",
  timed_out: "Câu hỏi đã hết hạn trước khi được trả lời.",
};

export const AskUserCard = memo(function AskUserCard({ action, ctx }: CardProps<"ask_user">) {
  const questions = action.questions;
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [sent, setSent] = useState<{ answers: Record<string, QuestionAnswer>; skipped: boolean } | null>(null);
  const [error, setError] = useState("");
  const first = useRef<HTMLElement | null>(null);
  const recorded = ctx.answeredQuestions[action.question_id];
  const waiting = ctx.liveQuestion?.question_id === action.question_id && !sent;
  const expired = waiting && (ctx.liveQuestion!.expired || Date.now() >= Date.parse(action.expires_at));
  const open = waiting && !expired;
  useEffect(() => { if (open && ctx.live) first.current?.focus(); }, [open, ctx.live]);
  // Read again after a refused answer (expired, not valid): a card the server still waits on opens again.
  const live = ctx.liveQuestion;
  useEffect(() => { if (live?.question_id === action.question_id) setSent(null); }, [live, action.question_id]);

  const draft = (id: string) => drafts[id] ?? EMPTY;
  const update = (id: string, change: Partial<Draft>) => {
    setError("");
    setDrafts(current => ({ ...current, [id]: { ...(current[id] ?? EMPTY), ...change } }));
  };
  const send = (answers: Record<string, QuestionAnswer>, skipped = false) => {
    setSent({ answers, skipped });
    ctx.answerQuestion({ question_id: action.question_id, ...(skipped ? { skipped: true } : { answers }) },
                       skipped ? "Bỏ qua câu hỏi" : labelOf(questions, answers));
  };
  const submit = (override?: Record<string, Draft>) => {
    const answers: Record<string, QuestionAnswer> = {};
    for (const question of questions) {
      const result = answerOf(question, override?.[question.id] ?? draft(question.id));
      if (typeof result === "string") {
        setError(`${question.header || question.question}: ${result}`);
        return;
      }
      if (result) answers[question.id] = result;
    }
    send(answers);
  };
  const press = (question: AskQuestion, value: QuestionAnswer["value"]) => {
    if (sendsOnPress(questions)) {
      submit({ [question.id]: { ...EMPTY, value } });
      return;
    }
    update(question.id, { value: draft(question.id).value === value ? null : value, otherOpen: false });
  };
  const enter = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  const shown = sent ?? (recorded?.status === "answered" ? { answers: recorded.answers, skipped: false } : null);
  if (!open) {
    const note = sent?.skipped ? CLOSED.skipped
      : sent ? null
      : recorded ? (recorded.status === "answered" ? null : CLOSED[recorded.status])
      : expired ? "Câu hỏi đã hết hạn. Bạn có thể trả lời bằng tin nhắn ở ô bên dưới."
      : "Câu hỏi này đã đóng.";
    return (
      <section className="chat-ask is-closed" aria-label="Câu hỏi của BK-Agent (đã đóng)">
        <ol className="chat-ask-list">
          {questions.map(question => (
            <li key={question.id}>
              {question.header && <span className="chat-ask-header">{question.header}</span>}
              <p className="chat-ask-question">{question.question}</p>
              {shown && !shown.skipped && <p className="chat-ask-answer"><span aria-hidden="true">→ </span>{said(shown.answers[question.id])}</p>}
            </li>
          ))}
        </ol>
        {note && <p className="chat-confirm-note" role="status">{note}</p>}
      </section>
    );
  }

  return (
    <section className="chat-ask" aria-label="Câu hỏi của BK-Agent">
      <p className="chat-ask-waiting" role="status"><span className="chat-ask-dot" aria-hidden="true" />BK-Agent đang chờ bạn trả lời</p>
      <ol className="chat-ask-list">
        {questions.map((question, index) => {
          const current = draft(question.id);
          const refFirst = index === 0 ? (node: HTMLElement | null) => { first.current = node; } : undefined;
          const titleId = `${action.question_id}-${question.id}`;
          const kind: Kind = question.type === "multi_choice" ? "checkbox" : sendsOnPress(questions) ? "send" : "radio";
          const none = current.value === null && !current.otherOpen;  // nothing chosen: Tab reaches the first row
          return (
            <li key={question.id} aria-labelledby={titleId}>
              {question.header && <span className="chat-ask-header">{question.header}</span>}
              <p className="chat-ask-question" id={titleId}>{question.question}{!question.required && <small> (không bắt buộc)</small>}</p>
              {choices(question) && (
                <div className="chat-ask-options" role={kind === "radio" ? "radiogroup" : "group"} aria-labelledby={titleId}
                     onKeyDown={kind === "radio" ? onRadioKey : undefined}>
                  {choices(question)!.map((option, optionIndex) => {
                    const chosen = question.type === "multi_choice"
                      ? Array.isArray(current.value) && current.value.includes(option.label)
                      : current.value === option.value;
                    return (
                      <Row key={option.label} kind={kind} tab={kind !== "radio" || chosen || (none && optionIndex === 0)} chosen={chosen} disabled={ctx.busy}
                           focus={optionIndex === 0 ? refFirst : undefined} label={option.label}
                           recommended={option.recommended} description={option.description}
                           onPress={() => {
                             if (question.type !== "multi_choice") { press(question, option.value); return; }
                             const list = Array.isArray(current.value) ? current.value : [];
                             update(question.id, { value: chosen ? list.filter(item => item !== option.label) : [...list, option.label] });
                           }} />
                    );
                  })}
                  {/* «Khác…»: the student's own words, a row of the same list; its box opens in place. */}
                  <Row kind={kind} own tab={kind !== "radio" || current.otherOpen} chosen={current.otherOpen} disabled={ctx.busy} label="Khác…"
                       onPress={() => update(question.id, question.type === "multi_choice" ? { otherOpen: !current.otherOpen }
                                                          : { otherOpen: true, value: null })}>
                    {current.otherOpen && (
                      <input className="chat-ask-input chat-ask-other" aria-label={`Câu trả lời khác cho: ${question.question}`}
                             autoFocus disabled={ctx.busy} maxLength={1000} placeholder="Gõ câu trả lời của bạn…"
                             value={current.other} onChange={event => update(question.id, { other: event.target.value })} onKeyDown={enter} />
                    )}
                  </Row>
                </div>
              )}
              {(question.type === "text" || question.type === "number") && (
                <input className="chat-ask-input" aria-labelledby={titleId} disabled={ctx.busy} ref={refFirst}
                       type={question.type === "number" ? "number" : "text"} inputMode={question.type === "number" ? "decimal" : undefined}
                       min={question.min ?? undefined} max={question.max ?? undefined} step="any" maxLength={1000}
                       placeholder={question.placeholder ?? (question.type === "number" && bounds(question) ? `Số ${bounds(question)}` : "Nhập câu trả lời…")}
                       value={current.text} onChange={event => update(question.id, { text: event.target.value })} onKeyDown={enter} />
              )}
            </li>
          );
        })}
      </ol>
      {error && <p className="chat-ask-error" role="alert">{error}</p>}
      <div className="chat-confirm-actions">
        {(!sendsOnPress(questions) || draft(questions[0].id).otherOpen) && (
          <button type="button" className="chat-action primary chat-confirm-yes" disabled={ctx.busy} onClick={() => submit()}>Gửi</button>
        )}
        <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => send({}, true)}>Bỏ qua</button>
      </div>
    </section>
  );
});
