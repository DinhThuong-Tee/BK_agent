"""Course registration mixin: register or drop courses ("Đăng ký học phần") on ctt-sis for the student.

Course codes → profile checks → preview and «Cho phép một lần» → the app opens ctt-sis "Đăng ký học phần" in a tab of
the student's Chrome window (``sis_courses.py``), checks the term and the table, types each code and presses "Đăng ký"
(or ticks the rows and presses "Xóa các HP chọn"), then presses "Gửi đăng ký" and reads the table again. "Gửi đăng ký"
sends the whole table: when the table would hold a course outside the draft, nothing is touched and the student sees
the table and confirms again (``course_table``, part of the draft's hash). The student only signs in to ctt-sis: the
same turn waits for it and goes on by itself (``run_on_sis``). Every end but a sign-in not done closes the window and
says so in the chat.

``RegistrationTaskMixin`` (task_registration.py) inherits this mixin; its shared helpers are imported inside the
methods, since task_registration imports this module.
"""
from __future__ import annotations

import contextvars

from app.core import progress as steps
from app.skill_runtime.academic_registration.qldt_portal import portal

SIS = "ctt-sis (Đào tạo → Đăng ký học phần)"
# Seconds the run waits in the window for the ctt-sis sign-in, then goes on by itself (owner, 2026-12-15). Kept well
# under qldt_portal.RUN_TIMEOUT, so the steps after the sign-in still finish inside it.
SIGN_IN_WAIT = 90
CLOSED_WINDOW = "Mình đã đóng cửa sổ trình duyệt của cổng."
WORKING = "Thao tác trên trang Đăng ký học phần của ctt-sis"


def _stop_pressed() -> bool:
    try:
        steps.checkpoint()
    except steps.Stopped:
        return True
    return False


def run_on_sis(codes, operation, term, allowed):
    """``portal.run("sis_courses", …)``; when ctt-sis asks for the sign-in, the step says so and the same run waits
    ``SIGN_IN_WAIT`` seconds for it, then goes on by itself. Dừng while waiting raises ``Stopped`` (nothing was typed
    or clicked)."""
    steps.report(WORKING)
    result = portal.run("sis_courses", codes, operation, term, allowed)
    if result.get("status") == "authentication_required":
        steps.report("Chờ bạn đăng nhập ctt-sis trong cửa sổ trình duyệt")
        turn = contextvars.copy_context()
        result = portal.run("sis_courses", codes, operation, term, allowed, SIGN_IN_WAIT, lambda: turn.run(_stop_pressed))
        if result.get("status") == "stopped":
            steps.checkpoint()  # raises Stopped
        else:
            steps.report(WORKING)
    return result
LABELS = {"in_table": "có trong bảng đăng ký, đã bấm “Gửi đăng ký”",
          "already_in_table": "đã có trong bảng đăng ký từ trước, không thêm lại",
          "added_not_sent": "đã thêm vào bảng nhưng chưa gửi",
          "not_added": "không thêm được vào bảng",
          "removed": "đã xóa khỏi bảng và bấm “Gửi đăng ký”",
          "removed_not_sent": "đã xóa khỏi bảng nhưng chưa gửi",
          "not_in_table": "không có trong bảng đăng ký",
          "still_in_table": "vẫn còn trong bảng đăng ký"}
DONE = {"in_table", "already_in_table", "removed", "not_in_table"}
TABLE_KEYS = ("code", "name", "status", "credits")


def cell(value):
    return str(value or "—").replace("|", "\\|").replace("\n", " ")


def table_lines(rows):
    lines = ["| Mã HP | Tên lớp | TT đăng ký | Số TC |", "|---|---|---|---|"]
    lines += ["| " + " | ".join(cell(row.get(key)) for key in TABLE_KEYS) + " |" for row in rows]
    return lines


