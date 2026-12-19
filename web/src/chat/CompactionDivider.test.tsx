import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CompactionDivider } from "./CompactionDivider";

it("says how many old messages were summarised and the tokens saved", () => {
  render(<CompactionDivider info={{ folded: 16, messages: 16, tokens_before: 6000, tokens_after: 1500, count: 1, at: 0 }} />);
  expect(screen.getByRole("separator").textContent).toContain("Đã tóm tắt 16 tin cũ");
  expect(screen.getByRole("separator").textContent).toContain("−75%");
});
