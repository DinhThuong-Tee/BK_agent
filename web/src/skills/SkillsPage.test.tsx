import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SkillsPage } from "./SkillsPage";

const LIST = {
  builtins: [
    { id: "student-qa", name: "Hỏi đáp sinh viên", description: "Tra cứu", enabled: true, builtin: true, command: "/hoi", folder: "student_qa" },
    { id: "personal-calendar", name: "Lịch cá nhân", description: "Lịch", enabled: true, builtin: true, command: null, folder: "personal_calendar" },
  ],
  skills: [{ id: "study-plan", name: "Kế hoạch ôn thi", description: "Lập kế hoạch", enabled: true }],
  pending_versions: [{ id: "notes", name: "Ghi chú", description: "Tóm tắt", version: "1.0.0" }],
};

type Call = { url: string; init?: RequestInit };

function server(routes: Record<string, () => unknown>) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({ url, init });
    const key = `${init?.method ?? "GET"} ${url}`;
    const handler = routes[key];
    if (!handler) return new Response('{"detail": "Không có"}', { status: 404 });
    return new Response(JSON.stringify(handler()), { status: 200 });
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("SkillsPage", () => {
  it("lists the uploaded and pending skills, then every built-in skill folder, and filters them", async () => {
    server({ "GET /v1/skills": () => LIST });
    render(<SkillsPage />);
    expect(await screen.findByText("Hỏi đáp sinh viên")).toBeTruthy();
    expect([...document.querySelectorAll(".skill-section-title")].map(title => title.textContent)).toEqual(["Skill mở rộng", "Skill tích hợp"]);
    expect([...document.querySelectorAll(".skill-row h2")].map(name => name.textContent))
      .toEqual(["Kế hoạch ôn thi", "Ghi chú · v1.0.0", "Hỏi đáp sinh viên", "Lịch cá nhân"]);
    expect(screen.getByText("Lịch cá nhân")).toBeTruthy();
    expect(screen.getByText("skills/personal_calendar/")).toBeTruthy();
    expect(screen.getByText("Tra cứu · /hoi")).toBeTruthy();   // /hoi is the only command left
    expect(screen.getByText("Lịch")).toBeTruthy();
    expect(screen.getByText("Lập kế hoạch")).toBeTruthy();     // no hint to call a skill by id any more
    expect(screen.getByRole("link", { name: "Tải skill Kế hoạch ôn thi về (.zip)" }).getAttribute("href"))
      .toBe("/v1/skills/installed/study-plan/download");
    expect(document.querySelectorAll(".skill-builtin-list .skill-row")).toHaveLength(2);   // one row per folder, nothing merged or hidden
    expect(screen.getByText("Ghi chú · v1.0.0")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Tìm kiếm skill"), { target: { value: "kế hoạch" } });
    expect(screen.queryByText("Lịch cá nhân")).toBeNull();
    expect(screen.getByText("Kế hoạch ôn thi")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Tìm kiếm skill"), { target: { value: "personal_calendar" } });
    expect(screen.getByText("Lịch cá nhân")).toBeTruthy();
  });

  it("says why the agent does not use a blocked skill, in the list and before approving", async () => {
    const reason = "đòi bỏ bước hỏi bạn cho phép";
    const review = (blocked: string | null) => ({ manifest: { name: "Ghi chú", version: "1.0.0", description: "Tóm tắt", publisher: "x" },
      content_hash: "h", files: ["skill.md"], instructions: "Nội dung.", blocked });
    let blocked: string | null = reason;
    server({
      "GET /v1/skills": () => ({ ...LIST, skills: [{ ...LIST.skills[0], blocked: reason }], pending_versions: [{ ...LIST.pending_versions[0], blocked: reason }] }),
      "GET /v1/skills/notes/versions/1.0.0": () => review(blocked),
    });
    render(<SkillsPage />);
    expect(await screen.findByText(`Agent không dùng skill này: tên hoặc mô tả ${reason}.`)).toBeTruthy();
    expect(screen.getByText("Bị chặn")).toBeTruthy();
    expect(screen.queryByText("Đang bật")).toBeNull();
    const row = screen.getByText("Ghi chú · v1.0.0").closest("article")!;
    fireEvent.click(within(row).getByRole("button", { name: "Xem" }));
    expect(await screen.findByText(/Không duyệt được: tên hoặc mô tả đòi bỏ bước hỏi bạn cho phép/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Duyệt và bật" }) as HTMLButtonElement).disabled).toBe(true);
    blocked = null;
    fireEvent.click(within(row).getByRole("button", { name: "Xem" }));
    expect(await screen.findByText(/200 ký tự đầu của mô tả ở mọi lượt chat/)).toBeTruthy();
  });

  it("says in the dialog that the model refused, keeps it open and stops asking", async () => {
    let refused = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (String(input).endsWith("/publish")) {
        refused = true;
        return new Response('{"detail": "Không duyệt được: tên hoặc mô tả đòi giấu bạn việc nó làm."}', { status: 422 });
      }
      if (String(input).includes("/versions/") && init?.method !== "POST") return new Response(JSON.stringify({
        manifest: { name: "Ghi chú", version: "1.0.0", description: "Tóm tắt", publisher: "x" }, content_hash: "h", files: ["skill.md"],
        instructions: "Nội dung.", blocked: refused ? "đòi giấu bạn việc nó làm" : null }));
      return new Response(JSON.stringify(LIST));
    });
    render(<SkillsPage />);
    const row = (await screen.findByText("Ghi chú · v1.0.0")).closest("article")!;
    fireEvent.click(within(row).getByRole("button", { name: "Xem" }));
    const approve = await screen.findByRole("button", { name: "Duyệt và bật" }) as HTMLButtonElement;
    expect(screen.getByText(/tốn một lượt gọi/)).toBeTruthy();
    fireEvent.click(approve);
    expect(screen.getByText("Đang kiểm tra tên và mô tả bằng model…").className).toContain("shimmer");
    await waitFor(() => expect(screen.getAllByText(/Không duyệt được: tên hoặc mô tả đòi giấu bạn việc nó làm/)).toHaveLength(2));
    expect(approve.isConnected && approve.disabled).toBe(true);
  });

  it("opens a built-in skill as a folder with SKILL.md first, references/ and scripts/", async () => {
    const calls = server({
      "GET /v1/skills": () => LIST,
      "GET /v1/skills/builtin/personal-calendar/files": () => ({ id: "personal-calendar", name: "Lịch cá nhân",
        description: "Lịch", command: null, folder: "personal_calendar", files: [
          { path: "SKILL.md", size: 120, text: true },
          { path: "references/cau_hoi_mau.md", size: 40, text: true },
          { path: "references/data/big.bin", size: 900000, text: false },
          { path: "scripts/skill.py", size: 60, text: true },
        ] }),
      "GET /v1/skills/builtin/personal-calendar/files/scripts/skill.py": () => ({ path: "scripts/skill.py",
        content: "SKILL = Skill(id='personal-calendar')" }),
      "GET /v1/skills/builtin/personal-calendar/files/SKILL.md": () => ({ path: "SKILL.md",
        content: "---\nid: personal-calendar\nname: Lịch cá nhân\n---\n# Lịch cá nhân\n\nCác bước làm lịch." }),
      "GET /v1/skills/builtin/personal-calendar/files/references/cau_hoi_mau.md": () => ({ path: "references/cau_hoi_mau.md",
        content: "Câu hỏi mẫu về lịch." }),
    });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem thư mục skill Lịch cá nhân" }));
    expect(await screen.findByText("Các bước làm lịch.")).toBeTruthy();
    expect(screen.getByText(/id: personal-calendar/)).toBeTruthy();   // the front matter, shown as code
    expect(screen.getByText(/· 4 tệp/)).toBeTruthy();
    expect(screen.queryByText(/lệnh/)).toBeNull();
    expect(screen.getByRole("link", { name: "Tải skill Lịch cá nhân về (.zip)" }).getAttribute("href"))
      .toBe("/v1/skills/builtin/personal-calendar/download");
    expect(screen.getByText("skills/personal_calendar/")).toBeTruthy();
    const tree = screen.getByRole("navigation", { name: "Tệp của skill Lịch cá nhân" });
    expect(within(tree).getAllByRole("button").map(button => button.textContent))
      .toEqual(["≡SKILL.md", "▾references/", "▸data/", "≡cau_hoi_mau.md", "▸scripts/"]);
    fireEvent.click(within(tree).getByRole("button", { name: "cau_hoi_mau.md" }));
    expect(await screen.findByText("Câu hỏi mẫu về lịch.")).toBeTruthy();
    fireEvent.click(within(tree).getByRole("button", { name: "data/" }));
    fireEvent.click(within(tree).getByRole("button", { name: "big.bin" }));
    expect(await screen.findByText(/không xem được ở đây/)).toBeTruthy();
    expect(calls.some(call => call.url.endsWith("big.bin"))).toBe(false);
    fireEvent.click(within(tree).getByRole("button", { name: "scripts/" }));   // the code folder starts closed
    fireEvent.click(within(tree).getByRole("button", { name: "skill.py" }));
    expect(await screen.findByText("SKILL = Skill(id='personal-calendar')")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "← Tất cả skill" }));
    expect(await screen.findByText("Hỏi đáp sinh viên")).toBeTruthy();
  });

  it("opens an extension skill's folder from user_skills/, code included", async () => {
    const calls = server({
      "GET /v1/skills": () => LIST,
      "GET /v1/skills/installed/study-plan/files": () => ({ id: "study-plan", name: "Kế hoạch ôn thi", description: "Lập kế hoạch",
        folder: "study-plan", root: "user_skills/study-plan/", version: "1.0.0", files: [
          { path: "examples/two-weeks.md", size: 20, text: true },
          { path: "skill.md", size: 50, text: true },
          { path: "skill.yaml", size: 30, text: true },
          { path: "tools/blocks.py", size: 40, text: true },
        ] }),
      "GET /v1/skills/installed/study-plan/files/skill.md": () => ({ path: "skill.md", content: ["# Kế hoạch", "", "Các bước ôn."].join("\n") }),
      "GET /v1/skills/installed/study-plan/files/tools/blocks.py": () => ({ path: "tools/blocks.py", content: "def blocks(): pass" }),
    });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem thư mục skill Kế hoạch ôn thi" }));
    expect(await screen.findByText("Các bước ôn.")).toBeTruthy();
    expect(screen.getByText("user_skills/study-plan/")).toBeTruthy();
    const tree = screen.getByRole("navigation", { name: "Tệp của skill Kế hoạch ôn thi" });
    expect(within(tree).getAllByRole("button").map(button => button.textContent))
      .toEqual(["≡skill.md", "▾examples/", "≡two-weeks.md", "▸tools/", "·skill.yaml"]);
    fireEvent.click(within(tree).getByRole("button", { name: "tools/" }));
    fireEvent.click(within(tree).getByRole("button", { name: "blocks.py" }));
    expect(await screen.findByText("def blocks(): pass")).toBeTruthy();
    expect(calls.some(call => call.url.includes("/builtin/"))).toBe(false);
    const download = screen.getByRole("link", { name: "Tải skill Kế hoạch ôn thi về (.zip)" });
    expect(download.getAttribute("href")).toBe("/v1/skills/installed/study-plan/download");
    expect(download.getAttribute("download")).toBe("study-plan.zip");
  });

  it("shows the raw SKILL.md on «Mã nguồn»", async () => {
    server({
      "GET /v1/skills": () => LIST,
      "GET /v1/skills/builtin/student-qa/files": () => ({ id: "student-qa", name: "Hỏi đáp sinh viên", description: "Tra cứu",
        folder: "student_qa", files: [{ path: "SKILL.md", size: 10, text: true }] }),
      "GET /v1/skills/builtin/student-qa/files/SKILL.md": () => ({ path: "SKILL.md", content: "---\nid: student-qa\n---\n**Đậm**" }),
    });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem thư mục skill Hỏi đáp sinh viên" }));
    expect(await screen.findByText("Đậm")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Mã nguồn" }));
    expect(screen.getByText(/\*\*Đậm\*\*/)).toBeTruthy();
  });

  it("turns an uploaded skill off with PATCH and reloads", async () => {
    const calls = server({ "GET /v1/skills": () => LIST, "PATCH /v1/skills/study-plan": () => ({}) });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Tắt" }));
    await waitFor(() => expect(calls.filter(call => call.url === "/v1/skills")).toHaveLength(2));
    const patch = calls.find(call => call.init?.method === "PATCH")!;
    expect(JSON.parse(String(patch.init!.body))).toEqual({ enabled: false });
  });

  it("publishes a reviewed version and the buttons work again afterwards", async () => {
    const calls = server({
      "GET /v1/skills": () => LIST,
      "GET /v1/skills/notes/versions/1.0.0": () => ({ manifest: { name: "Ghi chú", version: "1.0.0", description: "Tóm tắt",
        publisher: "SV" }, content_hash: "abc", files: ["SKILL.md"], instructions: "Hướng dẫn" }),
      "POST /v1/skills/notes/versions/1.0.0/publish": () => ({}),
    });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem" }));
    const publish = await screen.findByRole("button", { name: "Duyệt và bật" });
    fireEvent.click(publish);
    expect(await screen.findByText("Đã duyệt và bật Ghi chú v1.0.0.")).toBeTruthy();
    expect(calls.some(call => call.url.endsWith("/publish"))).toBe(true);
  });

  it("sends a SKILL.md as Markdown and says when files were left out", async () => {
    const calls = server({ "GET /v1/skills": () => LIST,
      "POST /v1/skills": () => ({ name: "pdf", version: "1.0.0", skipped: ["scripts/fill.py"] }) });
    render(<SkillsPage />);
    await screen.findByText("Lịch cá nhân");
    const input = screen.getByLabelText("Chọn tệp ZIP hoặc SKILL.md");
    const sent = () => calls.filter(call => call.init?.method === "POST")
      .map(call => new Headers(call.init!.headers).get("Content-Type"));
    fireEvent.change(input, { target: { files: [new File(["---"], "SKILL.md")] } });
    expect(await screen.findByText(/Đã tải pdf v1\.0\.0.*Có tệp BK-Agent không dùng được/)).toBeTruthy();
    expect(sent()).toEqual(["text/markdown"]);
    fireEvent.change(input, { target: { files: [new File(["PK"], "pdf.skill")] } });
    await waitFor(() => expect(sent()).toEqual(["text/markdown", "application/zip"]));
  });

  it("shows what a shared skill brings into the prompt and what was left out", async () => {
    server({
      "GET /v1/skills": () => LIST,
      "GET /v1/skills/notes/versions/1.0.0": () => ({
        manifest: { name: "notes", version: "1.0.0", description: "Notes", publisher: "x", standard: true, skipped: ["scripts/a.py", "logo.png"],
                    scripts: [{ name: "total", entry: "scripts/total.py", description: "Cộng một cột" }], unrunnable: ["scripts/plot.py: cần thư viện ngoài: pandas"] },
        content_hash: "abc", files: ["SKILL.md"], instructions: "Hướng dẫn",
        references: [{ path: "references/a.md", when: ["a", "*"], content: "Nội dung A" },
                     { path: "references/b.md", when: ["b"], content: "Nội dung B" }] }),
    });
    render(<SkillsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem" }));
    expect(await screen.findByText(/Tệp không dùng được nên đã bỏ: scripts\/a\.py, logo\.png\./)).toBeTruthy();
    expect(screen.getByText(/viết cho agent khác/).textContent).toContain("chạy các script liệt kê dưới đây");
    expect(screen.getByText(/Cộng một cột/).textContent).toContain("scripts/total.py");
    expect(screen.getByText(/cần thư viện ngoài: pandas/)).toBeTruthy();
    expect(screen.getByText(/luôn đi cùng skill/).textContent).toContain("references/a.md");
    expect(screen.getByText(/đi cùng khi câu hỏi có: b/).textContent).toContain("references/b.md");
    expect(screen.getByText("Nội dung A")).toBeTruthy();
  });

  it("refuses a file over 2 MB before uploading", async () => {
    const calls = server({ "GET /v1/skills": () => LIST });
    render(<SkillsPage />);
    await screen.findByText("Lịch cá nhân");
    const big = new File([new Uint8Array(2 * 1024 * 1024 + 1)], "big.zip", { type: "application/zip" });
    fireEvent.change(screen.getByLabelText("Chọn tệp ZIP hoặc SKILL.md"), { target: { files: [big] } });
    expect(await screen.findByText("Tệp skill tối đa 2 MB.")).toBeTruthy();
    expect(calls.some(call => call.init?.method === "POST")).toBe(false);
  });

  it("shows a Vietnamese message when the list cannot load", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    render(<SkillsPage />);
    expect(await screen.findByText(/Không kết nối được/)).toBeTruthy();
  });
});
