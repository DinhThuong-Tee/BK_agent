import type { ComponentType } from "react";
import type { ActionOf, ActionType, McpCallAnswer } from "../api/chat";

/** What a card may do in the chat around it. */
export type CardContext = {
  /** The answer arrived in this visit; false when it was replayed from the saved history. */
  live: boolean;
  /** The one draft that can still be confirmed in this conversation (null: none). */
  liveDraftId: string | null;
  /** The conversation the card is in (a sent email is noted in its history). */
  sessionId?: string;
  /** A question is being answered; buttons that send another one wait. */
  busy: boolean;
  /** Press Xác nhận / Hủy for a draft: sent as a chat turn with control + draft_id + draft_hash. */
  control(control: "confirm" | "cancel", draft: { draft_id: string; draft_hash?: string | null }, label: string): void;
  /** Answer an mcp_call card: a chat turn with mcp_call {call_id, nonce, allow}; ``label`` is the turn's text. */
  answerCall(answer: McpCallAnswer, label: string): void;
  /** Send a chat message as if the student typed it. */
  ask(question: string): void;
  /** Open the Telegram dialog; ``resume`` continues the waiting task once paired. */
  openTelegram(resume: boolean): void;
};

/**
 * How a card behaves when its answer is replayed from history:
 * - ``interactive``: rendered the same (no network call when shown);
 * - ``static``: a short summary with a "Mở lại" button; nothing is fetched until it is pressed.
 */
export type Replay = "interactive" | "static";

export type CardProps<T extends ActionType> = { action: ActionOf<T>; ctx: CardContext };
export type CardSpec<T extends ActionType> = { Card: ComponentType<CardProps<T>>; replay: Replay; summary?: (action: ActionOf<T>) => string };