class CourseRegistrationMixin:
    def course_registration(self, intent, state, task, items, cancel):
        """A new course request: codes, the study profile's checks, then the preview."""
        from app.skill_runtime.academic_registration import task_registration as registration
        codes = list(dict.fromkeys(entry["course_code"] for entry in items if entry.get("course_code")))
        if not codes:
            return registration.reply("Mình cần mã học phần (ví dụ IT3083). Nếu muốn đăng ký lớp, hãy nêu mã lớp (6 chữ số).",
                                      "needs_information")
        notes = []
        if not cancel:
            failures, over_limit = registration.profile_report(codes, intent.semester)
            if over_limit:
                # As for classes: the student's own credit limit is a hard stop, prerequisites stay advice.
                return registration.reply("Chưa lập bản nháp vì vượt giới hạn tín chỉ trong hồ sơ học tập của bạn:\n"
                                          + "\n".join("• " + failure for failure in failures)
                                          + "\nHãy bỏ bớt học phần rồi gửi lại, hoặc cập nhật giới hạn tín chỉ trong hồ sơ nếu số đã lưu không còn đúng.",
                                          "needs_information")
            notes.extend(failures)
        task["selection"] = [{"course_code": code} for code in codes]
        task["notes"] = notes
        task["term"] = intent.semester
        return self.course_submission(intent, state, task)

    def course_submission(self, intent, state, task):
        from app.skill_runtime.academic_registration import task_registration as registration
        reply = registration.reply
        cancel = intent.registration_operation == "cancel"
        codes = [entry["course_code"] for entry in task["selection"]]
        term = task.get("term")
        if task.get("confirmed") and registration.consent_is_stale(task):
            task["confirmed"] = False
            for key in ("confirmed_at", "course_table"):
                task.pop(key, None)
            task["awaiting_confirmation"] = True
            notes = [f"Lần chốt trước đã quá {registration.CONSENT_MINUTES} phút; bảng đăng ký trên cổng có thể đã đổi. "
                     "Hãy xem lại rồi chốt lại.", *task.get("notes", [])]
            return reply(self.course_preview(codes, notes, cancel, term), "awaiting_confirmation", links=[])
        if not task.get("confirmed"):
            task["awaiting_confirmation"] = True
            if task.get("course_table"):
                return reply(self.course_table_preview(codes, task["course_table"], cancel, term), "awaiting_confirmation", links=[])
            return reply(self.course_preview(codes, task.get("notes", []), cancel, term), "awaiting_confirmation", links=[])
        allowed = [row["code"] for row in task.get("course_table") or []]
        result = run_on_sis(codes, "cancel" if cancel else "register", term, allowed)
        status = result.get("status")
        if status == "authentication_required":
            return reply(f"Mình đã mở trang Đăng ký học phần của ctt-sis trong cửa sổ trình duyệt và chờ {SIGN_IN_WAIT} giây nhưng "
                         "chưa thấy bạn đăng nhập. Hãy đăng nhập ctt-sis trong cửa sổ đó (không gửi mật khẩu vào chat), rồi "
                         "nhắn 'tiếp tục'.", "authentication_required")
        if status == "stopped":  # Dừng was seen by the portal but not by checkpoint(): nothing was typed or clicked
            return reply("Đã dừng trước khi thay đổi gì trên ctt-sis. Nhắn 'tiếp tục' để làm lại.", "waiting")
        if status == "busy":
            return reply(result.get("message") or "Cửa sổ cổng đang bận; chưa gửi gì. Đợi một lát rồi nhắn 'tiếp tục'.", "waiting")
        if status == "table_review":
            # Nothing on the page changed: the student confirms again with the whole table in view.
            task["course_table"] = [{key: row.get(key, "") for key in TABLE_KEYS} for row in result.get("rows") or []][:60]
            task["confirmed"] = False
            task.pop("confirmed_at", None)
            task["awaiting_confirmation"] = True
            task["term"] = term or result.get("term")
            return reply(self.course_table_preview(codes, task["course_table"], cancel, task["term"], result.get("codes")),
                         "awaiting_confirmation", links=[])
        state["pending"] = None
        if status == "finished":
            return self.course_results(result, cancel)
        if status == "timeout":
            return reply((result.get("message") or "Cổng không phản hồi; kết quả chưa rõ.")
                         + " Mình không tự gửi lại; hãy xem bảng đăng ký trên ctt-sis trước khi yêu cầu lại.", "interrupted")
        if status == "closed":
            return reply(f"Trang Đăng ký học phần trên ctt-sis đang báo: “{result.get('message')}”. Chưa thay đổi gì; "
                         "hãy yêu cầu lại khi tới đợt đăng ký. " + CLOSED_WINDOW, "needs_information", links=[])
        if status == "wrong_term":
            return reply(f"Trang Đăng ký học phần trên ctt-sis đang mở kỳ {result.get('term')}, khác kỳ {term} của bản nháp. "
                         "Mình không đổi kỳ trên cổng và chưa thay đổi gì. " + CLOSED_WINDOW, "needs_information")
        if status == "mismatch":
            touched = [item for item in result.get("touched") or [] if item != "Gửi đăng ký"]
            sent = "Gửi đăng ký" in (result.get("touched") or [])
            message = result.get("message") or "Trang ctt-sis khác dự kiến; app dừng lại."
            if sent:
                message += " Nút “Gửi đăng ký” đã được bấm nhưng chưa đọc được kết quả: hãy xem bảng trên cổng, mình không tự gửi lại."
            elif touched:
                message += (f" Đã {'xóa' if cancel else 'thêm'} trong bảng nhưng CHƯA bấm “Gửi đăng ký”: {', '.join(touched)}. "
                            "Hãy mở lại trang Đăng ký học phần trên ctt-sis, xem bảng rồi tự gửi hoặc bỏ.")
            else:
                message += " Chưa thay đổi gì trên cổng."
            return reply(message + " " + CLOSED_WINDOW, "needs_information", links=[])
        return reply(result.get("message") or "Chưa thực hiện được trên ctt-sis; chưa gửi gì.", "unavailable", links=[])

    @staticmethod
    def course_results(result, cancel):
        from app.skill_runtime.academic_registration import task_registration as registration
        lines = []
        for row in result.get("results") or []:
            line = f"• {row['code']}: {LABELS.get(row['status'], row['status'])}"
            if row.get("portal_status"):
                line += f" (TT đăng ký: “{row['portal_status']}”)"
            lines.append(line)
        parts = [f"Kết quả trên trang Đăng ký học phần của ctt-sis, kỳ {result.get('term')}:", *lines]
        if result.get("notices"):
            parts.append("Cổng báo:\n" + "\n".join("• " + text for text in result["notices"]))
        if result.get("rows"):
            parts += ["", "Bảng đăng ký sau khi gửi:" if result.get("sent") else "Bảng đăng ký hiện tại:", *table_lines(result["rows"])]
        parts.append("\n" + CLOSED_WINDOW)
        success = all(row["status"] in DONE for row in result.get("results") or [])
        return registration.reply("\n".join(parts), "done" if success else "partial", links=[])

    @staticmethod
    def course_preview(codes, notes, cancel, term=None):
        where = f"trên {SIS}, kỳ {term}" if term else f"trên {SIS}, kỳ đang chọn sẵn trên trang"
        parts = [f"Học phần sẽ {'hủy' if cancel else 'đăng ký'} {where}:", "| Mã HP |", "|---|", *[f"| {cell(code)} |" for code in codes]]
        if notes:
            parts.append("\nLưu ý:\n" + "\n".join("• " + note for note in notes))
        steps = ("tích các học phần này trong bảng, bấm “Xóa các HP chọn” rồi “Gửi đăng ký”" if cancel
                 else "nhập từng mã vào ô “Mã HP đăng ký”, bấm “Đăng ký” rồi “Gửi đăng ký”")
        parts.append(f"\nNhắn 'chốt' để mình mở trang Đăng ký học phần của ctt-sis trong cửa sổ trình duyệt, {steps}. Bạn chỉ cần "
                     "đăng nhập ctt-sis nếu trang hỏi. “Gửi đăng ký” gửi cả bảng, nên nếu bảng đã có học phần khác, mình dừng "
                     "lại cho bạn xem bảng trước khi đổi gì.")
        return "\n".join(parts)

    @staticmethod
    def course_table_preview(codes, rows, cancel, term=None, others=None):
        present = [row["code"] for row in rows]
        final = [code for code in present if not (cancel and code in codes)] + ([] if cancel else [code for code in codes if code not in present])
        others = others or sorted(set(final) - set(codes))
        parts = [f"Bảng đăng ký học phần kỳ {term or '…'} trên ctt-sis hiện có:", *table_lines(rows),
                 f"\nNút “Gửi đăng ký” gửi cả bảng, nên các học phần ngoài bản nháp ({', '.join(others)}) cũng được gửi cùng.",
                 f"Sau khi {'xóa' if cancel else 'thêm'} {', '.join(codes)}, bảng gửi đi sẽ gồm: {', '.join(final) or '(trống)'}.",
                 f"\nNhắn 'chốt' để mình {'xóa' if cancel else 'thêm'} {', '.join(codes)} rồi bấm “Gửi đăng ký”. Chưa có gì "
                 "thay đổi trên cổng."]
        return "\n".join(parts)
