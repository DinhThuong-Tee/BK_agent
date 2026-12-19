// A fenced code block: its language, a copy button and light colouring (highlight.ts).
import { useMemo } from "react";
import { COPY_ICONS, useCopy } from "./copy";
import { highlight } from "./highlight";

export function CodeBlock({ text, lang }: { text: string; lang?: string }) {
  const pieces = useMemo(() => highlight(text, lang), [text, lang]);
  const [label, copied, copy] = useCopy(text, "Sao chép mã");
  return (
    <div className="code-block">
      <div className="code-block-head">
        <span>{lang || "văn bản"}</span>
        <button type="button" title={label} aria-label={label} onClick={copy}>{copied ? COPY_ICONS.done : COPY_ICONS.copy}</button>
      </div>
      <pre><code>{pieces.map((piece, index) =>
        piece.kind === "plain" ? piece.text : <span key={index} className={`code-${piece.kind}`}>{piece.text}</span>)}</code></pre>
    </div>
  );
}
