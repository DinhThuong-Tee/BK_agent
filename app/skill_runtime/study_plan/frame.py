"""The days and hours of a study plan are the app's; the answer model writes what each session is about
(``Skill.answer_frame`` of study-plan, app/core/agent/answer.py).

The model reads the sessions as numbers («3 = T5 31/12») and writes ``| Buổi | Phần | Việc làm | Tự kiểm tra |`` with them.
The app puts the days and hours in, adds the spare sessions and the total, also while the text is being streamed. To
change the plan the chat shows, the model writes one line, «Sửa: T6 → T7» (edits.py), and the app shows the whole table
again: the sessions moved, what each is about kept, the spare session in another place when it lost its own. Until
2026-12-29 the model copied all 25 rows for that, mostly twice, 35 to 70 seconds.

A table the model writes with its own days is left as it is: plan_check.py checks it, as it checks every plan.
"""
from __future__ import annotations

import re
from datetime import datetime
from functools import partial

from app.core.memory import context as memory_context
from app.core.skills.api import AnswerFrame
from app.skill_runtime.personal_calendar import plan_check, plan_rows
from app.skill_runtime.personal_calendar.plan_rows import PlanRow
from app.skill_runtime.study_plan import edits, layout
from app.skill_runtime.study_plan.sessions import Plan, Table

HEADING = '## Kế hoạch học tập'
NO_SPARE = re.compile(r'(?:không|khỏi|bỏ|đừng)\s+(?:\w+\s+){0,3}dự phòng', re.IGNORECASE)
COUNTS = {'một': 1, 'hai': 2, 'ba': 3, 'bốn': 4, 'năm': 5, 'sáu': 6, 'bảy': 7}
COUNT = rf"([1-7]|{'|'.join(COUNTS)})"
# «tuần 3 buổi», «mỗi tuần ba buổi», «3 buổi một tuần»; «trong 4 tuần 6 buổi» is six in all
PER_WEEK = re.compile(rf'(?<!\d)(?<![02-9]\s)\btuần\s+(?:học\s+)?{COUNT}\s+buổi|\b{COUNT}\s+buổi\s*(?:/|một|mỗi|1|trên)\s*tuần', re.IGNORECASE)
TOTAL_BEGUN = re.compile(r'[ \t*_-]*tổng\b', re.IGNORECASE)

TASK = """

App tự xếp ngày giờ cho kế hoạch này, bạn chỉ viết nội dung từng buổi. Phần dưới đây thay cho mọi chỉ dẫn ở trên về cột Ngày, cột Giờ, buổi dự phòng, ngày nghỉ và tổng giờ:
- Bảng có đúng bốn cột `| Buổi | Phần | Việc làm | Tự kiểm tra |`; cột Buổi chỉ ghi số của buổi. App đổi số thành ngày giờ, tự thêm dòng dự phòng của từng tuần, và tự ghi ngay dưới bảng tổng giờ, buổi dự phòng, ngày nghỉ. Không viết các điều đó, kể cả trong lời giải thích.
- Sinh viên chỉ thấy ngày giờ, không thấy số buổi: trong Việc làm, Tự kiểm tra và lời giải thích gọi buổi khác bằng tên phần của nó («chữa bài sai phần Vòng lặp và List»), không ghi «buổi 5–8»."""
NEW_TASK = """
- plan_frame: các buổi app đã xếp, theo tuần. Viết bảng đủ các buổi này, mỗi buổi một dòng, theo thứ tự số; buổi cuối mỗi tuần để ôn lại hoặc chữa bài sai. Chỉ bỏ bớt số khi sinh viên muốn ít buổi hơn; cần thêm buổi ở chỗ còn trống thì cột Buổi ghi ngày, ví dụ `CN 03/01`."""
EDIT_TASK = """
- plan_now: kế hoạch đang hiện cho sinh viên. Để sửa nó, ngay dưới tiêu đề viết MỘT dòng `Sửa: …`; app thay dòng đó bằng cả bảng đã sửa. Nhiều việc thì ngăn bằng dấu `;`:
  `Sửa: T6 → T7` chuyển mọi buổi T6 sang T7 cùng tuần; `4 → CN 03/01 20:00` chuyển buổi 4; `tất cả → 06:00` đổi giờ; `dự phòng → CN`; `4 → bỏ`; `4 → CN 20:00` là Chủ nhật CÙNG tuần với buổi 4 (chỉ ghi thứ, app tự tính ngày); `Sửa: nội dung` khi ngày giờ giữ nguyên.
  App giữ nội dung của các buổi, và khi buổi dự phòng bị chiếm chỗ thì tự dời nó sang khoảng trống sau buổi học cuối tuần. Vì vậy KHÔNG chép lại các buổi không đổi nội dung. Chỉ khi có buổi đổi nội dung mới viết thêm bảng bốn cột, ngay dưới dòng `Sửa:`, gồm đúng những buổi đó; buổi thêm mới thì cột Buổi ghi ngày.
  Sau đó một hai câu nói đã sửa gì, rồi hỏi sinh viên muốn sửa gì nữa."""
