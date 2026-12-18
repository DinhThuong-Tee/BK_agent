// The agent stopped to ask the student (app/core/agent/questions.py, docs/ask_user.md): 1–4 questions, each a choice
// (single or multiple), text, a number or yes/no. Every question can take the student's own words («Khác…») and the
// whole card can be skipped («Bỏ qua»). Gửi sends a chat turn with ask_user {question_id, answers}; the run goes on
// with that answer. One question of one choice (or yes/no) sends on the press itself.
//
// Only the card the conversation still waits on (ctx.liveQuestion, from the answer or GET …/messages) takes an
// answer, so a reloaded page shows it waiting; any other card is read only, with the answer it got
// (ctx.answeredQuestions) or why it closed. A card never sends twice: it turns read only as soon as it sends.
import { memo, useEffect, useRef, useState, type KeyboardEvent } from "react";
import type { AskQuestion, QuestionAnswer } from "../api/chat";
import type { CardProps } from "./types";

type Draft = { value: QuestionAnswer["value"]; other: string; otherOpen: boolean; text: string };
const EMPTY: Draft = { value: null, other: "", otherOpen: false, text: "" };
const YES = "Đồng ý";
const NO = "Không";

const isChoice = (question: AskQuestion) => question.type === "single_choice" || question.type === "multi_choice";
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
    update(question.id, { value: draft(question.id).value === value ? null : value });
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
          return (
            <li key={question.id} aria-labelledby={titleId}>
              {question.header && <span className="chat-ask-header">{question.header}</span>}
              <p className="chat-ask-question" id={titleId}>{question.question}{!question.required && <small> (không bắt buộc)</small>}</p>
              {isChoice(question) && (
                <div className="chat-ask-options" role="group" aria-labelledby={titleId}>
                  {question.options!.map((option, optionIndex) => {
                    const chosen = question.type === "multi_choice"
                      ? Array.isArray(current.value) && current.value.includes(option.label)
                      : current.value === option.label;
                    if (question.type === "multi_choice") {
                      return (
                        <label key={option.label} className={`chat-ask-option${chosen ? " is-chosen" : ""}`}>
                          <input type="checkbox" checked={chosen} disabled={ctx.busy}
                                 ref={optionIndex === 0 ? refFirst : undefined}
                                 onChange={() => {
                                   const list = Array.isArray(current.value) ? current.value : [];
                                   update(question.id, { value: chosen ? list.filter(item => item !== option.label) : [...list, option.label] });
                                 }} />
                          <span><strong>{option.label}</strong>{option.recommended && <em className="chat-ask-recommended">Nên chọn</em>}
                            {option.description && <small>{option.description}</small>}</span>
                        </label>
                      );
                    }
                    return (
                      <button key={option.label} type="button" className={`chat-ask-option${chosen ? " is-chosen" : ""}`}
                              aria-pressed={chosen} disabled={ctx.busy} ref={optionIndex === 0 ? refFirst : undefined}
                              onClick={() => press(question, option.label)}>
                        <span><strong>{option.label}</strong>{option.recommended && <em className="chat-ask-recommended">Nên chọn</em>}
                          {option.description && <small>{option.description}</small>}</span>
                      </button>
                    );
                  })}
                </div>
              )}
              {question.type === "confirm" && (
                <div className="chat-ask-options" role="group" aria-labelledby={titleId}>
                  {[true, false].map(value => (
                    <button key={String(value)} type="button" className={`chat-ask-option${current.value === value ? " is-chosen" : ""}`}
                            aria-pressed={current.value === value} disabled={ctx.busy} ref={value ? refFirst : undefined}
                            onClick={() => press(question, value)}>
                      <strong>{value ? YES : NO}</strong>
                    </button>
                  ))}
                </div>
              )}
              {(question.type === "text" || question.type === "number") && (
                <input className="chat-ask-input" aria-labelledby={titleId} disabled={ctx.busy} ref={refFirst}
                       type={question.type === "number" ? "number" : "text"} inputMode={question.type === "number" ? "decimal" : undefined}
                       min={question.min ?? undefined} max={question.max ?? undefined} step="any" maxLength={1000}
                       placeholder={question.placeholder ?? (question.type === "number" && bounds(question) ? `Số ${bounds(question)}` : "Nhập câu trả lời…")}
                       value={current.text} onChange={event => update(question.id, { text: event.target.value })} onKeyDown={enter} />
              )}
              {question.type !== "text" && (current.otherOpen
                ? <input className="chat-ask-input chat-ask-other" aria-label={`Câu trả lời khác cho: ${question.question}`}
                         autoFocus disabled={ctx.busy} maxLength={1000} placeholder="Gõ câu trả lời của bạn…"
                         value={current.other} onChange={event => update(question.id, { other: event.target.value })} onKeyDown={enter} />
                : <button type="button" className="chat-ask-other-toggle" disabled={ctx.busy}
                          onClick={() => update(question.id, { otherOpen: true, ...(sendsOnPress(questions) ? { value: null } : {}) })}>Khác…</button>)}
            </li>
          );
        })}
      </ol>
      {error && <p className="chat-ask-error" role="alert">{error}</p>}
      <div className="chat-confirm-actions">
        {(!sendsOnPress(questions) || draft(questions[0].id).otherOpen) && (
          <button type="button" className="chat-action chat-confirm-yes" disabled={ctx.busy} onClick={() => submit()}>Gửi</button>
        )}
        <button type="button" className="chat-action" disabled={ctx.busy} onClick={() => send({}, true)}>Bỏ qua</button>
      </div>
    </section>
  );
});
