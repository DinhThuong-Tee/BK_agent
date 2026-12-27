// The small markdown subset of assistant answers, parsed into data that Markdown.tsx renders as React elements.
// Port of renderText/appendInline in the old app/web/chat.js: model output never becomes HTML. Supported:
// paragraphs, headings, bullet/numbered lists (one nested level), code fences, rules, pipe tables, **bold**,
// *italic* / _italic_ (whole words only: "2*3*4" and "ma_hoc_phan" stay as written), `code`, [label](https://…), [label](/app-page) and bare https://… addresses (shown short, the full address on
// hover). Which addresses are clickable is decided in Markdown.tsx (link policy, review F026).

export type Inline =
  | { kind: "text"; text: string }
  | { kind: "strong"; text: string }
  | { kind: "em"; text: string }
  | { kind: "code"; text: string }
  | { kind: "link"; href: string; label: string };
export type ListItem = { content: Inline[]; children?: { ordered: boolean; items: Inline[][] } };
export type Block =
  | { kind: "paragraph"; content: Inline[] }
  | { kind: "heading"; level: 2 | 3 | 4 | 5; content: Inline[] }
  | { kind: "code"; text: string; lang?: string }
  | { kind: "rule" }
  | { kind: "table"; header: Inline[][]; rows: Inline[][][] }
  | { kind: "list"; ordered: boolean; start: number; items: ListItem[] };

/** An http(s) address, or null: other schemes (javascript:, data:, …) never become links. */
export function safeUrl(value: string | null | undefined): URL | null {
  try {
    const url = new URL(String(value));
    return /^https?:$/.test(url.protocol) ? url : null;
  } catch {
    return null;
  }
}

/** "hust.edu.vn/…/mau-don.doc" for a long address; the host alone for a home page. */
export function shortUrl(href: string): string {
  const url = safeUrl(href);
  if (!url) return href;
  const host = url.hostname.replace(/^www\./, "");
  const parts = url.pathname.split("/").filter(Boolean);
  let file = parts.length ? parts[parts.length - 1] : "";
  try { file = decodeURIComponent(file); } catch { /* keep it encoded */ }
  if (!file || (parts.length <= 1 && !url.search && !url.hash)) return host + url.pathname.replace(/\/$/, "");
  return parts.length > 1 || url.search || url.hash ? `${host}/…/${file}` : `${host}/${file}`;
}

// A named link goes to an http(s) address or to a page of this app ("/connections"; never "//host" or "/\host",
// which browsers read as another site).
// A bare address ends before typographic quotes and brackets too (“http://…” in the corpus): kept inside, they
// would become part of the host name (punycode, a dead link).
const INLINE = /\*\*([^*\n]+)\*\*|`([^`\n]+)`|\[([^\]\n]+)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+|\/(?![/\\])[^\s)\\]*)\)|(https?:\/\/[^\s<>"'“”‘’«»]*[^\s<>"'“”‘’«».,;:!?\]…])|(?<![\p{L}\p{N}*])\*(?![\s*])([^*\n]*[^\s*])\*(?![\p{L}\p{N}*])|(?<![\p{L}\p{N}_])_(?![\s_])([^_\n]*[^\s_])_(?![\p{L}\p{N}_])/gu;

/** A page of this app ("/connections", "/planner?tab=x"); API addresses (/v1/…) are not pages to open. */
export function appPath(href: string): boolean {
  return /^\/(?![/\\])[^\s\\]*$/.test(href) && !/^\/v1(?:[/?#]|$)/i.test(href);
}

function link(href: string, label: string): Inline {
  if (href.startsWith("/")) return appPath(href) ? { kind: "link", href, label } : { kind: "text", text: label };
  const url = safeUrl(href);
  return url ? { kind: "link", href: url.href, label } : { kind: "text", text: label };
}

/** A bare address cut at its first ")" without a "(" in it: "(https://fb.com/x)Trường" links fb.com/x only. */
function bareUrl(value: string): string {
  let depth = 0;
  for (let i = 0; i < value.length; i++) {
    if (value[i] === "(") depth++;
    else if (value[i] === ")" && --depth < 0) return value.slice(0, i).replace(/[.,;:!?…]+$/, "");
  }
  return value;
}

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let start = 0;
  const pattern = new RegExp(INLINE);
  for (let match = pattern.exec(text); match; pattern.lastIndex = start, match = pattern.exec(text)) {
    const index = match.index;
    if (index > start) out.push({ kind: "text", text: text.slice(start, index) });
    let length = match[0].length;
    if (match[1] !== undefined) out.push({ kind: "strong", text: match[1] });
    else if (match[2] !== undefined) out.push({ kind: "code", text: match[2] });
    else if (match[6] !== undefined || match[7] !== undefined) out.push({ kind: "em", text: match[6] ?? match[7] });
    else if (match[5] !== undefined) {
      const href = bareUrl(match[5]);
      length = href.length;
      out.push(link(href, shortUrl(href)));
    } else out.push(link(match[4], match[3]));
    start = index + length;
  }
  if (start < text.length) out.push({ kind: "text", text: text.slice(start) });
  return out;
}

const cells = (line: string) =>
  line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, "|"));
const LIST_ITEM = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/;
const FENCE = /^\s*```/;

