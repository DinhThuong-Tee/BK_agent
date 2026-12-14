// The folder view's tree, built from the flat list GET /v1/skills/builtin/<id>/files returns (POSIX paths inside the
// skill's folder). At every level the main file (SKILL.md, or skill.md of an extension skill) comes first, then
// folders, then files, each by name.

// text: a document shown whole; any other file shows only its name and size.
export type SkillFile = { path: string; size: number; text: boolean };
export type TreeNode = { name: string; path: string; file?: SkillFile; children: TreeNode[] };

/** The skill's main document: SKILL.md of a built-in skill, skill.md (or SKILL.md) of an extension skill. */
export const isMainFile = (path: string) => path === "SKILL.md" || path === "skill.md";
const rank = (node: TreeNode) => (node.file && isMainFile(node.path) ? 0 : node.file ? 2 : 1);

function sortTree(nodes: TreeNode[]): TreeNode[] {
  nodes.sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, "en"));
  nodes.forEach(node => sortTree(node.children));
  return nodes;
}

export function buildTree(files: SkillFile[]): TreeNode[] {
  const root: TreeNode = { name: "", path: "", children: [] };
  for (const file of files) {
    const parts = file.path.split("/");
    let node = root;
    parts.forEach((name, index) => {
      const path = parts.slice(0, index + 1).join("/");
      let child = node.children.find(item => item.name === name && !item.file === (index < parts.length - 1));
      if (!child) {
        child = { name, path, children: [], ...(index === parts.length - 1 ? { file } : {}) };
        node.children.push(child);
      }
      node = child;
    });
  }
  return sortTree(root.children);
}

/** The folders that hold ``path`` ("scripts/regulations/x.py" → "scripts", "scripts/regulations"). */
export function parentsOf(path: string): string[] {
  const parts = path.split("/").slice(0, -1);
  return parts.map((_, index) => parts.slice(0, index + 1).join("/"));
}

/** A SKILL.md split into its YAML front matter (between the first two --- lines) and its body. */
export function splitFrontMatter(text: string): { front: string; body: string } {
  const match = /^---\n([\s\S]*?)\n---\n?/.exec(text);
  return match ? { front: match[1], body: text.slice(match[0].length) } : { front: "", body: text };
}

export function formatSize(size: number): string {
  return size < 1024 ? `${size} B` : `${(size / 1024).toFixed(size < 10240 ? 1 : 0)} KB`;
}
