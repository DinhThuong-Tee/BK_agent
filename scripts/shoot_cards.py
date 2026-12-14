"""Screenshot the student-request cards ("Soạn đơn và email") in the running web app, for visual review.

POST /v1/chat and /v1/chat/stream are intercepted and answered with the form action, so nothing is written to the chat store and no
model is called; the card itself uses the real /v1/student-requests endpoints of the running app. Needs a
running app (uvicorn, default http://127.0.0.1:8000) and Edge or Chrome installed (Playwright uses the channel).
It shoots the web client at / (build it first: cd web; npm run build).

Usage:
  .venv\\Scripts\\python.exe -X utf8 scripts/shoot_cards.py <output dir> [--base-url http://127.0.0.1:8000]
                                                                [--only hoc-phi phuc-tra ...] [--dark] [--mail-demo]
Each card gives <name>-1-the.png (the empty card) and, when it has fields, <name>-2-xem-truoc.png (the preview).
--mail-demo also shoots the send box of an email card (gui-email-3-xac-nhan.png, gui-email-4-da-gui.png). The
mail endpoints are faked inside the browser (status, prepare, confirm): no account is needed and nothing is
sent; the text shown still comes from the real /v1/student-requests/draft.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

STUDENT = {"full_name": "Nguyễn Văn A", "student_id": "20211234"}
# name: (chat message, template id, fields to fill before the preview; {} = guide-only card, no preview)
CARDS = {
    "hoc-phi": ("Soạn email hỏi học phí", "tuition",
                {**STUDENT, "semester": "20261", "details": "Em muốn hỏi số tín chỉ tính học phí."}),
    "phuc-tra": ("Soạn đơn phúc tra điểm", "grade_review",
                 {**STUDENT, "course_code": "MI1111 Giải tích 1", "class_code": "123456", "semester": "20261",
                  "exam_type": "Tự luận", "details": "Em đề nghị phúc tra bài thi cuối kỳ."}),
    "thoi-hoc": ("Soạn đơn xin thôi học", "dropout", {**STUDENT, "details": "Lý do gia đình."}),
    "rut-hoc-phan": ("Soạn email rút học phần", "course_withdrawal",
                     {**STUDENT, "course_code": "MI1111", "semester": "20261", "details": "Trùng lịch."}),
    "hoan-thi": ("Soạn đơn xin hoãn thi", "exam_deferral",
                 {**STUDENT, "course_code": "MI1111", "class_code": "123456", "semester": "20261", "details": "Ốm."}),
    "hoc-bong": ("Soạn email hỏi về học bổng", "scholarship", {}),
}


DEMO_ACCOUNT = "20211234@sis.hust.edu.vn"
DEMO_STATUS = {"enabled": True, "available": True, "limits": {"max_files": 3, "max_total_bytes": 2_500_000,
                                                              "types": ["application/pdf", "image/jpeg", "image/png"]},
               "providers": [{"id": "outlook", "label": "Outlook (Microsoft 365)", "configured": True, "connected": True,
                              "account": DEMO_ACCOUNT, "school_account": True},
                             {"id": "gmail", "label": "Gmail", "configured": True, "connected": False, "account": "",
                              "school_account": False}]}


def fake_mail(base_url: str):
    """Answer the mail endpoints in the browser; prepare reuses the real draft so the text is the app's own."""
    def handle(route):
        path = route.request.url.split("?")[0]
        if path.endswith("/mail/status"):
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(DEMO_STATUS))
        if path.endswith("/mail/prepare"):
            request = route.request.post_data_json
            draft = route.fetch(url=base_url + "/v1/student-requests/draft", method="POST",
                                headers={"Content-Type": "application/json"},
                                post_data=json.dumps({"template_id": request["template_id"], "fields": request["fields"]})).json()
            plan = {"plan_id": "demo", "nonce": "demo", "provider": "Outlook (Microsoft 365)", "from": DEMO_ACCOUNT,
                    "to": draft["to"], "subject": draft["subject"], "body": draft["body"],
                    "attachments": [{"name": item["name"], "size": len(item["data"]) * 3 // 4} for item in request["attachments"]],
                    "summary": f"Gửi 1 thư tới 1 người nhận (nội bộ HUST): {draft['to']}", "digest": "demo", "expires_in": 600}
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(plan, ensure_ascii=False))
        if path.endswith("/mail/confirm"):
            receipt = {"status": "sent", "sent_at": "09:30 16/11/2026", "provider": "Outlook (Microsoft 365)",
                       "from": DEMO_ACCOUNT, "to": "dat.nguyenquoc@hust.edu.vn", "subject": "", "attachments": []}
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(receipt, ensure_ascii=False))
        return route.continue_()
    return handle


