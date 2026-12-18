import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DisplaySection } from "./DisplaySection";

describe("DisplaySection", () => {
  it("applies and keeps the text size and density at once", () => {
    render(<DisplaySection />);
    fireEvent.click(screen.getByRole("radio", { name: /Lớn/ }));
    expect(document.documentElement.dataset.text).toBe("large");
    expect(localStorage.getItem("bk-text-size")).toBe("large");
    fireEvent.click(screen.getByRole("radio", { name: /Gọn/ }));
    expect(document.documentElement.dataset.density).toBe("compact");
    fireEvent.click(screen.getByRole("radio", { name: /Vừa/ }));
    expect(document.documentElement.dataset.text).toBeUndefined();
  });
});
