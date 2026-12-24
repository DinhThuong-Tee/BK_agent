// The clash-free class choices of a term (plan_classes, mcp_servers/services/academic_registration/timetable_card.py),
// one weekly grid per option, turned with ‹ › or the arrow keys (owner, 2026-12-24: three long tables were cut at the
// answer's length limit). A grid column is a day, a block's place and height are its clock times; two classes at the
// same time meet in different weeks (the planner allows no clash) and stand side by side. What it shows is in the action, so a
// replayed card works the same; «Chọn lớp cố định» (FixedClassesPanel) plans again through the app's read-only route, with
// no model call, and the new options stay on the card only.
import { memo, useEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import type { ActionOf } from "../api/chat";
import { api, json } from "../api/client";
import { COPY_ICONS, useCopy } from "../chat/copy";
import { FixedClassesPanel, PLAN } from "./FixedClassesPanel";
import type { CardProps } from "./types";

type Option = ActionOf<"timetable_options">;
type Class = Option["classes"][number];
type Meeting = NonNullable<Class["meetings"]>[number];
export type Block = { row: Class; meeting: Meeting; from: number; to: number; lane: number; lanes: number };

const DAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"] as const;
const DAY_NAMES: Record<string, string> = {
  T2: "Thứ hai", T3: "Thứ ba", T4: "Thứ tư", T5: "Thứ năm", T6: "Thứ sáu", T7: "Thứ bảy", CN: "Chủ nhật" };
const NOTHING: Option["options"][number] = { class_codes: [], summary: "" };
const HUES = [215, 150, 32, 280, 350, 185, 95, 320, 55, 245, 10, 125];  // one per course, at most 12 courses a plan
const PIXELS = 1.16;  // per minute: two periods (90 minutes) hold a name of two lines, both codes and the room
const FEW_WEEKS = 10;  // a class meeting this seldom (a lab, every other week) says its weeks in the block
const POPUP_WIDTH = 288;
const SESSIONS: Record<string, string> = { S: "sáng", C: "chiều", T: "tối" };

const minutes = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3, 5));

/** "22,25-27" -> [22, 25, 26, 27]: the weeks written out. «Tuần chẵn/lẻ» would be wrong: the week off in the middle of
 *  the term turns 25, 27, 29, 31 into 34, 36, 38, 40. */
export function weekList(weeks: string): number[] {
  return weeks.split(",").flatMap(part => {
    const [from, to = from] = part.split("-").map(Number);
    return part && from <= to ? Array.from({ length: to - from + 1 }, (_, at) => from + at) : [];
  });
}

/** One day's blocks: those overlapping in time share the column's width. */
export function layOut(found: { row: Class; meeting: Meeting }[]): Block[] {
  const sorted = found
    .map(item => ({ ...item, from: minutes(item.meeting.start), to: minutes(item.meeting.end), lane: 0, lanes: 1 }))
    .sort((a, b) => a.from - b.from || a.to - b.to);
  let group: Block[] = [];
  let end = -1;
  const close = () => {
    const lanes = Math.max(1, ...group.map(block => block.lane + 1));
    group.forEach(block => { block.lanes = lanes; });
    group = [];
  };
  for (const block of sorted) {
    if (block.from >= end) close();
    const taken = new Set(group.filter(other => other.to > block.from).map(other => other.lane));
    while (taken.has(block.lane)) block.lane += 1;
    group.push(block);
    end = group.length === 1 ? block.to : Math.max(end, block.to);
  }
  close();
  return sorted;
}

/** A day with classes side by side is wider, a free day narrower, so the codes stay readable. */
function columnWidth({ blocks }: { blocks: Block[] }): string {
  const lanes = Math.max(0, ...blocks.map(block => block.lanes));
  return lanes === 0 ? "minmax(48px, 0.5fr)" : lanes === 1 ? "minmax(90px, 1fr)" : `minmax(${86 * lanes}px, ${0.95 * lanes}fr)`;
}

function describe({ row, meeting }: Block): string {
  return [`${row.course_code} ${row.title}`.trim(), `${meeting.kind} lớp ${meeting.class_code}`,
    `${DAY_NAMES[meeting.day]} ${meeting.start}–${meeting.end}`, meeting.weeks && `tuần ${weekList(meeting.weeks).join(", ")}`,
    meeting.room && `phòng ${meeting.room}`].filter(Boolean).join(", ");
}

