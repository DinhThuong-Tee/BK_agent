// The ready model providers (docs/model_settings.md, «Thêm nhanh»): open one, read its limits and where the text goes, paste
// a key. On the first page (pages/WelcomePage.tsx, which adds Ollama as the last choice) and in Cài đặt model. The words
// come from app/core/models/presets.py; the key is sent once and never comes back (only "…1234").
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";
import { Skeleton } from "../layout/EmptyState";
import { Icons } from "../layout/icons";

type Card = components["schemas"]["PresetCard"];
type Saved = components["schemas"]["PresetSaved"];

/** One line of the list, its details when opened; opening one closes the others (the shared ``name``). */
export function Choice({ title, note, tag, open, children }: { title: string; note: string; tag?: ReactNode; open?: boolean; children: ReactNode }) {
  return (
    <details className="choice" name="model-choice" open={open}>
      <summary>
        <span className="choice-title">{title}{tag}</span>
        <span className="choice-note">{note}</span>
        {Icons.chevron}
      </summary>
      <div className="choice-body">{children}</div>
    </details>
  );
}

function KeyForm({ card, onSaved }: { card: Card; onSaved: () => void }) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setSaved(null);
    setError("");
    try {
      setSaved(await api<Saved>(`/v1/models/presets/${card.id}`, json({ api_key: key.trim() })));
      setKey("");
      onSaved();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="choice-key" onSubmit={submit}>
      <label className="model-field">API key của {card.name}
        <input type="password" value={key} onChange={event => setKey(event.target.value)} autoComplete="off" spellCheck={false}
               placeholder={card.key_hint ? `Đã lưu ${card.key_hint}; dán key mới để thay` : ""} />
      </label>
      <button type="submit" className="mbtn primary" disabled={busy || key.trim().length < 8}>
        {busy ? <span className="shimmer">Đang thử key…</span> : "Lưu và dùng"}
      </button>
      {saved && <p className={saved.ready ? "model-ready" : "model-small model-error"} role="status">{saved.message}</p>}
      {error && <p className="model-small model-error" role="alert">{error}</p>}
    </form>
  );
}

function tagOf(card: Card): ReactNode {
  if (card.in_use) return <span className="model-pill ok">Đang dùng</span>;
  if (card.key_hint) return <span className="model-pill">Đã có key</span>;
  return card.recommended ? <span className="model-pill">Khuyên dùng</span> : null;
}

/** ``openFirst``: the recommended one starts open while none is in use. ``children``: more choices after the providers. */
export function ProviderList({ openFirst = false, onSaved, children }: { openFirst?: boolean; onSaved?: () => void; children?: ReactNode }) {
  const [cards, setCards] = useState<Card[] | null>(null);
  const [opened, setOpened] = useState<string>();  // decided once: a saved key must not close the line it was typed in
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<Card[]>("/v1/models/presets").then(next => {
      setCards(next);
      setOpened(current => current ?? (openFirst && !next.some(card => card.in_use) ? next.find(card => card.recommended)?.id : "") ?? "");
    }).catch(cause => setError((cause as Error).message));
  }, [openFirst]);
  useEffect(load, [load]);
  if (error) return <p className="model-small model-error" role="alert">{error}</p>;
  if (!cards) return <Skeleton text="Đang tải danh sách nơi cung cấp model…" rows={3} kind="line" />;
  return (
    <div className="choices">
      {cards.map(card => (
        <Choice key={card.id} title={card.name} note={card.price} tag={tagOf(card)} open={opened === card.id}>
          <dl className="choice-facts">
            <dt>Giới hạn</dt><dd>{card.limits}</dd>
            <dt>Dữ liệu của bạn</dt><dd>{card.privacy}</dd>
          </dl>
          <ol>{card.steps.map(step => <li key={step}>{step}</li>)}</ol>
          <p className="choice-links">
            <a className="mbtn" href={card.key_url} target="_blank" rel="noopener noreferrer">Mở trang lấy key</a>
            {card.links.map(link => <a key={link.url} href={link.url} target="_blank" rel="noopener noreferrer">{link.text}</a>)}
          </p>
          <KeyForm card={card} onSaved={() => { load(); onSaved?.(); }} />
        </Choice>
      ))}
      {children}
    </div>
  );
}
