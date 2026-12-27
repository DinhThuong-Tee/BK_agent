import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Session } from "../api/chat";
import { ConversationList } from "./ConversationList";

describe("ConversationList", () => {
  it("is one tab stop per row; → and ← reach the row's buttons", () => {
    const none = vi.fn();
    render(<ConversationList sessions={[{ id: "a", title: "Học phí" }, { id: "b", title: "Lịch thi" }] as Session[]} error="" activeId="a" busy={false}
                             hasMore={false} loadingMore={false} onRetry={none} onMore={none} onOpen={none} onPin={none} onRename={none} onDelete={none} />);
    const stops = screen.getAllByRole("button").filter(button => button.tabIndex === 0);
    expect(stops.map(button => button.textContent)).toEqual(["Học phí", "Lịch thi"]);
    stops[0].focus();
    fireEvent.keyDown(stops[0], { key: "ArrowRight" });
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Ghim cuộc trò chuyện Học phí");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowLeft" });
    expect(document.activeElement).toBe(stops[0]);
  });
});
