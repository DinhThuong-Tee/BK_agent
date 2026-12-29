"""TaskAgent behaviour of the study-profile skill: writing confirmed facts to the private graph and reading it.

Mixed into TaskAgent by app/core/tasks/task_agent.py (Skill.agent_mixin).
"""
from __future__ import annotations

from app.core.codes import SEMESTER, SEMESTER_HINT, normalize_code
from app.core.tasks.helpers import now_local, prepare_events, reply, schedule_table
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import profile_query
from mcp_servers.services.study_profile import course_checks

PREREQUISITE_MISSING = ("điều kiện tiên quyết của", "kết quả đã đạt/chưa đạt của")


def eligibility_lines(nodes, query):
    """Whether the stored facts meet the prerequisites of the course asked about (skill_specs 7.5, PRO-06).

    Only for a course named in the query whose prerequisites were saved; credit-limit checks belong to registration."""
    try:
        asked = normalize_code(query) if query else None
    except ValueError:
        asked = None
    course = next((node for node in nodes if asked and node["id"] == "course:" + asked), None)
    if not course or (course["data"].get("prerequisites") is None and course["data"].get("prerequisite_groups") is None):
        return []
    report = course_checks.academic_check([{"course_code": asked}], None)
    failures = [item for item in report["failures"] if item.startswith(asked + ":")]
    missing = [item for item in report["missing"] if item.startswith(PREREQUISITE_MISSING)]
    if failures:
        return [f"Chưa đủ điều kiện học {asked}, theo dữ kiện bạn đã lưu: " + "; ".join(failures) + "."]
    if missing:
        return [f"Chưa kết luận được {asked}: còn thiếu " + "; ".join(missing) + "."]
    return [f"Đủ điều kiện tiên quyết để học {asked}, theo dữ kiện bạn đã lưu. Đây chưa phải xác nhận từ cổng trường."]


def fact_preview(review, facts):
    """The write preview grouped as skill_specs 7.5 asks: new, replacing (stored → new), unchanged."""
    lines = []
    changes = {}
    for code, key, old, new in review["changes"]:
        changes.setdefault(code, []).append(f"{key}: đã lưu {old} → mới {new}")
    if changes:
        lines.append("Thay thế (cần nhắn 'chốt thay thế'):")
        lines += [f"• {code}: " + "; ".join(items) for code, items in changes.items()]
    new = [fact for fact in facts if normalize_code(fact.code) in review["new"]
           and normalize_code(fact.code) not in changes]
    if new:
        lines.append("Thêm mới:")
        lines += [describe_fact(fact) for fact in new]
    if review["duplicates"]:
        lines.append("Bỏ qua vì trùng dữ kiện đã lưu: " + ", ".join(review["duplicates"]) + ".")
    return lines


# intent.query of an index_document drafted from the marks read on ctt-sis (/tiendo lưu điểm, portal_marks.py): the
# preview is one table row per course, and says where the marks came from.
PORTAL_MARKS = "ctt-sis: điểm từng môn"


def portal_preview(review, facts):
    """The preview of the marks read on ctt-sis: replacing (stored → new), new courses as a table, unchanged."""
    lines = []
    changes = {}
    names = {"grade": "điểm", "credits": "tín chỉ"}
    for code, key, old, new in review["changes"]:
        changes.setdefault(code, []).append(f"{names.get(key, key)}: đã lưu {old} → mới {new}")
    if changes:
        lines += ["", "Thay thế (cần nhắn 'chốt thay thế'):"]
        lines += [f"• {code}: " + "; ".join(items) for code, items in changes.items()]
    new = [fact for fact in facts if normalize_code(fact.code) in review["new"] and normalize_code(fact.code) not in changes]
    if new:
        lines += ["", f"Thêm mới ({len(new)} môn):", "", "| Mã HP | Tên | Tín chỉ | Điểm chữ |", "|---|---|---|---|"]
        lines += [f"| {fact.code.upper()} | {(fact.title or '').replace('|', '/')} "
                  f"| {fact.credits if fact.credits is not None else '—'} | {fact.grade} |" for fact in new]
    if review["duplicates"]:
        lines += ["", "Bỏ qua vì trùng điểm đã lưu: " + ", ".join(review["duplicates"]) + "."]
    no_credits = [fact.code.upper() for fact in facts if fact.credits is None]
    if no_credits:
        lines += ["", "Trang ghi 0 tín chỉ nên lưu không kèm tín chỉ (không tính vào CPA ước tính): "
                  + ", ".join(no_credits) + "."]
    return lines[1:] + [""]  # a blank line between the blocks and before the closing line, none on top