def reply(template_id: str) -> str:
    return json.dumps({"answer": "Mình nhận ra bạn muốn soạn đơn. (ảnh chụp kiểm thử)", "citations": [], "retrieval": None,
                       "generated_by": "task-agent", "task_status": "needs_information",
                       "actions": [{"type": "student_request_form", "template_id": template_id}]}, ensure_ascii=False)


# Both chat endpoints: the page sends to /v1/chat/stream (server-sent events), scripts and tests to /v1/chat.
CHAT = re.compile(r".*/v1/chat(/stream)?$")


def answer_chat_with(template_id: str):
    def handle(route):  # one argument: Playwright passes (route, request) to two-argument handlers
        if route.request.method != "POST":
            route.continue_()
        elif route.request.url.endswith("/stream"):
            events = f'event: status\ndata: {{"text": "Đang chuẩn bị mẫu đơn…"}}\n\nevent: final\ndata: {reply(template_id)}\n\n'
            route.fulfill(status=200, content_type="text/event-stream", body=events)
        else:
            route.fulfill(status=200, content_type="application/json", body=reply(template_id))
    return handle


def launch(playwright):
    for channel in ("msedge", "chrome"):
        try:
            return playwright.chromium.launch(channel=channel, headless=True)
        except Exception as error:  # noqa: BLE001 - try the next installed browser
            print(f"{channel} unavailable: {str(error).splitlines()[0]}")
    raise SystemExit("Cần Microsoft Edge hoặc Google Chrome để chụp.")


def shoot_mail_demo(browser, args) -> None:
    question, template_id, fields = CARDS["rut-hoc-phan"]
    context = browser.new_context(viewport={"width": 1200, "height": 1400}, locale="vi-VN",
                                  color_scheme="dark" if args.dark else "light")
    page = context.new_page()
    base_url = args.base_url.rstrip("/")
    page.route(CHAT, answer_chat_with(template_id))
    page.route(re.compile(r".*/v1/student-requests/mail/.*"), fake_mail(base_url))
    page.goto(base_url + "/")
    page.fill("#question", question)
    page.press("#question", "Enter")
    card = page.locator(".chat-request-card").last
    card.locator("form.chat-request-fields").wait_for(state="visible")
    for field, value in fields.items():
        card.locator(f"[name='{field}']").fill(value)
    card.locator("form.chat-request-fields button[type=submit]").click()
    card.locator(".chat-request-send").wait_for(state="visible")
    card.locator(".chat-request-send input[type=file]").set_input_files(
        files=[{"name": "don-rut-hoc-phan.jpg", "mimeType": "image/jpeg", "buffer": bytes([0xFF, 0xD8, 0xFF]) + b"0" * 2000}])
    card.locator(".chat-request-send button", has_text="Chuẩn bị gửi").click()
    card.locator(".chat-request-confirm").wait_for(state="visible")
    card.screenshot(path=str(args.output / "gui-email-3-xac-nhan.png"))
    card.locator(".chat-request-send-button").click()
    card.locator(".chat-request-receipt").wait_for(state="visible")
    card.screenshot(path=str(args.output / "gui-email-4-da-gui.png"))
    print("gui-email ok (mail endpoints faked, nothing sent)")
    context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--only", nargs="+", choices=sorted(CARDS))
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--mail-demo", action="store_true", help="also shoot the (faked) send box of an email card")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = launch(playwright)
        names = list(args.only or CARDS) + (["gui-email"] if args.mail_demo else [])
        for name in names:
            if name == "gui-email":
                shoot_mail_demo(browser, args)
                continue
            question, template_id, fields = CARDS[name]
            context = browser.new_context(viewport={"width": 1200, "height": 1000}, locale="vi-VN",
                                          color_scheme="dark" if args.dark else "light")
            page = context.new_page()
            page.route(CHAT, answer_chat_with(template_id))
            page.goto(args.base_url.rstrip("/") + "/")
            page.fill("#question", question)
            page.press("#question", "Enter")
            card = page.locator(".chat-request-card").last
            card.locator("form.chat-request-fields").wait_for(state="visible")
            card.scroll_into_view_if_needed()
            card.screenshot(path=str(args.output / f"{name}-1-the.png"))
            if fields:
                for field, value in fields.items():
                    card.locator(f"[name='{field}']").fill(value)
                card.locator("form.chat-request-fields button[type=submit]").click()
                card.locator(".chat-request-preview").wait_for(state="visible")
                card.screenshot(path=str(args.output / f"{name}-2-xem-truoc.png"))
            print(name, "ok")
            context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
