// The removed and added lines of a file, one under the other. The lines are the student's own files and the model's text:
// always shown as text, with the characters that do not show, or turn the reading order round, written out.
import type { components } from "../api/schema";

type Line = components["schemas"]["ChangedLine"];
const SIGN = { add: "+", del: "−", same: " ", gap: "" } as const;
const SAID = { add: "Thêm: ", del: "Bớt: ", same: "", gap: "" } as const;
const HIDDEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb]/g;

/** "a⟦U+202E⟧b": what cannot be seen is named. */
export const visible = (text: string) =>
  text.replace(HIDDEN, char => `⟦U+${char.charCodeAt(0).toString(16).toUpperCase().padStart(4, "0")}⟧`);

export function ChangedLines({ lines, label }: { lines: Line[]; label?: string }) {
  return (
    <div className="file-change-lines" {...(label ? { role: "region", tabIndex: 0, "aria-label": label } : {})}>
      {lines.map((line, at) => line.kind === "gap"
        ? <div key={at} className="is-gap" aria-label="Các dòng không đổi">⋯</div>
        : <div key={at} className={`is-${line.kind}`}>
            <span aria-hidden="true">{line.new ?? line.old}</span><span aria-hidden="true">{SIGN[line.kind]}</span>
            <code>{SAID[line.kind] && <span className="sr-only">{SAID[line.kind]}</span>}{visible(line.text) || " "}</code>
          </div>)}
    </div>
  );
}
