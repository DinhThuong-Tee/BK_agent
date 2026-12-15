// In-page replacements for window.confirm / window.alert: the native boxes are titled "127.0.0.1:8000 says" and look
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

function element<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text = ""): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

/** Ask a yes/no question in a modal box; Esc, × and Hủy all answer no. */
export function askConfirm(message: string, options: ConfirmOptions = {}): Promise<boolean> {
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
  dialog.append(head, text, actions);
  document.body.append(dialog);

  return new Promise(resolve => {
    let settled = false;
    const finish = (answer: boolean) => {
      if (settled) return;
      settled = true;
      if (dialog.open) dialog.close?.();
      dialog.remove();
      if (back?.isConnected) back.focus?.();
      resolve(answer);
    };
    yes.addEventListener("click", () => finish(true));
    no.addEventListener("click", () => finish(false));
    close.addEventListener("click", () => finish(false));
    dialog.addEventListener("cancel", event => { event.preventDefault(); finish(false); });
    dialog.addEventListener("close", () => finish(false));
    dialog.showModal?.();
    (danger ? no : yes).focus();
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

/** A short notice at the top right; it goes away by itself or with its × button. */
export function showToast(message: string, kind: ToastKind = "info"): void {
  const stack = toastStack();
  const toast = element("div", `bk-toast is-${kind}`);
  if (kind === "error") toast.setAttribute("role", "alert");
  const close = element("button", "bk-toast-close", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Đóng thông báo");
  toast.append(element("span", "bk-toast-text", message), close);
  stack.append(toast);
  raise(stack);
  const remove = () => {
    window.clearTimeout(timer);
    toast.remove();
    if (!stack.childElementCount) {
      try { if (stack.matches(":popover-open")) stack.hidePopover(); } catch { /* ignore */ }
      stack.remove();
    }
  };
  const timer = window.setTimeout(remove, TOAST_MS[kind]);
  close.addEventListener("click", remove);
}

/** Tests: drop any box or notice left over from the previous test. */
export function resetPopups(): void {
  document.querySelectorAll(".bk-confirm, .bk-toasts").forEach(node => node.remove());
}
