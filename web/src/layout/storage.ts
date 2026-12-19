// Per-browser conveniences only (theme, collapsed sidebar, last chat). Storage can be blocked; never throw.

import { go } from "./navigate";

export const store = {
  get(key: string, fallback: string): string {
    try {
      return localStorage.getItem(key) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set(key: string, value: string): void {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* not persisted */
    }
  },
  remove(key: string): void {
    try {
      localStorage.removeItem(key);
    } catch {
      /* nothing stored */
    }
  },
};

// The name from «Cá nhân hóa» (pages/PersonalizationPage.tsx), copied here when the page loads or saves it, so the
// account chip can show it without asking the server on every page. The server's copy is the one the agent uses.
export const NAME_KEY = "bk-user-name";

// The open conversation (same key as the old chat page) and the per-tab caches the old page kept, cleared on switch.
export const CHAT_SESSION_KEY = "chat-session-id";
const CHAT_SESSION_CACHE = ["chat-transcript", "chat-transcript-session-id", "chat-pending-request"];

/** Open a chat session in the chat page; ``null`` starts a new conversation. */
export function openChat(sessionId: string | null): void {
  if (sessionId) store.set(CHAT_SESSION_KEY, sessionId);
  else store.remove(CHAT_SESSION_KEY);
  try {
    CHAT_SESSION_CACHE.forEach(key => sessionStorage.removeItem(key));
  } catch {
    /* nothing cached */
  }
  go("/");
}
