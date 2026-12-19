import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { buildCommands, fold, matchCommand } from "./commands";
import { SearchDialog } from "./SearchDialog";

afterEach(() => vi.restoreAllMocks());

const make = (insert?: (text: string) => void) => buildCommands({
  pages: [{ href: "/skills", label: "Skills", icon: null }], newChat: vi.fn(), chooseTheme: vi.fn(), insert,
  skills: [{ id: "personal-calendar", name: "Lịch cá nhân" }],
});

describe("Ctrl+K commands", () => {
  it("match without accents", () => {
    expect(fold("Giao diện Tối")).toBe("giao dien toi");
    const dark = make().find(command => command.id === "theme:dark")!;
    expect(matchCommand(dark, "giao dien toi")).toBe(true);
    expect(matchCommand(dark, "sáng")).toBe(false);
  });

  it("turn the motion off and on", () => {
    const off = make().find(command => command.id === "motion:off")!;
    expect(matchCommand(off, "hieu ung")).toBe(true);
    off.run();
    expect(document.documentElement.dataset.motion).toBe("off");
    make().find(command => command.id === "motion:on")!.run();
    expect(document.documentElement.dataset.motion).toBeUndefined();
  });

  it("put a skill in the box only on the chat page, without sending it", () => {
    expect(make().some(command => command.id.startsWith("skill:"))).toBe(false);
    const insert = vi.fn();
    make(insert).find(command => command.id === "skill:personal-calendar")!.run();
    expect(insert).toHaveBeenCalledWith("Dùng skill Lịch cá nhân: ");
  });

  it("show above the conversations, and only commands after >", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"sessions": [{"id": "s1", "title": "Học phí"}]}'));
    const onClose = vi.fn();
    const commands = make();
    render(<SearchDialog open onClose={onClose} onOpen={vi.fn()} commands={commands} />);
    expect(await screen.findByRole("button", { name: "Học phí" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Lệnh" })).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: ">co chu lon" } });
    expect(screen.queryByRole("button", { name: "Học phí" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Cỡ chữ: Lớn/ }));
    expect(onClose).toHaveBeenCalled();
    expect(document.documentElement.dataset.text).toBe("large");
  });
});
