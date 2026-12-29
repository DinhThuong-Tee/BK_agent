// The buttons that close the app and open it again (app/core/app_page.py). The desktop window goes with the app; a browser tab stays, so
// it waits for the app and then loads anew. An app opened again does not know the tab (401, app/core/entry.py): the page it
// loads then says how to come back from the window.
import { api, ApiError, json } from "../api/client";

export const reopened = "App đang đóng rồi tự mở lại…";
const STEP_MS = 1500;

/** Ask for it at ``path``; ``tell`` gets what to show: ``reopened``, or why it did not work. */
export async function closing(path: string, body: object, tell: (text: string) => void, stepMs = STEP_MS): Promise<void> {
  try {
    await api(path, json(body));
  } catch (cause) {
    tell((cause as Error).message);
    return;
  }
  tell(reopened);
  let gone = false;
  const look = () => {
    api("/v1/app").then(() => {
      if (gone) window.location.assign("/");
      else window.setTimeout(look, stepMs);
    }).catch(cause => {
      if ((cause as ApiError).status === 401) { window.location.assign("/"); return; }
      gone = true;
      window.setTimeout(look, stepMs);
    });
  };
  window.setTimeout(look, stepMs);
}
