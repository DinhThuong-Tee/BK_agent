import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useFollow } from "./follow";

/** A list 500 px tall whose content height the test sets; scrollTop stays in range, as in a browser. */
function list(height: number) {
  const node = document.createElement("div");
  let top = 0;
  let content = height;
  const clamp = (value: number) => Math.max(0, Math.min(value, content - 500));
  Object.defineProperties(node, {
    clientHeight: { get: () => 500 }, scrollHeight: { get: () => content },
    scrollTop: { get: () => top, set: (value: number) => { top = clamp(value); } },
  });
  return { node, resize: (value: number) => { content = value; top = clamp(top); } };
}

const opened = (height = 2000) => {
  const box = list(height);
  const { result } = renderHook(() => useFollow({ current: box.node }));
  act(() => { result.current.settle(); });
  const scroll = (top: number) => act(() => { box.node.scrollTop = top; result.current.track(); });
  const write = (value: number) => act(() => { box.resize(value); result.current.settle(); });
  return { ...box, result, scroll, write };
};

describe("useFollow", () => {
  it("opens a conversation at a turn, not at the end, and leaves it there while the list grows", () => {
    const { node, write, result } = opened();
    act(() => { result.current.toTurn({ offsetTop: 1000 } as HTMLElement); });
    expect(node.scrollTop).toBe(988);
    expect(result.current.away).toBe(true);
    write(2400);
    expect(node.scrollTop).toBe(988);
    act(() => { result.current.toTurn({ offsetTop: 2300 } as HTMLElement); });  // a short last turn: the end of the list
    expect(node.scrollTop).toBe(1900);
    write(2500);
    expect(node.scrollTop).toBe(2000);
  });

  it("goes down with an answer while the student is at the bottom", () => {
    const { node, write, result } = opened();
    expect(node.scrollTop).toBe(1500);
    write(2400);  // a long block arrived at once: the list grew, nobody scrolled
    expect(node.scrollTop).toBe(1900);
    expect(result.current.away).toBe(false);
  });

  it("leaves a student who scrolled up where they are reading, and offers the way back", () => {
    const { node, scroll, write, result } = opened();
    scroll(900);
    write(2200);
    write(2600);
    expect(node.scrollTop).toBe(900);
    expect(result.current.away).toBe(true);
    act(() => { result.current.toBottom(); });
    expect(node.scrollTop).toBe(2100);
    expect(result.current.away).toBe(false);
    write(2700);
    expect(node.scrollTop).toBe(2200);  // and follows again
  });

  it("lets go at the first small move up, before the next words pull the list back", () => {
    const { node, scroll, write, result } = opened();
    scroll(1470);
    write(2050);
    expect(node.scrollTop).toBe(1470);
    write(2200);
    expect(result.current.away).toBe(true);  // no scroll event since: the text grew away from the student
  });

  it("follows again once the student is back at the bottom", () => {
    const { node, scroll, write } = opened();
    scroll(900);
    scroll(1450);
    write(2300);
    expect(node.scrollTop).toBe(1800);
  });

  it("keeps following when the finished answer is shorter than the running one", () => {
    const { node, write, result } = opened();
    write(1800);
    expect(node.scrollTop).toBe(1300);
    expect(result.current.away).toBe(false);
  });

  it("goes to the bottom for a message the student sends from above", () => {
    const { node, scroll, write, result } = opened();
    scroll(300);
    act(() => { result.current.follow(); });
    write(2100);
    expect(node.scrollTop).toBe(1600);
  });

  it("returns to a place above the bottom without following", () => {
    const { node, write, result } = opened();
    act(() => { result.current.toBottom(700); });
    expect(node.scrollTop).toBe(800);
    expect(result.current.away).toBe(true);
    write(2500);
    expect(node.scrollTop).toBe(800);
  });
});
