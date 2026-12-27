// Renders parseMarkdown's blocks as React elements: text stays text, links are http(s) or app pages only, outside
// links open in a new tab and name their site when the label does not.
//
// Link policy (review F026): an answer written by a model may link only to the addresses of the sources it was
// written from (ChatResponse.links, plus the citations' pages). Any other http(s) address is shown as plain text,
// the address visible, so a link planted in an attached file or made up by the model cannot be clicked. A page of
// this app ("/connections") stays clickable. A reply the app composed itself (links is null) keeps all its links.
import { createContext, memo, useContext, useMemo } from "react";
import type { ChatAnswer } from "../api/chat";
import { CodeBlock } from "./CodeBlock";
import { parseMarkdown, shortUrl, type Block, type Inline } from "./parse";

/** The addresses that may be clickable (normalised, see normaliseLink), or null when every link may be. */
export type LinkPolicy = ReadonlySet<string> | null;
export const NO_LINKS: LinkPolicy = new Set<string>();

const Policy = createContext<LinkPolicy>(NO_LINKS);

/** Scheme and host lowercase, no fragment, no trailing slash: two spellings of one address compare equal. */
export function normaliseLink(href: string): string {
  try {
    const url = new URL(href.trim());
    url.hash = "";
    return url.href.replace(/\/+$/, "");
  } catch {
    return href.trim().replace(/#.*$/, "").replace(/\/+$/, "");
  }
}

/**
 * What an answer may link to. A reply with ``links`` was written by a model: those addresses and its citations'
 * pages. A reply saved before the server sent ``links`` but citing sources: its citations' pages. A reply with
 * neither was composed by the app (task replies, form lists from the verified procedures table): every link.
 * No reply data at all (a draft still being written, a local notice): no outside link.
 */
export function linkPolicy(payload: ChatAnswer | undefined): LinkPolicy {
  if (!payload) return NO_LINKS;
  const citations = payload.citations ?? [];
  if (payload.links == null && !citations.length) return null;
  const cited = citations.map(item => item.url).filter((url): url is string => !!url);
  return new Set([...(payload.links ?? []), ...cited].map(normaliseLink));
}

function LinkView({ part }: { part: Extract<Inline, { kind: "link" }> }) {
  const policy = useContext(Policy);
  if (part.href.startsWith("/")) return <a href={part.href}>{part.label}</a>;  // a page of this app
  if (policy && !policy.has(normaliseLink(part.href))) {
    // Not in the sources: the address as text, never a link (a named link shows its label and then the address).
    const bare = part.label === shortUrl(part.href);
    return <span className="link-unverified" title="Địa chỉ này không có trong nguồn trích dẫn nên không mở được bằng một lần bấm">
      {bare ? part.href : `${part.label} (${part.href})`}
    </span>;
  }
  // A named link shows where it really goes, so a label cannot pass for another site.
  const host = hostOf(part.href);
  const named = host && !part.label.toLowerCase().includes(host);
  return <span>
    <a href={part.href} title={safeDecode(part.href)} target="_blank" rel="noopener noreferrer">{part.label}</a>
    {named && <small className="link-host"> ({host})</small>}
  </span>;
}

function Inlines({ content }: { content: Inline[] }) {
  return <>{content.map((part, index) => {
    switch (part.kind) {
      case "strong": return <strong key={index}>{part.text}</strong>;
      case "em": return <em key={index}>{part.text}</em>;
      case "code": return <code key={index}>{part.text}</code>;
      case "link": return <LinkView key={index} part={part} />;
      default: return part.text;
    }
  })}</>;
}

/** The site of a link without "www.", or "" when it cannot be read. */
export function hostOf(href: string): string {
  try { return new URL(href).hostname.replace(/^www\./, "").toLowerCase(); } catch { return ""; }
}

function safeDecode(href: string): string {
  try { return decodeURI(href); } catch { return href; }
}

function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "paragraph": return <p><Inlines content={block.content} /></p>;
    case "heading": {
      const Tag = `h${block.level}` as const;
      return <Tag><Inlines content={block.content} /></Tag>;
    }
    case "code": return <CodeBlock text={block.text} lang={block.lang} />;
    case "rule": return <hr />;
    case "table": return (
      <div className="table-wrap">
        <table className="schedule-table"><tbody>
          <tr>{block.header.map((cell, index) => <th key={index}><Inlines content={cell} /></th>)}</tr>
          {block.rows.map((row, index) => (
            <tr key={index}>{row.map((cell, column) => <td key={column}><Inlines content={cell} /></td>)}</tr>
          ))}
        </tbody></table>
      </div>
    );
    case "list": {
      const List = block.ordered ? "ol" : "ul";
      return (
        <List start={block.ordered && block.start > 1 ? block.start : undefined}>
          {block.items.map((item, index) => {
            const Nested = item.children?.ordered ? "ol" : "ul";
            return (
              <li key={index}><Inlines content={item.content} />
                {item.children && <Nested>{item.children.items.map((child, at) => <li key={at}><Inlines content={child} /></li>)}</Nested>}
              </li>
            );
          })}
        </List>
      );
    }
  }
}

/** ``links``: which outside addresses may be clickable (linkPolicy); by default none, only pages of this app. */
// Memoised: an answer already on screen is not rebuilt when the page around it renders again.
export const Markdown = memo(function Markdown({ text, links = NO_LINKS }: { text: string; links?: LinkPolicy }) {
  const blocks = useMemo(() => parseMarkdown(text), [text]);
  return <Policy.Provider value={links}>{blocks.map((block, index) => <BlockView key={index} block={block} />)}</Policy.Provider>;
});