BOTH_TASK = """
- Có cả hai: số trong dòng `Sửa:` và trong bảng dưới nó là số của plan_now. Chỉ dùng plan_frame (xếp theo lần tìm giờ vừa rồi) khi sinh viên muốn học vào các thứ khác hẳn, đổi độ dài buổi, đổi hạn, hoặc muốn một kế hoạch khác: khi đó không viết dòng `Sửa:`, viết bảng đủ mọi buổi của plan_frame."""


def build(goal: str, trace: list[dict], earlier: list[dict], now: datetime) -> AnswerFrame | None:
    """The sessions this answer may use: the plan the chat shows, a new one laid out from this run's search, or both when
    that search asked for other days or hours than the plan has. None without either (a plan by weeks, a question)."""
    here, kept = plan_check.searches(trace), plan_check.searches(earlier)
    text = memory_context.latest_plan()
    rows = [row for row in plan_rows.read(text, now) if not row.rest and not row.exam] if HEADING in text else []
    if not any(not row.spare and row.day >= now.date().isoformat() for row in rows):
        rows = []  # over: a plan made now is a new one
    slots = [] if rows and _same_hours(here, rows, now) else layout.latest(here, now)
    shown = Plan(rows, layout.places(kept + here, now), now) if rows else None
    new = Plan(layout.fresh(slots, not NO_SPARE.search(goal), _per_week(goal)), slots, now, known=False) if slots else None
    if shown is None and new is None:
        return None
    task = TASK + (EDIT_TASK if shown else '') + (NEW_TASK if new else '') + (BOTH_TASK if shown and new else '')
    data = {name: plan.listed() for name, plan in (('plan_now', shown), ('plan_frame', new)) if plan is not None}
    return AnswerFrame(task, data, partial(fill, shown=shown, new=new))


def _per_week(goal: str) -> int:
    """How many sessions a week the student asks for; 0 when not said. The model kept to it in one run of two."""
    found = PER_WEEK.search(goal)
    count = (found[1] or found[2]).lower() if found else '0'
    return COUNTS.get(count) or int(count)


def _same_hours(searches: list[dict], rows: list[PlanRow], now: datetime) -> bool:
    """Whether the run looked again at the hours the plan already has, or only for a place on other weekdays: its
    sessions then stay where they are. Without a search too."""
    ahead = [row for row in rows if row.day >= now.date().isoformat()]
    asked = [search.get('arguments') or {} for search in searches]
    days = lambda one: set(one.get('weekdays') or range(7))
    if not {day for one in asked for day in days(one)} & {layout.weekday(row.day) for row in ahead if not row.spare}:
        return True

    def fits(one: dict, row: PlanRow) -> bool:
        return (row.day <= str(one.get('to_day') or row.day) and layout.weekday(row.day) in days(one)
                and str(one.get('window_start') or '00:00')[:5] <= row.start
                and (row.end or row.start) <= str(one.get('window_end') or '24:00')[:5]
                and row.length in (0, one.get('duration_minutes') or row.length))
    return all(any(fits(one, row) for one in asked) for row in ahead)


def fill(text: str, done: bool, *, shown: Plan | None, new: Plan | None) -> tuple[str, list[str]]:
    """(the answer as the student reads it, what could not be put in); with ``done`` False, of a text still being
    written, without what is unfinished in it. A line «Sửa: …» changes the plan the chat shows, and so does a table
    without one when there is no new plan: one row would else become the whole plan (2026-12-29). Beside a new plan, a
    table without that line is the new plan."""
    blocks = _blocks(text, done)
    tables = [block for block in blocks if isinstance(block, Table)]
    edit = next((block for block in blocks if isinstance(block, re.Match)), None)
    if edit is None and not tables:
        return '\n'.join(blocks), []
    problems: list[str] = []
    if edit is not None or new is None:
        parts = {id(edit or tables[0]): (shown or new).edited(edit[1] if edit else '', tables, problems, done)}
    else:
        parts = dict(zip(map(id, tables), new.written(tables, problems)))
    lines: list[str] = []
    for block in blocks:
        if isinstance(block, str):
            if not plan_check.TOTAL.match(block):  # the app's own total is under the table
                lines.append(block)
        elif part := parts.get(id(block)):
            lines += [*([''] if lines and lines[-1].strip() else []), *part, '']
    filled = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines))
    if HEADING not in filled:  # the next turns find the plan by it (memory_context.latest_plan)
        filled = f'{HEADING}\n\n{filled.lstrip()}'
    return filled.rstrip() if done else filled, problems


def _blocks(text: str, done: bool) -> list:
    """The text's lines, with each numbered table (``Table``) and the line «Sửa: …» (its match) as one block. A row, a line
    «Sửa: …» or a total still being written is held back."""
    lines, blocks, table = text.split('\n'), [], None
    for index, line in enumerate(lines):
        whole = done or index < len(lines) - 1
        cells = plan_rows.split_row(line) if line.lstrip().startswith('|') else None
        if table is not None:
            if cells is not None:
                if whole:
                    table.rows.append(cells)
                continue
            if not whole and not line.strip():  # the next line may be another row
                continue
            table.ended, table = True, None
        table = Table.of(cells) if cells is not None else None
        block = table or edits.LINE.fullmatch(line) or line
        if whole or (block is line and cells is None and not TOTAL_BEGUN.match(line)):
            blocks.append(block)
    if table is not None and done:
        table.ended = True
    return blocks
