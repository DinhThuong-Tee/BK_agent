// The buttons that close the app and open it again (app/core/app_page.py). The desktop window goes with the app and a new
// one comes, so there is nothing to wait for here.
import { api, json } from "../api/client";

export const reopened = "App đang đóng rồi tự mở lại…";

/** Ask for it at ``path``; ``tell`` gets what to show: ``reopened``, or why it did not work. */
export async function closing(path: string, body: object, tell: (text: string) => void): Promise<void> {
  try {
    await api(path, json(body));
  } catch (cause) {
    tell((cause as Error).message);
    return;
  }
  tell(reopened);
}
