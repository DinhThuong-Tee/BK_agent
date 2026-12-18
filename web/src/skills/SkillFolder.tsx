// Folder view of one skill: the tree of its folder on the left and the chosen file on the right; the main file
// (SKILL.md, skill.md) opens first. Read only: GET /v1/skills/<source>/<id>/files[/<path>]; «Tải về» is the same
// files as a ZIP (GET /v1/skills/<source>/<id>/download). The server decides what is listed and what opens: every
// file of the folder, scripts/ included, for built-in and extension skills alike (owner, 2026-12-11).
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { Icons } from "../layout/icons";
import { Markdown } from "../chat/Markdown";
import { buildTree, formatSize, isMainFile, parentsOf, splitFrontMatter, type SkillFile, type TreeNode } from "./tree";
import { busyClass } from "../layout/shimmer";

export type SkillSource = "builtin" | "installed";
export type SkillFolderData = { id: string; name: string; description: string; command?: string | null; folder: string;
                                root?: string; version?: string; files: SkillFile[] };

const encode = encodeURIComponent;
/** Folders that hold the code of an extension skill: closed when the view opens (the others start open). */
const CODE_FOLDERS = new Set(["scripts", "tools"]);
const folderPath = (source: SkillSource, id: string) => `/v1/skills/${source}/${encode(id)}/files`;
/** The skill's folder as a ZIP; the desktop window saves it through its own Save dialog (desktop.ts). */
export const downloadPath = (source: SkillSource, id: string) => `/v1/skills/${source}/${encode(id)}/download`;
const filePath = (source: SkillSource, id: string, path: string) =>
  `${folderPath(source, id)}/${path.split("/").map(encode).join("/")}`;

function Tree({ nodes, open, selected, onToggle, onSelect }: {
  nodes: TreeNode[]; open: Set<string>; selected: string;
  onToggle: (path: string) => void; onSelect: (file: SkillFile) => void;
}) {
  return (
    <ul className="skill-tree-level">
      {nodes.map(node => node.file ? (
        <li key={node.path}>
          <button type="button" className="skill-tree-item skill-tree-file" aria-current={node.path === selected ? "true" : undefined}
                  title={`${node.path} · ${formatSize(node.file.size)}`} onClick={() => onSelect(node.file!)}>
            <span aria-hidden="true">{node.name.endsWith(".md") ? "≡" : "·"}</span>{node.name}
          </button>
        </li>
      ) : (
        <li key={node.path}>
          <button type="button" className="skill-tree-item skill-tree-folder" aria-expanded={open.has(node.path)}
                  onClick={() => onToggle(node.path)}>
            <span aria-hidden="true">{open.has(node.path) ? "▾" : "▸"}</span>{node.name}/
          </button>
          {open.has(node.path) && <Tree nodes={node.children} open={open} selected={selected} onToggle={onToggle} onSelect={onSelect} />}
        </li>
      ))}
    </ul>
  );
}

type Opened = { content?: string };

function Viewer({ file, opened, source, setSource }: {
  file: SkillFile; opened: Opened | null; source: boolean; setSource: (value: boolean) => void;
}) {
  if (!file.text) return <p className="empty-state">Tệp này không xem được ở đây ({formatSize(file.size)}).</p>;
  if (opened === null) return <p className="empty-state shimmer">Đang mở tệp…</p>;
  const content = opened.content ?? "";
  const markdown = file.path.endsWith(".md");
  const { front, body } = markdown ? splitFrontMatter(content) : { front: "", body: content };
  return <>
    {markdown && (
      <div className="skill-viewer-mode" role="group" aria-label="Cách xem">
        <button type="button" aria-pressed={!source} onClick={() => setSource(false)}>Xem trước</button>
        <button type="button" aria-pressed={source} onClick={() => setSource(true)}>Mã nguồn</button>
      </div>
    )}
    {markdown && !source ? <>
      {front && <><h3 className="skill-front-title">Khai báo (frontmatter)</h3><pre className="skill-code">{front}</pre></>}
      <div className="skill-markdown"><Markdown text={body} links={null} /></div>
    </> : <pre className="skill-code">{content}</pre>}
  </>;
}

export function SkillFolder({ skillId, source: kind = "builtin", onBack }: {
  skillId: string; source?: SkillSource; onBack: () => void;
}) {
  const [data, setData] = useState<SkillFolderData | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<SkillFile | null>(null);
  const [opened, setOpened] = useState<Opened | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [source, setSource] = useState(false);

  useEffect(() => {
    let live = true;
    setData(null);
    setError("");
    api<SkillFolderData>(folderPath(kind, skillId)).then(result => {
      if (!live) return;
      setData(result);
      setSelected(result.files.find(file => isMainFile(file.path)) ?? result.files.find(file => file.text) ?? null);
      // The top folders start open, except the code ones; deeper folders open on a click.
      setOpen(new Set(result.files.filter(file => file.path.includes("/")).map(file => file.path.split("/")[0])
        .filter(folder => !CODE_FOLDERS.has(folder))));
    }).catch(failure => live && setError((failure as Error).message));
    return () => { live = false; };
  }, [kind, skillId]);

  useEffect(() => {
    if (!selected?.text) return;
    let live = true;
    setOpened(null);
    api<Opened>(filePath(kind, skillId, selected.path))
      .then(result => live && setOpened(result))
      .catch(failure => live && setError((failure as Error).message));
    return () => { live = false; };
  }, [kind, skillId, selected]);

  const tree = useMemo(() => buildTree(data?.files ?? []), [data]);
  const toggle = (path: string) => setOpen(current => {
    const next = new Set(current);
    if (next.has(path)) next.delete(path); else next.add(path);
    return next;
  });
  const choose = (file: SkillFile) => {
    setSelected(file);
    setSource(false);
    setOpen(current => new Set([...current, ...parentsOf(file.path)]));
  };

  return (
    <div className="skill-folder">
      <button type="button" className="back-link skill-folder-back" onClick={onBack}>← Tất cả skill</button>
      {!data ? <p className={busyClass("empty-state", error || "Đang mở thư mục skill…")} role="status">{error || "Đang mở thư mục skill…"}</p> : <>
        <div className="skill-folder-heading">
          <div className="skill-folder-title">
            <h2>{data.name}</h2>
            <a className="connection-action skill-download" href={downloadPath(kind, skillId)} download={`${skillId}.zip`}
               aria-label={`Tải skill ${data.name} về (.zip)`}>{Icons.download}<span>Tải về</span></a>
          </div>
          <p>{data.description}</p>
          <p className="skill-folder-meta"><code>{data.root ?? `skills/${data.folder}/`}</code>
            {data.version ? <> · v{data.version}</> : null}
            {data.command ? <> · lệnh <code>{data.command}</code></> : null}
            {" "}· {data.files.length} tệp</p>
        </div>
        <div className="skill-folder-body">
          <nav className="skill-tree" aria-label={`Tệp của skill ${data.name}`}>
            <p className="skill-tree-root">{data.folder}/</p>
            <Tree nodes={tree} open={open} selected={selected?.path ?? ""} onToggle={toggle} onSelect={choose} />
          </nav>
          <section className="skill-viewer" aria-label={selected?.path ?? "Tệp"}>
            {selected ? <>
              <header className="skill-viewer-path"><code>{selected.path}</code><span>{formatSize(selected.size)}</span></header>
              <Viewer file={selected} opened={opened} source={source} setSource={setSource} />
            </> : <p className="empty-state">Thư mục này chưa có tệp nào.</p>}
            {error && <p className="connection-message" role="status">{error}</p>}
          </section>
        </div>
      </>}
    </div>
  );
}
