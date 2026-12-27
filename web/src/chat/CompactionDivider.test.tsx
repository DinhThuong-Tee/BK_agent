import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CompactionDivider } from "./CompactionDivider";

it("says how many old messages were summarised, the tokens only in the tooltip", () => {
  render(<CompactionDivider info={{ folded: 16, messages: 16, tokens_before: 6000, tokens_after: 1500, count: 1, at: 0 }} />);
  expect(screen.getByRole("separator").textContent).toBe("BK-Agent đã tóm tắt 16 tin cũ");
  expect(screen.getByRole("separator").title).toContain("−75%");
});