/** A code that is copied by pressing it. */
function CopyCode({ code, what }: { code: string; what: string }) {
  const [label, copied, copy] = useCopy(code, `Sao chép ${what} ${code}`);
  return (
    <button type="button" className="timetable-code" title={label} aria-label={label} onClick={copy}>
      <span>{code}</span>{copied ? COPY_ICONS.done : COPY_ICONS.copy}
    </button>
  );
}

type Open = { block: Block; left: number; top: number };

/** The whole of one block, beside it: names, codes to copy, every week, the room. */
function BlockPopup({ open, hold, release, kept, keep }: { open: Open; hold(): void; release(): void; kept: boolean; keep?: () => void }) {
  const { row, meeting } = open.block;
  const box = useRef<HTMLDivElement>(null);
  const [top, setTop] = useState(open.top);
  useEffect(() => {  // kept inside the card: its height is known once drawn
    const card = box.current?.offsetParent as HTMLElement | null;
    if (box.current && card) setTop(Math.max(8, Math.min(open.top, card.clientHeight - box.current.offsetHeight - 8)));
  }, [open]);
  const weeks = weekList(meeting.weeks);
  const other = meeting.class_code !== row.class_code;
  return (
    <div ref={box} className="timetable-popup" role="dialog" aria-label={`Chi tiết lớp ${meeting.class_code}`}
         style={{ left: open.left, top, width: POPUP_WIDTH }} onMouseEnter={hold} onMouseLeave={release}>
      <strong>{row.title || row.course_code}</strong>
      <dl>
        <dt>Mã môn</dt><dd>{row.course_code ? <CopyCode code={row.course_code} what="mã môn" /> : "—"}</dd>
        <dt>Mã lớp</dt><dd><CopyCode code={meeting.class_code} what="mã lớp" /></dd>
        <dt>Loại lớp</dt><dd>{meeting.kind || "—"}{other && ` (đi kèm lớp ${row.kind} ${row.class_code})`}</dd>
        <dt>Thời gian</dt>
        <dd>{DAY_NAMES[meeting.day]}, {meeting.start}–{meeting.end}
          {meeting.periods && ` (${SESSIONS[meeting.session ?? ""] ?? ""} tiết ${meeting.periods})`}</dd>
        <dt>Tuần học</dt><dd>{weeks.length ? <>{weeks.join(", ")} <small>({weeks.length} tuần)</small></> : "File không ghi"}</dd>
        <dt>Phòng</dt><dd>{meeting.room || "File không ghi"}</dd>
        {!other && row.seats && <><dt>Đã đăng ký</dt><dd>{row.seats}</dd></>}
        {!other && row.note && <><dt>Ghi chú</dt><dd>{row.note}</dd></>}
      </dl>
      {keep && <button type="button" className="timetable-keep" aria-pressed={kept} onClick={keep}>
        {kept ? `Bỏ cố định lớp ${row.class_code}` : `Cố định lớp ${row.class_code}`}</button>}
    </div>
  );
}

