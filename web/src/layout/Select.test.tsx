import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Select } from "./Select";

const OPTIONS = [{ value: "", label: "Theo model mặc định" }, { value: "a", label: "deepseek-v4.1-flash" },
                 { value: "b", label: "Ollama · qwen2.5:7b" }];

function Harness({ onChange = () => {} }: { onChange?: (value: string) => void }) {
  const [value, setValue] = useState("");
  return <Select label="Model" value={value} options={OPTIONS} onChange={next => { setValue(next); onChange(next); }} />;
}

describe("Select", () => {
  it("opens on click, shows the chosen option with a check and closes after a choice", () => {
    const changed = vi.fn();
    render(<Harness onChange={changed} />);
    const button = screen.getByRole("combobox", { name: "Model" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(button);
    expect(screen.getByRole("option", { name: "Theo model mặc định" }).getAttribute("aria-selected")).toBe("true");
    fireEvent.click(screen.getByRole("option", { name: "Ollama · qwen2.5:7b" }));
    expect(changed).toHaveBeenCalledWith("b");
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(button.textContent).toBe("Ollama · qwen2.5:7b");
  });

  it("works with the keyboard: arrows, Enter, Escape and a first letter", () => {
    const changed = vi.fn();
    render(<Harness onChange={changed} />);
    const button = screen.getByRole("combobox", { name: "Model" });
    fireEvent.keyDown(button, { key: "ArrowDown" });          // opens on the chosen option
    fireEvent.keyDown(button, { key: "ArrowDown" });
    expect(button.getAttribute("aria-activedescendant")).toBe(screen.getByRole("option", { name: /deepseek/ }).id);
    fireEvent.keyDown(button, { key: "Enter" });
    expect(changed).toHaveBeenLastCalledWith("a");
    fireEvent.keyDown(button, { key: "Enter" });
    fireEvent.keyDown(button, { key: "o" });                   // jumps to "Ollama…"
    fireEvent.keyDown(button, { key: "Enter" });
    expect(changed).toHaveBeenLastCalledWith("b");
    fireEvent.keyDown(button, { key: " " });
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(changed).toHaveBeenCalledTimes(2);                  // Escape chose nothing
  });

  it("closes on a click elsewhere without choosing", () => {
    const changed = vi.fn();
    render(<Harness onChange={changed} />);
    fireEvent.click(screen.getByRole("combobox", { name: "Model" }));
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(changed).not.toHaveBeenCalled();
  });
});