def describe_fact(fact):
    """One course of the preview: only what the student gave, so nothing reads as if it were going to be saved empty."""
    known = []
    if fact.grade is not None: known.append(f"điểm {fact.grade}")
    if fact.score is not None: known.append(f"điểm số {fact.score}")
    if fact.credits is not None: known.append(f"{fact.credits} tín chỉ")
    if fact.passed is not None: known.append("đã đạt" if fact.passed else "chưa đạt")
    if fact.prerequisites is not None: known.append("tiên quyết: " + (", ".join(fact.prerequisites) or "không có"))
    if fact.prerequisite_groups is not None:
        known.append("tiên quyết (mỗi nhóm cần một môn): " + "; ".join(" hoặc ".join(group) for group in fact.prerequisite_groups))
    if fact.minimum_grade is not None: known.append(f"môn tiên quyết cần đạt tối thiểu {fact.minimum_grade}")
    if fact.minimum_score is not None: known.append(f"môn tiên quyết cần điểm số tối thiểu {fact.minimum_score}")
    if fact.equivalents is not None: known.append("tương đương: " + (", ".join(fact.equivalents) or "không có"))
    return f"• {fact.code.upper()}" + (f" ({fact.title})" if fact.title else "") + ": " + ("; ".join(known) or "chỉ có mã môn")


# Where a saved fact came from, as the profile table says it. What the student typed or confirmed is never «Cổng trường»
# (tests/study_profile/test_profile_provenance.py); a node merged from two sources says so instead of the raw "mixed".
SOURCE_LABELS = {"user-confirmed": "Bạn xác nhận", "google-confirmed": "Google Calendar", "portal-confirmed": "Cổng trường",
                 "derived": "Suy ra từ dữ kiện bạn lưu", "mixed": "Nhiều nguồn"}


