import { describe, expect, it } from "vitest";
import { buildTree, formatSize, parentsOf, splitFrontMatter } from "./tree";

const file = (path: string) => ({ path, size: 1, text: true });

describe("skill folder tree", () => {
  it("puts the top SKILL.md first, then folders, then files, at every level", () => {
    const tree = buildTree(["scripts/z.py", "README.md", "scripts/a/b.py", "references/x.md", "SKILL.md", "scripts/SKILL.md"].map(file));
    expect(tree.map(node => node.name)).toEqual(["SKILL.md", "references", "scripts", "README.md"]);
    const scripts = tree.find(node => node.name === "scripts")!;
    expect(scripts.children.map(node => node.path)).toEqual(["scripts/a", "scripts/SKILL.md", "scripts/z.py"]);
    expect(scripts.children[0].children[0].file?.path).toBe("scripts/a/b.py");
  });

  it("puts skill.md of an extension skill first too", () => {
    const tree = buildTree(["skill.yaml", "tools/t.py", "examples/e.md", "skill.md"].map(file));
    expect(tree.map(node => node.name)).toEqual(["skill.md", "examples", "tools", "skill.yaml"]);
  });

  it("names a file's folders, splits front matter and formats sizes", () => {
    expect(parentsOf("scripts/regulations/x.py")).toEqual(["scripts", "scripts/regulations"]);
    expect(parentsOf("SKILL.md")).toEqual([]);
    expect(splitFrontMatter("---\nid: a\n---\n# Thân")).toEqual({ front: "id: a", body: "# Thân" });
    expect(splitFrontMatter("# Không có")).toEqual({ front: "", body: "# Không có" });
    expect(formatSize(512)).toBe("512 B");
    expect(formatSize(2048)).toBe("2.0 KB");
  });
});