export const TimetableOptionsCard = memo(function TimetableOptionsCard({ action: first }: CardProps<"timetable_options">) {
  const [action, setAction] = useState<Option>(first);  // replaced when the card plans again
  const [fixed, setFixed] = useState<string[]>(first.fixed_classes ?? []);
  const [choosing, setChoosing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ask = useMemo(() => ({ course_codes: first.course_codes ?? [], semester: first.semester, wishes: first.wishes ?? "", cohort: first.cohort ?? "" }), [first]);
  const canChoose = ask.course_codes.length > 0;
  const [index, setIndex] = useState(0);
  const count = action.options.length;
  const option = action.options[index] ?? NOTHING;
  const byCode = useMemo(() => new Map(action.classes.map(row => [row.class_code, row])), [action]);
  const hues = useMemo(() => {
    const courses = [...new Set(action.classes.map(row => row.course_code || row.class_code))];
    return new Map(courses.map((course, at) => [course, HUES[at % HUES.length]]));
  }, [action]);
  // The same days and hours for every option, so only the classes move when the option turns.
  const frame = useMemo(() => {
    const all = action.classes.flatMap(row => row.meetings ?? []);
    return {
      days: DAYS.filter(day => day !== "CN" || all.some(meeting => meeting.day === "CN")),
      first: Math.floor(Math.min(...all.map(meeting => minutes(meeting.start)), 7 * 60) / 60) * 60,
      last: Math.ceil(Math.max(...all.map(meeting => minutes(meeting.end)), 12 * 60) / 60) * 60,
    };
  }, [action]);
  const rows = useMemo(() => option.class_codes.map(code => byCode.get(code)).filter((row): row is Class => !!row), [option, byCode]);
  const columns = useMemo(() => frame.days.map(day => ({
    day, blocks: layOut(rows.flatMap(row => (row.meetings ?? []).filter(meeting => meeting.day === day).map(meeting => ({ row, meeting })))),
  })), [frame, rows]);
  const unplaced = rows.filter(row => !row.meetings?.length);
  const [copyLabel, , copy] = useCopy(option.class_codes.join(", "), "Sao chép mã lớp");
  const card = useRef<HTMLElement>(null);
  const [open, setOpen] = useState<Open | null>(null);
  const closing = useRef<number>();
  const hold = () => window.clearTimeout(closing.current);
  const release = () => { hold(); closing.current = window.setTimeout(() => setOpen(null), 180); };  // time to reach it
  useEffect(() => hold, []);
  const show = (block: Block, target: HTMLElement) => {
    hold();
    const frame = card.current;
    if (!frame) return;
    const around = frame.getBoundingClientRect();
    const at = target.getBoundingClientRect();
    const zoom = around.width / frame.offsetWidth || 1;  // «Cỡ chữ» zooms the page (layout/display.ts)
    const [left, right] = [(at.left - around.left) / zoom, (at.right - around.left) / zoom];
    const beside = right + 6 + POPUP_WIDTH <= frame.offsetWidth ? right + 6 : left - 6 - POPUP_WIDTH;
    setOpen({ block, left: Math.max(6, beside), top: (at.top - around.top) / zoom });
  };
  const planned = action.fixed_classes ?? [];
  const changed = fixed.length !== planned.length || fixed.some(code => !planned.includes(code));
  const plan = async (codes: string[]) => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api<{ data: { card?: Option; text?: string } }>(PLAN, json({ ...ask, fixed_classes: codes }));
      if (data.card) { setOpen(null); setIndex(0); setAction(data.card); } else setError(data.text || "Chưa xếp lại được.");
    } catch (cause) {
      setError((cause as Error).message);
    }
    setBusy(false);
  };
  const keep = (code: string) => { setChoosing(true); setFixed(fixed.includes(code) ? fixed.filter(other => other !== code) : [...fixed, code]); };
  const turn = (step: number) => { setOpen(null); setIndex(at => (at + step + count) % count); };
  const onKey = (event: KeyboardEvent) => {
    if (event.key === "Escape") setOpen(null);
    if ((event.target as HTMLElement).closest(".timetable-choices")) return;  // the list scrolls with the arrows
    if (count < 2 || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
    event.preventDefault();
    turn(event.key === "ArrowLeft" ? -1 : 1);
  };
  const hours = Array.from({ length: (frame.last - frame.first) / 60 + 1 }, (_, at) => frame.first + at * 60);
  const place = (from: number) => (from - frame.first) * PIXELS;
  const hue = (row: Class) => ({ "--tt-hue": hues.get(row.course_code || row.class_code) }) as CSSProperties;

  return (
    <section ref={card} className="timetable-card" aria-label={`Các phương án thời khóa biểu${action.semester ? ` kỳ ${action.semester}` : ""}`} onKeyDown={onKey}>
      <header className="timetable-head">
        <button type="button" className="timetable-turn" aria-label="Phương án trước" disabled={count < 2} onClick={() => turn(-1)}>
          <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m12 4.5-5.5 5.5 5.5 5.5" /></svg>
        </button>
        <div className="timetable-title" aria-live="polite">
          <strong>{count ? `Phương án ${index + 1}/${count}` : "Chưa có phương án nào"}{action.semester ? ` · kỳ ${action.semester}` : ""}</strong>
          <span>{option.summary}</span>
        </div>
        <button type="button" className="timetable-turn" aria-label="Phương án sau" disabled={count < 2} onClick={() => turn(1)}>
          <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m8 4.5 5.5 5.5L8 15.5" /></svg>
        </button>
      </header>
      {canChoose && <div className="timetable-plan">
        <button type="button" className="timetable-choose" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
          Chọn lớp cố định{fixed.length ? ` (${fixed.length})` : ""}</button>
        {fixed.length > 0 && <button type="button" className="timetable-choose" disabled={busy} onClick={() => setFixed([])}>Bỏ hết</button>}
        {(changed || busy) && <button type="button" className="timetable-choose is-main" disabled={busy} onClick={() => plan(fixed)}>
          {busy ? <span className="shimmer">Đang xếp…</span> : fixed.length ? `Xếp lại, giữ ${fixed.length} lớp` : "Xếp lại, không cố định lớp nào"}</button>}
      </div>}
      {error && <p className="timetable-note" role="alert">{error}</p>}
      {choosing && <FixedClassesPanel ask={ask} fixed={fixed} setFixed={setFixed} />}
      {(action !== first || !count) && (action.notes?.length ?? 0) > 0 &&
        <ul className="timetable-notes" aria-label="Lưu ý">{action.notes!.map(note => <li key={note}>{note}</li>)}</ul>}
      {count > 0 && <div className="timetable-scroll">
        <div className="timetable-grid" style={{ gridTemplateColumns: ["30px", ...columns.map(columnWidth)].join(" ") }}>
          <span className="timetable-corner" />
          {columns.map(({ day, blocks }) => (
            <span key={day} className={blocks.length ? "timetable-day" : "timetable-day is-off"}>
              <span aria-hidden="true">{day}</span><span className="sr-only">{DAY_NAMES[day]}</span>{!blocks.length && <small>nghỉ</small>}
            </span>
          ))}
          <div className="timetable-hours" aria-hidden="true" style={{ height: place(frame.last) }}>
            {hours.slice(0, -1).map(hour => <span key={hour} style={{ top: place(hour) }}>{hour / 60}h</span>)}
          </div>
          {columns.map(({ day, blocks }) => (
            <ul key={day} className={blocks.length ? "timetable-column" : "timetable-column is-off"}
                style={{ height: place(frame.last), "--tt-hour": `${60 * PIXELS}px` } as CSSProperties} aria-label={DAY_NAMES[day]}>
              {blocks.map(block => (
                <li key={`${block.row.class_code}-${block.meeting.class_code}-${block.from}`} className={open?.block === block ? "timetable-block is-open" : "timetable-block"} tabIndex={0}
                    onMouseEnter={event => show(block, event.currentTarget)} onMouseLeave={release}
                    onFocus={event => show(block, event.currentTarget)} onBlur={release} onClick={event => show(block, event.currentTarget)}
                    style={{ ...hue(block.row), top: place(block.from) + 1, height: (block.to - block.from) * PIXELS - 2,
                             left: `${(100 / block.lanes) * block.lane}%`, width: `${100 / block.lanes}%` }}>
                  <span className="sr-only">{describe(block)}</span>
                  <span aria-hidden="true" className="timetable-block-text">
                    <strong>{planned.includes(block.row.class_code) && <span className="timetable-pin" title="Lớp cố định">★ </span>}{block.row.title || block.row.course_code}</strong>
                    <span>{block.row.course_code} {block.meeting.kind}</span>
                    <span>Lớp {block.meeting.class_code}</span>
                    {block.meeting.room && <span>{block.meeting.room}</span>}
                    {weekList(block.meeting.weeks).length <= FEW_WEEKS && block.meeting.weeks &&
                      <em>Tuần {weekList(block.meeting.weeks).join(", ")}</em>}
                  </span>
                </li>
              ))}
            </ul>
          ))}
        </div>
      </div>}
      {open && <BlockPopup open={open} hold={hold} release={release} kept={fixed.includes(open.block.row.class_code)}
        keep={canChoose ? () => keep(open.block.row.class_code) : undefined} />}
      {unplaced.length > 0 && <p className="timetable-note">Chưa có giờ học trong file: {unplaced.map(row => `${row.course_code} (${row.class_code})`).join(", ")}.</p>}
      {count > 0 && <details className="timetable-list">
        <summary>Danh sách {rows.length} lớp cần đăng ký</summary>
        <table>
          <thead><tr><th>Mã lớp</th><th>Học phần</th><th>Loại</th><th>Lịch học</th><th>ĐK</th></tr></thead>
          <tbody>
            {rows.map(row => (
              <tr key={row.class_code}>
                <td><CopyCode code={row.class_code} what="mã lớp" /></td>
                <td><i className="timetable-dot" style={hue(row)} aria-hidden="true" />{row.course_code}{row.title && <small>{row.title}</small>}</td>
                <td>{row.kind}</td><td>{row.schedule || "—"}</td><td>{row.seats || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>}
      {count > 0 && <footer className="timetable-foot">
        <span>{action === first ? "Rê chuột vào ô để xem đủ và sao chép. Hai ô cạnh nhau cùng giờ là học khác tuần."
          : "Phương án xếp lại chỉ nằm trên thẻ này. Muốn đăng ký, sao chép mã lớp rồi dán vào khung chat."}</span>
        <button type="button" className="chat-action" onClick={copy}>{copyLabel === "Sao chép mã lớp" ? `Sao chép ${option.class_codes.length} mã lớp` : copyLabel}</button>
      </footer>}
    </section>
  );
}, (before, after) => before.action === after.action);