class StudyProfileTaskMixin:
    def graph_query(self, intent, state, session):
        graph = profile_query.query_local_graph(intent.query)
        if not graph["nodes"]:
            return reply("Đồ thị chưa có dữ liệu phù hợp. Bạn có thể gửi bảng điểm, tiên quyết hoặc thời khóa biểu để ghi nhận.")
        sources = SOURCE_LABELS
        clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        rows = ["| Loại | Nội dung | Chi tiết | Nguồn |", "|---|---|---|---|"]
        for node in graph["nodes"]:
            data = node["data"]; details = []
            if data.get("grade") is not None: details.append(f"điểm {data['grade']}")
            if data.get("score") is not None: details.append(f"điểm số {data['score']}")
            if data.get("credits") is not None: details.append(f"{data['credits']} tín chỉ")
            if data.get("passed") is not None: details.append("Đã đạt" if data["passed"] else "Chưa đạt")
            if data.get("prerequisites") is not None: details.append("Tiên quyết: " + (", ".join(data["prerequisites"]) or "không có"))
            if data.get("prerequisite_groups"):
                details.append("Tiên quyết (mỗi nhóm cần một môn): " + "; ".join(" hoặc ".join(group) for group in data["prerequisite_groups"]))
            if data.get("alternatives"): details.append("Một trong: " + " hoặc ".join(data["alternatives"]))
            if data.get("minimum_grade") is not None: details.append(f"môn tiên quyết cần đạt tối thiểu {data['minimum_grade']}")
            if data.get("minimum_score") is not None: details.append(f"môn tiên quyết cần điểm số tối thiểu {data['minimum_score']}")
            if data.get("equivalents"): details.append("Tương đương: " + ", ".join(data["equivalents"]))
            if data.get("credit_limit") is not None: details.append(f"giới hạn {data['credit_limit']} tín chỉ")
            if data.get("used_credits") is not None: details.append(f"đang đăng ký {data['used_credits']} tín chỉ")
            if data.get("day"): details.append(data["day"] + " " + data.get("start", "")[:5] + "–" + data.get("end", "")[:5])
            if data.get("room"): details.append(data["room"])
            rows.append("| " + " | ".join(clean(value) for value in (node["kind"], node["label"], "; ".join(details) or "—", sources.get(node["source"], node["source"]))) + " |")
        answer = "Dữ liệu riêng đã ghi nhận (theo dữ kiện bạn đã lưu):\n" + "\n".join(rows)
        eligibility = eligibility_lines(graph["nodes"], intent.query)
        return reply(answer + ("\n\n" + "\n".join(eligibility) if eligibility else ""))

    def index_document(self, intent, state, session):
        task = state["pending"]
        if intent.semester and not SEMESTER.fullmatch(intent.semester):
            # Before the preview: a term the graph cannot store would only fail after 'chốt' (review #14).
            return reply(f"Mình chưa xác định được học kỳ “{intent.semester}”. {SEMESTER_HINT}", "needs_information")
        if (intent.credit_limit is not None or intent.used_credits is not None) and not intent.semester:
            return reply("Số tín chỉ/giới hạn này áp dụng cho học kỳ nào? Cần mã học kỳ trước khi ghi vào đồ thị.", "needs_information")
        portal = getattr(intent, "query", "") == PORTAL_MARKS
        from_file = bool(state.get("attachment_id")) and not portal  # a file the chat still holds did not give these marks
        events, missing = prepare_events(intent, task["id"], now_local()) if intent.events else ([], [])
        if intent.semester:
            for event in events:
                event["semester"] = intent.semester
        if missing:
            return reply("Cần bổ sung dữ liệu TKB:\n" + "\n".join(missing), "needs_information")
        if not events and not intent.facts and intent.credit_limit is None and intent.used_credits is None:
            return reply("Hãy gửi TKB, dữ liệu tín chỉ, tiên quyết hoặc kết quả đã đạt môn. Mình không tự coi môn đã đăng ký là môn đã đạt.", "needs_information")
        if not task.get("confirmed"):
            task["awaiting_confirmation"] = True
            details = schedule_table(events) if events else ""  # shared helper: no hidden calendar dependency (#46)
            raw_facts = [fact.model_dump() for fact in intent.facts]
            review = private_graph.review_facts(raw_facts) if raw_facts else {"new": [], "duplicates": [], "changes": [], "cycle": None}
            if review["cycle"]:
                # skill_specs 7.5 E2: a prerequisite loop is never written, so there is nothing to confirm.
                task["awaiting_confirmation"] = False
                return reply(f"Chưa ghi: quan hệ tiên quyết này tạo thành vòng {review['cycle']}. "
                             "Hãy kiểm tra lại môn nào học trước rồi gửi lại.", "needs_information")
            if intent.facts:
                details += "\n" + "\n".join((portal_preview if portal else fact_preview)(review, intent.facts))
            if intent.semester:
                details += f"\n• Học kỳ {intent.semester}: đang đăng ký {intent.used_credits if intent.used_credits is not None else '?'} tín chỉ; giới hạn {intent.credit_limit if intent.credit_limit is not None else '?'} tín chỉ."
            source = ("đọc từ ảnh/tệp, hãy kiểm tra từng dòng" if from_file
                      else "điểm đọc từ ctt-sis, mỗi môn lấy lần điểm cao nhất" if portal else "nguồn bạn cung cấp")
            if review["changes"]:
                # The conflict shows now, not after 'chốt' (skill_specs 7.5 A1); a plain 'chốt' then asks again.
                task["graph_conflict"] = True
                closing = "\nDữ kiện mới khác dữ kiện đã lưu. Nhắn 'chốt thay thế' để thay (bản cũ giữ trong lịch sử), hoặc 'hủy' để giữ dữ kiện cũ."
            else:
                task.pop("graph_conflict", None)
                closing = "\nNhắn 'chốt' để ghi nhận, hoặc bổ sung/chỉnh lại."
            return reply(f"Dữ liệu riêng tư sẽ ghi vào đồ thị ({source}):\n" + details + closing, "awaiting_confirmation")
        try:
            private_graph.parse_and_index_document({"facts": [fact.model_dump() for fact in intent.facts], "events": events,
                "semester": intent.semester, "credit_limit": intent.credit_limit, "used_credits": intent.used_credits},
                replace_conflicts=bool(task.get('graph_conflict')),
                origin='file-or-image' if from_file else 'chat')
        except private_graph.RequestConflict as exc:
            # Replacing stored facts would hit the same error: ask for a corrected request, no 'chốt thay thế' (review F099).
            task['confirmed'] = False
            task['awaiting_confirmation'] = False
            return reply(str(exc) + "\nHãy gửi lại dữ liệu đã sửa, hoặc nhắn 'hủy'.", 'needs_information')
        except private_graph.FactConflict as exc:
            task['confirmed'] = False
            task['execution_state'] = 'waiting'
            task['awaiting_confirmation'] = True
            task['graph_conflict'] = True
            return reply(str(exc) + "\nNhắn 'chốt thay thế' để thay và giữ bản cũ trong lịch sử, hoặc 'hủy' để giữ dữ kiện cũ.", 'awaiting_confirmation')
        state["pending"] = None
        return reply("Đã ghi dữ liệu bạn xác nhận vào đồ thị cá nhân trên máy. Dữ liệu này chưa phải xác nhận kết quả từ cổng trường.")
