// «Sửa câu hỏi» and «Trả lời lại»: both send a NEW turn. The conversation is never rewound: an earlier turn may have
// saved a calendar, sent a mail or been folded into the summary, and its record must stay.
import type { ChatAnswer } from "../api/chat";
import type { Turn } from "./Message";

const ATTACHMENT = /\n\[Tệp: [^\n]*\]$/;
/** Cards whose buttons send a message of their own ("Cho phép một lần", an answer to a question). */
const BUTTON_CARDS = new Set(["confirm_draft", "pending_draft", "mcp_call", "file_changes", "ask_user"]);
const hasButtons = (payload?: ChatAnswer) => (payload?.actions ?? []).some(action => BUTTON_CARDS.has(action.type));

/** The question as typed, without the "[Tệp: …]" line the page adds under it. */
export const typedText = (text: string) => text.replace(ATTACHMENT, "");

/** The question «Trả lời lại» asks again, or null. Only for the newest answer, and only when its question was plain
 *  text: not a button's message, not one with a file (the file is no longer in the box), and nothing waits for a
 *  yes/no, which a new message would answer. */
export function questionToRepeat(turns: Turn[]): string | null {
  const [before, question, answer] = [turns.at(-3), turns.at(-2), turns.at(-1)];
  if (answer?.role !== "assistant" || !answer.payload || hasButtons(answer.payload)) return null;
  if (question?.role !== "user" || question.pressed || ATTACHMENT.test(question.text)) return null;
  // History does not say which messages were buttons: one right after a card with buttons may be.
  if (!question.fresh && before?.role === "assistant" && hasButtons(before.payload)) return null;
  return question.text;
}
