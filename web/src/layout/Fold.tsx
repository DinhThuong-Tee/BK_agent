// One part of a long settings page: closed to its name and one line of what is set, opened by a click (owner, 2026-12-30).
// The content stays mounted while closed, so what is being typed there is kept.
import type { ReactNode } from "react";
import { Icons } from "./icons";

export function Fold({ title, note, level = 2, open, className = "", children }: {
  title: string; note?: ReactNode; level?: 2 | 3; open?: boolean; className?: string; children: ReactNode;
}) {
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <details className={`fold ${level === 2 ? "model-card" : "fold-inner"} ${className}`.trim()} open={open}>
      <summary>
        <Heading>{title}</Heading>
        {note ? <span className="fold-note">{note}</span> : null}
        {Icons.chevron}
      </summary>
      <div className="fold-body">{children}</div>
    </details>
  );
}
