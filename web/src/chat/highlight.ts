// Colours for code blocks: a small scanner for comments, strings, numbers and the keywords common to the languages an
// answer uses (Python, JS/TS, C/C++, Java, SQL, shell). It returns text pieces, never HTML; unknown text stays plain.
export type CodePiece = { kind: "plain" | "comment" | "string" | "number" | "keyword"; text: string };

const WORDS = new Set((
  "and as assert async await auto bool boolean break case catch char class const continue def default del delete do double "
  + "elif else enum except export extends false final finally float fn for from func function global if implements import in "
  + "include int interface is lambda let long namespace new nil none not null or package pass private protected public raise "
  + "return self short signed sizeof static string struct super switch template this throw true try type typedef typeof "
  + "union unsigned using var virtual void volatile while with yield then fi done esac echo"
).split(" "));
const SQL = new Set((
  "select from where group by order having join left right inner outer on as and or not in is null insert into values update "
  + "set delete create table alter drop index view primary key foreign references limit offset union all distinct case when "
  + "then else end between like exists"
).split(" "));
const HASH_COMMENT = /^(?:py|python|sh|bash|shell|powershell|ps1|yaml|yml|toml|ini|r|ruby|rb|dockerfile)$/;
const SLASH_COMMENT = /^(?:js|jsx|ts|tsx|javascript|typescript|c|h|cpp|c\+\+|cs|csharp|java|go|rust|rs|kotlin|swift|php|css|scss)$/;
/** Blocks longer than this are shown plain: an answer being written is scanned again at every piece. */
const MAX_CHARS = 20_000;

export function highlight(code: string, lang = ""): CodePiece[] {
  const name = lang.toLowerCase();
  const sql = name.includes("sql");
  if ((!sql && !HASH_COMMENT.test(name) && !SLASH_COMMENT.test(name) && name !== "json") || code.length > MAX_CHARS) {
    return [{ kind: "plain", text: code }];
  }
  const comment = sql ? "--[^\\n]*|/\\*[\\s\\S]*?(?:\\*/|$)" : HASH_COMMENT.test(name) ? "(?<![^\\s])#[^\\n]*"
    : SLASH_COMMENT.test(name) ? `${name === "css" ? "" : "//[^\\n]*|"}/\\*[\\s\\S]*?(?:\\*/|$)` : "(?!)";
  const pattern = new RegExp(
    `(${comment})|("""[\\s\\S]*?(?:"""|$)|"(?:\\\\.|[^"\\\\\\n])*"?|'(?:\\\\.|[^'\\\\\\n])*'?|\`(?:\\\\.|[^\`\\\\])*\`?)`
    + "|\\b(\\d[\\w.]*)|([\\p{L}_$][\\p{L}\\p{N}_$]*)", "gu");
  const out: CodePiece[] = [];
  const add = (kind: CodePiece["kind"], text: string) => {
    const last = out[out.length - 1];
    if (kind === "plain" && last?.kind === "plain") last.text += text;
    else if (text) out.push({ kind, text });
  };
  let start = 0;
  for (const match of code.matchAll(pattern)) {
    add("plain", code.slice(start, match.index));
    const keyword = match[4] !== undefined && (sql ? SQL.has(match[4].toLowerCase())
      : WORDS.has(match[4]) || /^(?:True|False|None)$/.test(match[4]));
    add(match[1] !== undefined ? "comment" : match[2] !== undefined ? "string" : match[3] !== undefined ? "number"
      : keyword ? "keyword" : "plain", match[0]);
    start = match.index + match[0].length;
  }
  add("plain", code.slice(start));
  return out;
}