export function parseMarkdown(text: string): Block[] {
  const lines = text.split("\n");
  const blocks: Block[] = [];
  let prose: string[] = [];
  const flush = () => {
    while (prose.length && !prose[prose.length - 1].trim()) prose.pop();
    if (prose.length) blocks.push({ kind: "paragraph", content: parseInline(prose.join("\n")) });
    prose = [];
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (FENCE.test(line)) {
      flush();
      const body: string[] = [];
      const lang = line.trim().match(/^```\s*([\w+#.-]{1,20})/)?.[1].toLowerCase();
      for (i++; i < lines.length && !FENCE.test(lines[i]); i++) body.push(lines[i]);
      blocks.push({ kind: "code", text: body.join("\n"), ...(lang ? { lang } : {}) });
    } else if (line.trim().startsWith("|") && i + 1 < lines.length && cells(lines[i + 1]).every(cell => /^:?-{3,}:?$/.test(cell))) {
      flush();
      const header = cells(line).map(parseInline);
      const rows: Inline[][][] = [];
      for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) rows.push(cells(lines[i]).map(parseInline));
      i--;
      blocks.push({ kind: "table", header, rows });
    } else if (/^#{1,4}\s+\S/.test(line)) {
      flush();
      const level = (line.match(/^#+/)![0].length + 1) as 2 | 3 | 4 | 5;
      blocks.push({ kind: "heading", level, content: parseInline(line.replace(/^#+\s+/, "").replace(/\s+#+\s*$/, "")) });
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      flush();
      blocks.push({ kind: "rule" });
    } else if (LIST_ITEM.test(line)) {
      flush();
      const ordered = /^\s*\d/.test(line);
      const list: Extract<Block, { kind: "list" }> = { kind: "list", ordered, start: ordered ? parseInt(line.trim(), 10) : 1, items: [] };
      let item: ListItem | null = null;
      for (; i < lines.length; i++) {
        const match = lines[i].match(LIST_ITEM);
        if (match && match[1].length >= 2 && item) {
          item.children ??= { ordered: /\d/.test(match[2]), items: [] };
          item.children.items.push(parseInline(match[3]));
        } else if (match && /\d/.test(match[2]) === ordered) {
          item = { content: parseInline(match[3]) };
          list.items.push(item);
        } else if (!match && lines[i].trim() && /^\s{2,}/.test(lines[i]) && item) {
          const target = item.children?.items.at(-1) ?? item.content;   // a wrapped line continues the last item
          target.push({ kind: "text", text: " " + lines[i].trim() });
        } else if (!lines[i].trim() && i + 1 < lines.length && LIST_ITEM.test(lines[i + 1])) {
          continue;
        } else break;
      }
      i--;
      blocks.push(list);
    } else if (!line.trim()) {
      flush();
    } else prose.push(line);
  }
  flush();
  // The page's title is the h1, so an answer's biggest heading is an h2 and none is skipped below it, whatever the model
  // starts with ("### …" alone, or "#" then "###").
  const headings = blocks.filter((block): block is Extract<Block, { kind: "heading" }> => block.kind === "heading");
  const used = [...new Set(headings.map(block => block.level))].sort();
  for (const block of headings) block.level = (used.indexOf(block.level) + 2) as 2 | 3 | 4 | 5;
  return blocks;
}
