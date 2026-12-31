// What the student has typed and not sent or saved yet. The desktop shell asks before it closes the app for a new version
// while its window is hidden (desktop/quiet_update.py): text in a field that was typed in, or a file beside the chat box
// ([data-unsaved]). A field keeps counting after «Lưu» until its page is left: closing later is better than losing words.
declare global {
  interface Window { bkUnsaved?: () => boolean }
}

export function installUnsaved(doc: Document = document): void {
  const typed = new Set<HTMLInputElement | HTMLTextAreaElement>();
  doc.addEventListener("input", event => {
    const field = event.target;
    if (field instanceof HTMLTextAreaElement || (field instanceof HTMLInputElement && !["checkbox", "radio", "file", "range"].includes(field.type))) typed.add(field);
  }, true);
  window.bkUnsaved = () => {
    for (const field of typed) if (!field.isConnected) typed.delete(field);
    return [...typed].some(field => field.value.trim() !== "") || doc.querySelector("[data-unsaved]") !== null;
  };
}
