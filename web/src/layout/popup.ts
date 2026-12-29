// In-page replacements for window.confirm / window.alert: the native boxes are titled with the app's address ("127.0.0.1:… says") and look
// like a browser, not BK-Agent. askConfirm() opens a modal <dialog class="bk-dialog bk-confirm"> and resolves to the
// student's answer; showToast() puts a short notice in the stack at the top right. Both build plain DOM appended to
// <body>, so any page or card can call them without a provider, and text goes in only through textContent.

export type ConfirmOptions = {
  /** Heading of the box; "Xác nhận" by default. */
  title?: string;
  /** Label of the yes button; "Đồng ý" by default. */
  confirmLabel?: string;
  cancelLabel?: string;
  /** A destructive action: the yes button is styled as a warning and Hủy has the focus. */
  danger?: boolean;
};

let nextId = 0;

/** Run ``done`` when ``node``'s leaving animation (a class bk-extras.css animates) has ended; at once when it has none:
 *  motion off (data-motion="off"), tests (jsdom computes no animation), or a browser without it. A timer backs up an
 *  animationend that never comes (the tab hidden, the node moved). */
export function afterExit(node: HTMLElement, leaving: string, done: () => void): void {
  node.classList.add(leaving);
  const name = window.getComputedStyle(node).animationName;
  if (!name || name === "none") { done(); return; }
  let finished = false;
  const end = () => {
    if (finished) return;
    finished = true;
    window.clearTimeout(timer);
    node.removeEventListener("animationend", onEnd);
    done();
  };
  // Only the node's own leaving animation: not a child's, nor the toast's countdown bar (a pseudo-element).
  const onEnd = (event: AnimationEvent) => { if (event.target === node && !event.pseudoElement && event.animationName === name) end(); };
  node.addEventListener("animationend", onEnd);
  const timer = window.setTimeout(end, 600);
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text = ""): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

/** Ask a yes/no question in a modal box; Esc, × and Hủy all answer no. */
export const askConfirm = (message: string, options: ConfirmOptions = {}): Promise<boolean> => openBox(message, options);

/** Ask for one line of text (in place of window.prompt); null when the student cancels. Enter saves. */
export function askText(message: string, value: string, options: ConfirmOptions & { maxLength?: number } = {}): Promise<string | null> {
  const input = element("input", "bk-confirm-input");
  input.type = "text";
  input.value = value;
  if (options.maxLength) input.maxLength = options.maxLength;
  return openBox(message, { confirmLabel: "Lưu", ...options }, input).then(saved => (saved ? input.value : null));
}

function openBox(message: string, options: ConfirmOptions, input?: HTMLInputElement): Promise<boolean> {
  const { title = "Xác nhận", confirmLabel = "Đồng ý", cancelLabel = "Hủy", danger = false } = options;
  const id = `bk-confirm-${++nextId}`;
  const back = document.activeElement as HTMLElement | null;

  const dialog = element("dialog", "bk-dialog bk-confirm");
  dialog.setAttribute("aria-labelledby", `${id}-title`);
  dialog.setAttribute("aria-describedby", `${id}-text`);
  const head = element("div", "bk-dialog-head");
  const heading = element("h2", "", title);
  heading.id = `${id}-title`;
  const close = element("button", "bk-dialog-close", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Đóng");
  head.append(heading, close);
  const text = element("p", "bk-confirm-text", message);
  text.id = `${id}-text`;
  const actions = element("div", "bk-confirm-actions");
  const no = element("button", "mbtn ghost", cancelLabel);
  no.type = "button";
  const yes = element("button", danger ? "mbtn bk-confirm-danger" : "mbtn primary", confirmLabel);
  yes.type = "button";
  actions.append(no, yes);
  dialog.append(head, text, ...(input ? [input] : []), actions);
  input?.setAttribute("aria-labelledby", `${id}-text`);
  document.body.append(dialog);

  return new Promise(resolve => {
    let settled = false;
    const finish = (answer: boolean) => {
      if (settled) return;
      settled = true;
      resolve(answer);
      // The box fades out (bk-extras.css .is-leaving), then closes; focus goes back once it is gone.
      afterExit(dialog, "is-leaving", () => {
        if (dialog.open) dialog.close?.();
        dialog.remove();
        if (back?.isConnected) back.focus?.();
      });
    };
    yes.addEventListener("click", () => finish(true));
    no.addEventListener("click", () => finish(false));
    close.addEventListener("click", () => finish(false));
    dialog.addEventListener("cancel", event => { event.preventDefault(); finish(false); });
    dialog.addEventListener("close", () => finish(false));
    input?.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); finish(true); }
    });
    dialog.showModal?.();
    (input ?? (danger ? no : yes)).focus();
    input?.select();
  });
}

export type ToastKind = "info" | "success" | "error";
const TOAST_MS: Record<ToastKind, number> = { info: 5000, success: 4000, error: 8000 };

function toastStack(): HTMLElement {
  let stack = document.querySelector<HTMLElement>(".bk-toasts");
  if (!stack) {
    stack = element("div", "bk-toasts");
    stack.setAttribute("role", "status");
    stack.setAttribute("aria-live", "polite");
    // A manual popover sits in the top layer, so a notice stays above an open modal dialog.
    stack.setAttribute("popover", "manual");
    document.body.append(stack);
  }
  return stack;
}

function raise(stack: HTMLElement) {
  if (typeof stack.showPopover !== "function") return;
  try {
    if (stack.matches(":popover-open")) stack.hidePopover();
    stack.showPopover();  // shown again so it comes above a dialog opened since
  } catch { /* no popover support: stays a fixed box */ }
}

/** A short notice at the top right; it goes away by itself or with its × button. ``action`` adds one button
 *  («Hoàn tác»), and time to reach it. */
export function showToast(message: string, kind: ToastKind = "info", action?: { label: string; run: () => void }): void {
  const stays = action ? Math.max(TOAST_MS[kind], 9000) : TOAST_MS[kind];
  const stack = toastStack();
  const toast = element("div", `bk-toast is-${kind}`);
  toast.style.setProperty("--toast-ms", `${stays}ms`);  // the countdown bar runs as long as the toast stays
  if (kind === "error") toast.setAttribute("role", "alert");
  const close = element("button", "bk-toast-close", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Đóng thông báo");
  const button = action && element("button", "bk-toast-action", action.label);
  if (button) button.type = "button";
  toast.append(element("span", "bk-toast-text", message), ...(button ? [button] : []), close);
  stack.append(toast);
  raise(stack);
  let leaving = false;
  const remove = () => {
    window.clearTimeout(timer);
    if (leaving) return;
    leaving = true;
    afterExit(toast, "is-leaving", () => {
      toast.remove();
      if (!stack.childElementCount) {
        try { if (stack.matches(":popover-open")) stack.hidePopover(); } catch { /* ignore */ }
        stack.remove();
      }
    });
  };
  const timer = window.setTimeout(remove, stays);
  close.addEventListener("click", remove);
  button?.addEventListener("click", () => { remove(); action?.run(); });
}

/** Tests: drop any box or notice left over from the previous test. */
export function resetPopups(): void {
  document.querySelectorAll(".bk-confirm, .bk-toasts").forEach(node => node.remove());
}
