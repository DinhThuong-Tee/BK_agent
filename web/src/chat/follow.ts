// Following the newest text of the conversation. While an answer streams in, the list goes down with it only as long
// as the student is at the bottom; one who scrolled up to read stays there, and «Xuống cuối» (ChatPage) takes them back.
import { useCallback, useRef, useState, type RefObject } from "react";

/** px left above a turn put at the top of the list. */
const ABOVE = 12;

/** px from the bottom that still count as being at the bottom. */
export const NEAR = 80;

export function useFollow(list: RefObject<HTMLElement>) {
  const following = useRef(true);
  const seen = useRef({ top: 0, height: 0 });
  const [away, setAway] = useState(false);

  /** Notice where the student has scrolled to; returns the distance from the bottom. A list that only grew has not
   *  been scrolled. Any move up leaves the bottom at once (a wheel step can be shorter than NEAR, and the next words
   *  would pull it back), except when the list became shorter and the browser moved it. */
  const track = useCallback((): number => {
    const node = list.current;
    if (!node) return 0;
    const fromBottom = node.scrollHeight - node.clientHeight - node.scrollTop;
    if (node.scrollTop !== seen.current.top) {
      const up = node.scrollTop < seen.current.top && node.scrollHeight >= seen.current.height;
      following.current = fromBottom <= (up ? 1 : NEAR);
    }
    seen.current = { top: node.scrollTop, height: node.scrollHeight };
    setAway(!following.current && fromBottom > NEAR);
    return fromBottom;
  }, [list]);

  /** Go to the bottom, or to the place ``offset`` px above it where the student was reading. */
  const toBottom = useCallback((offset = 0): number => {
    const node = list.current;
    if (!node) return offset;
    node.scrollTop = node.scrollHeight - node.clientHeight - offset;
    seen.current = { top: node.scrollTop, height: node.scrollHeight };
    following.current = offset <= NEAR;
    setAway(!following.current);
    return offset;
  }, [list]);

  /** Put ``turn`` at the top edge, or as near as the end of the list lets it: a conversation just opened. */
  const toTurn = useCallback((turn: HTMLElement): number => {
    const node = list.current;
    if (!node) return 0;
    node.scrollTop = turn.offsetTop - node.offsetTop - ABOVE;
    const fromBottom = node.scrollHeight - node.clientHeight - node.scrollTop;
    seen.current = { top: node.scrollTop, height: node.scrollHeight };
    following.current = fromBottom <= 1;
    setAway(fromBottom > NEAR);
    return fromBottom;
  }, [list]);

  /** After the turns changed: down with them, or stay with the student who is reading above. */
  const settle = useCallback((): number => {
    const fromBottom = track();
    return following.current ? toBottom() : fromBottom;
  }, [track, toBottom]);

  /** The next change goes to the bottom wherever the student is: a message they just sent. */
  const follow = useCallback(() => {
    const node = list.current;
    if (node) seen.current = { top: node.scrollTop, height: node.scrollHeight };
    following.current = true;
  }, [list]);

  return { away, track, toBottom, toTurn, settle, follow };
}
