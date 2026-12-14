"""Chrome smoke checks with temporary state, fake Google and fixture HUST pages."""
import base64
import os
import json
from types import SimpleNamespace
from datetime import datetime
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.agent import runtime as agent_runtime
from skills.connections.scripts import google_calendar
from skills.personal_calendar.scripts import telegram_calendar
from skills.study_profile.scripts import private_graph
from skills.academic_registration.scripts.hust_browser import HustBrowser
from app.main import app
from app.core.tasks.intent_schema import Intent
ORIGINAL_EXTRACT = task_intents.extract


def check_hust_fixture(browser):
    page = browser.new_page()
    config = {"audited": True, "authenticated": "#authenticated", "semester": "#semester", "code_input": "#code", "search": "#search", "result_row": '#result [data-code="{code}"]', "registered_row": '#registered [data-code="{code}"]', "register": ".enroll", "error": "#error", "credits": ".credits", "used_credits": "#used", "credit_limit": "#limit", "full": ".full"}
    config["cancel"] = ".cancel"
    html = """<div id=authenticated>Signed in fixture</div><select id=semester><option value=20261>2026-1</option></select>
    <input id=code><button id=search>Search</button><span id=used>18</span><span id=limit>24</span>
    <div id=result></div><div id=registered></div><div id=error hidden></div><script>
    let clicks=0;
    const data={IT1110:{credits:3},MI1110:{credits:4},'123456':{credits:0,full:true},'654321':{credits:0},'999999':{credits:0,unknown:true}};
    document.getElementById('search').onclick=()=>{
      const code=document.getElementById('code').value, item=data[code];
      document.getElementById('result').innerHTML=item?`<div data-code="${code}"><span class=credits>${item.credits}</span>${item.full?'<span class=full>Full</span>':''}<button class=enroll>Register</button></div>`:'';
      if(item)document.querySelector('.enroll').onclick=()=>{clicks++;if(item.unknown)return;
        document.getElementById('registered').insertAdjacentHTML('beforeend',`<div data-code="${code}">Registered ${code}<button class=cancel onclick="this.parentElement.remove()">Cancel</button></div>`);
        document.getElementById('used').textContent=Number(document.getElementById('used').textContent)+item.credits;};
    };
    </script>"""
    adapter = HustBrowser()
    with patch.object(adapter, "_page", return_value=page), patch.object(adapter, "_config", return_value=config):
        page.goto("about:blank"); page.set_content(html)
        result = adapter._register("course_register", "20261", [{"course_code": "it1110"}, {"course_code": "MI1110"}])
        assert [item["status"] for item in result["results"]] == ["registered", "credit_limit"], result
        assert page.evaluate("clicks") == 1
        page.goto("about:blank"); page.set_content(html)
        result = adapter._register("class_register", "20261", [{"class_code": "123456"}, {"class_code": "654321"}])
        assert [item["status"] for item in result["results"]] == ["full", "registered"], result
        assert page.evaluate("clicks") == 1
        cancelled = adapter._cancel("class_register", "20261", [{"class_code": "654321"}])
        assert cancelled["results"][0]["status"] == "cancelled", cancelled
        assert adapter._screenshot(cancelled["screenshot_id"]).startswith(b'\x89PNG')
        result = adapter._register("class_register", "20261", [{"class_code": "999999"}])
        assert result["results"][0]["status"] == "unknown", result
        clicks = page.evaluate("clicks")
        result = adapter._register("class_register", "20261", [{"class_code": "999999"}])
        assert result["results"][0]["status"] == "unknown", result
        assert page.evaluate("clicks") == clicks
    page.close()
    print("HUST fixture passed: credits, full classes, verified success, cancellation, screenshots, unknown-result retry protection")


def check_telegram_chat(context):
    sends = []
    def extract(text, state, now, image=''):
        if text.startswith('Chốt'): return Intent(action='confirm')
        if text.startswith('Tiếp tục'): return Intent(action='resume')
        if text.startswith('Đọc'): return Intent(action='calendar_list', from_day='2099-10-23', to_day='2099-10-23')
        if text.startswith('Xóa'): return Intent(action='calendar_delete', target_index=1)
        return Intent(action='calendar_add', events=[{'title': 'Họp Telegram', 'day': '2099-10-23', 'start': '10:30'}])
    def api(token, method, data=None):
        if method == 'getMe': return {'username': 'bk_copilot_bot'}
        if method == 'getUpdates':
            return [{'update_id': 1, 'message': {'chat': {'type': 'private', 'id': 1234}, 'text': '/start ' + telegram_calendar.pending['code']}}]
        if method == 'sendMessage': sends.append(data); return {'message_id': 1}
        raise AssertionError(method)
    with patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'telegram'), patch.object(task_intents, 'extract', extract), patch.object(telegram_calendar, 'api', api):
        page = context.new_page(); errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('http://127.0.0.1:8767/', wait_until='networkidle')
        def say(text, expected):
            page.locator('#question').fill(text); page.locator('#question').press('Enter')
            page.locator('.message.assistant').filter(has_text=expected).last.wait_for(timeout=10000)
            page.wait_for_function("!document.querySelector('#send').disabled")
        say('Tạo lịch cá nhân 10h30', 'chốt lịch')
        say('Chốt lịch', 'Chưa thể gửi nhắc')
        page.locator('.chat-action').filter(has_text='Kết nối Telegram').last.click()
        page.locator('#telegram-setup').click()
        page.locator('#telegram-pairing').wait_for(state='visible')
        assert page.locator('#telegram-token').count() == 0
        assert page.locator('#telegram-bot-link').get_attribute('href').startswith('https://t.me/bk_copilot_bot?start=')
        command = page.locator('#telegram-start-command').input_value()
        assert command.startswith('/start ')
        page.locator('#telegram-copy-start').click()
        page.get_by_text('Đã sao chép.', exact=False).wait_for()
        assert page.evaluate('navigator.clipboard.readText()') == command
        page.locator('#telegram-pair').click()
        page.wait_for_function("document.querySelector('#telegram-user-id').value === '1234'")
        page.get_by_role('button', name='Lưu ID và kết nối').click()
        page.locator('.message.assistant').filter(has_text='lên lịch nhắc qua Telegram').last.wait_for()
        page.wait_for_function("!document.querySelector('#send').disabled")
        page.locator('#connect-telegram').click()
        page.locator('#telegram-test').click()
        page.get_by_text('Đã gửi thông báo thử.', exact=False).wait_for()
        assert len(sends) == 1 and sends[0]['chat_id'] == 1234
        assert '123456:' not in page.evaluate("sessionStorage.getItem('chat-transcript')")
        page.set_viewport_size({'width': 390, 'height': 844})
        page.screenshot(path='.cache/telegram-setup.png', full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#telegram-close').click()
        say('Đọc lịch cá nhân', '1. Họp Telegram')
        say('Xóa số 1', 'hủy nhắc Telegram')
        assert not telegram_calendar.all_events()
        assert not errors, errors
        page.close()
        with patch.object(task_intents, 'extract', ORIGINAL_EXTRACT), patch.dict(os.environ, {'INTENT_LOCAL_FAST_PATH': 'true'}), patch.object(task_intents, 'OpenAI') as ai, patch('app.core.tasks.task_agent.now_local', return_value=datetime.fromisoformat('2099-10-23T17:00:00+07:00')):
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto('http://127.0.0.1:8767/', wait_until='networkidle')
            say('Tạo lịch cá nhân: đúng 18h20p nhắc tôi đi về', 'ngày cụ thể')
            say('hôm nay', 'Bảng lịch tổng hợp')
            say('chốt lịch', 'Đã lưu lịch cá nhân')
            original_id = telegram_calendar.all_events()[0]['id']
            say('nhắc đúng giờ', 'Đúng giờ')
            say('dời đến 18h30', '18:30')
            say('chốt lịch', 'Đã cập nhật lịch cá nhân')
            events = telegram_calendar.all_events()
            assert len(events) == 1 and events[0]['id'] == original_id
            assert events[0]['reminder_minutes'] == 0 and events[0]['start'] == '18:30:00'
            ai.assert_not_called()
            assert not errors, errors
            page.close()
        with patch.object(task_intents, 'extract', ORIGINAL_EXTRACT), patch.dict(os.environ, {'INTENT_LOCAL_FAST_PATH': 'false'}), patch.object(task_intents, 'OpenAI') as client, patch('app.main.service._generate') as advisory:
            def model_response(**kwargs):
                message = json.loads(kwargs['messages'][1]['content'])['user_message']
                if message.startswith('Tối mai'):
                    data = {'action': {'type': 'calendar_add'}, 'calendar_provider': 'telegram', 'continuation': False, 'events': [{'title': 'Đá bóng', 'day': '2099-10-24', 'start': '19:30', 'reminder_minutes': 10}]}
                elif message.startswith('Muộn'):
                    data = {'action': 'calendar_add', 'calendar_provider': 'telegram', 'continuation': True, 'events': [{'start': '20:00'}]}
                else:
                    data = {'action': 'confirm'}
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(data)), finish_reason='stop')])
            client.return_value.chat.completions.create.side_effect = model_response
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto('http://127.0.0.1:8767/', wait_until='networkidle')
            say('Tối mai bảy rưỡi có trận bóng, đừng để mình quên nhé', 'Bảng lịch tổng hợp')
            say('Muộn hơn nửa tiếng nhé', '20:00')
            say('Được rồi, giữ theo bảng vừa xem giúp mình', 'Đã lưu lịch cá nhân')
            event = next(event for event in telegram_calendar.all_events() if event['title'] == 'Đá bóng')
            assert event['start'] == '20:00:00' and event['reminder_minutes'] == 10
            assert client.return_value.chat.completions.create.call_count == 3
            advisory.assert_not_called()
            assert not errors, errors
            page.close()
        def agent_decision(data, timeout):
            if not data['observations']:
                return agent_runtime.Decision(tool='read_schedule', arguments={'from_day': '2099-10-25', 'to_day': '2099-10-25'})
            if data['observations'][-1]['tool'] == 'read_schedule':
                return agent_runtime.Decision(tool='find_free_slots', arguments={'from_day': '2099-10-25', 'to_day': '2099-10-25', 'duration_minutes': 60, 'window_start': '18:00', 'window_end': '22:00'})
            slot = data['observations'][-1]['result']['slots'][0]
            return agent_runtime.Decision(tool='draft_calendar', arguments={'slot_id': slot['slot_id'], 'title': 'Ôn toán agent', 'reminder_minutes': 20})
        def agent_extract(text, *args):
            return Intent(action='confirm') if text == 'Chốt bảng này' else Intent(action='agent_run')
        with patch.object(task_intents, 'extract', side_effect=agent_extract), patch.object(agent_runtime, 'decide', side_effect=agent_decision), patch('app.core.tasks.task_agent.now_local', return_value=datetime.fromisoformat('2099-10-23T12:00:00+07:00')):
            before = len(telegram_calendar.all_events())
            page = context.new_page()
            page.goto('http://127.0.0.1:8767/', wait_until='networkidle')
            say('Tìm tối trống để ôn toán rồi lập lịch giúp mình', 'Bảng lịch tổng hợp')
            assert len(telegram_calendar.all_events()) == before
            say('Chốt bảng này', 'Đã lưu lịch cá nhân')
            assert len(telegram_calendar.all_events()) == before + 1
            assert next(event for event in telegram_calendar.all_events() if event['title'] == 'Ôn toán agent')['reminder_minutes'] == 20
            page.close()
    print('Telegram Chrome passed: setup/pairing, local fallback, semantic/contextual chat, multi-step agent draft then confirmation, no token in transcript')


def main():
    remote, writes = [], []

    def extract(text, state, now, image=""):
        if text.startswith("Chốt"):
            return Intent(action="confirm")
        if text.startswith("Thêm"):
            return Intent(action="calendar_add", events=[{"title": "Báo cáo", "day": "2026-10-23"}])
        if text.startswith("Kết thúc"):
            return Intent(action="calendar_add", events=[{"title": "Báo cáo", "day": "2026-10-23", "start": "14:00", "end": "16:00"}])
        if text.startswith("Đọc"):
            return Intent(action="calendar_list")
        if text.startswith("Xóa"):
            return Intent(action="calendar_delete", target_index=1)
        return Intent(action="course_register", semester="20261", registrations=[{"course_code": "IT1110"}])

    def publish(events):
        writes.extend(events)
        remote[:] = [{"id": "sr" + events[0]["id"].replace("-", ""), "local_id": events[0]["id"], "title": "Báo cáo", "start": {"dateTime": "2026-10-23T14:00:00+07:00"}, "end": {"dateTime": "2026-10-23T16:00:00+07:00"}}]
        return [{"id": event["id"], "title": event["title"], "status": "created"} for event in events]

    def remove(events):
        assert events[0]["id"].startswith("sr")
        deleted_id = events[0]["id"]
        remote.clear()
        return [{"id": deleted_id, "title": "Báo cáo", "status": "deleted"}]

    def hust(operation, *args):
        if operation == "preflight":
            return {"status": "authentication_required"}
        return {"status": "interactive_login", "message": "Hoàn tất CAPTCHA trong cửa sổ trường rồi nhắn tiếp tục."}

    with tempfile.TemporaryDirectory(prefix="chat-browser-") as directory, ExitStack() as stack:
        root = Path(directory)
        stack.enter_context(patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'google'))
        stack.enter_context(patch('skills.personal_calendar.scripts.telegram_calendar.DB_PATH', root / 'telegram.sqlite3'))
        stack.enter_context(patch('skills.personal_calendar.scripts.telegram_calendar.TOKEN_FILE', root / 'telegram-token.bin'))
        stack.enter_context(patch('skills.personal_calendar.scripts.telegram_calendar.RECIPIENT_FILE', root / 'telegram-recipient.json'))
        stack.enter_context(patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': '123456:' + 'a' * 35}))
        token = root / "token.bin"; token.write_bytes(b"test-only")
        stack.enter_context(patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"))
        private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 3, "prerequisites": []}]})
        for target, value in [("app.chat_store.DB_PATH", root / "chat.sqlite3"), ("skills.connections.scripts.google_calendar.TOKEN_FILE", token), ("skills.connections.scripts.google_calendar.CLIENT_FILE", root / "client.json"), ("app.core.tasks.intents.extract", extract), ("skills.connections.scripts.google_calendar.publish_chat_events", publish), ("skills.connections.scripts.google_calendar.read_calendar", lambda *args: remote.copy()), ("skills.connections.scripts.google_calendar.remove_calendar_events", remove), ("app.core.tasks.task_agent.browser.run", hust), ("skills.document_reader.scripts.attachments.read_image_bytes", lambda _: "IT1110, học kỳ 20261")]:
            stack.enter_context(patch(target, value))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8767, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, daemon=True); thread.start()
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            assert server.started
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True)
                try:
                    # Test server uses an alternate port; preserve the production Origin guard.
                    context = browser.new_context()
                    page = context.new_page(); errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto("http://127.0.0.1:8767/", wait_until="networkidle")
                    assert page.evaluate("typeof ask") == "function", errors
                    page.locator('#composer-plus').click()
                    assert page.locator('#composer-menu [role=menuitem]').count() == 4
                    assert page.locator('#composer-plus').get_attribute('aria-expanded') == 'true'
                    page.keyboard.press('Escape')
                    assert not page.locator('#composer-menu').is_visible()
                    page.locator('#composer-plus').press('ArrowDown')
                    assert page.locator('[data-prompt]').first.evaluate('(node) => node === document.activeElement')
                    page.keyboard.press('ArrowDown')
                    page.keyboard.press('Enter')
                    assert page.locator('#question').input_value() == 'Đăng ký học phần theo mã học phần: '
                    for label, prefix in [('Tạo lịch cá nhân', 'Tạo lịch cá nhân:'), ('Đăng ký lịch học', 'Đăng ký lịch học theo mã lớp:')]:
                        page.locator('#composer-plus').click()
                        page.get_by_role('menuitem', name=label).click()
                        assert page.locator('#question').input_value().startswith(prefix)
                    assert page.locator('.message.user').count() == 0
                    page.locator('#question').fill('')
                    page.locator('#composer-plus').click()
                    page.locator('#question').click()
                    assert not page.locator('#composer-menu').is_visible()
                    with page.expect_file_chooser() as chooser:
                        page.locator('#composer-plus').click()
                        page.get_by_role('menuitem', name='Thêm ảnh & tệp').click()
                    chooser.value.set_files({'name': 'notes.txt', 'mimeType': 'text/plain', 'buffer': b'IT1110 20261'})
                    assert page.locator('#attachment-name').inner_text() == 'notes.txt'
                    assert not page.locator('#attachment-thumbnail').is_visible()
                    page.locator('#remove-attachment').click()
                    assert not page.locator('#attachment-preview').is_visible()
                    # Exercise actual Ctrl+V with Chrome's clipboard rather than a file-input shortcut.
                    context.grant_permissions(['clipboard-read', 'clipboard-write'])
                    page.evaluate("""async () => {
                      const canvas = document.createElement('canvas'); canvas.width = 120; canvas.height = 60;
                      const ctx = canvas.getContext('2d'); ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, 120, 60);
                      ctx.fillStyle = '#2073d4'; ctx.fillText('IT1110', 12, 30);
                      const png = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
                      await navigator.clipboard.write([new ClipboardItem({'image/png': png})]);
                    }""")
                    page.locator('#question').focus(); page.keyboard.press('Control+v')
                    page.locator('#attachment-thumbnail').wait_for(state='visible')
                    page.wait_for_function("document.querySelector('#attachment-thumbnail').complete && document.querySelector('#attachment-thumbnail').naturalWidth > 0")
                    page.locator('#remove-attachment').click()
                    page.evaluate("navigator.clipboard.writeText('ordinary text')")
                    page.locator('#question').focus(); page.keyboard.press('Control+v')
                    page.wait_for_function("document.querySelector('#question').value === 'ordinary text'")
                    page.locator('#question').fill('')
                    page.locator('#composer-plus').click()
                    Path('.cache').mkdir(exist_ok=True)
                    page.screenshot(path='.cache/composer-menu.png', full_page=True)
                    page.set_viewport_size({'width': 390, 'height': 844})
                    page.screenshot(path='.cache/composer-mobile.png', full_page=True)
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    page.keyboard.press('Escape'); page.set_viewport_size({'width': 1280, 'height': 720})
                    def say(text, expected):
                        page.locator("#question").fill(text); page.locator("#question").press("Enter")
                        try:
                            page.locator(".message.assistant").filter(has_text=expected).last.wait_for(timeout=15000)
                        except Exception:
                            print("Browser messages:", page.locator("#messages").inner_text())
                            print("Browser errors:", errors)
                            raise
                        page.wait_for_function("!document.querySelector('#send').disabled")
                    say("Thêm lịch báo cáo", "giờ bắt đầu")
                    say("Kết thúc 16h", "Bảng lịch tổng hợp")
                    assert page.locator('.schedule-table').count() == 1
                    assert not writes
                    say("Chốt lịch", "Đã thêm lịch vào Google Calendar")
                    assert len(writes) == 1
                    say("Đọc lịch của tôi", "1. Báo cáo")
                    say("Xóa số 1", "Đã xóa khỏi Google Calendar")
                    assert not remote
                    page.locator('#chat-image').set_input_files({'name': 'courses.csv', 'mimeType': 'text/csv', 'buffer': b'IT1110,20261'})
                    say('Đăng ký học phần trong tệp', 'cần đăng nhập')
                    image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a3ioAAAAASUVORK5CYII=")
                    page.locator("#chat-image").set_input_files({"name": "schedule.png", "mimeType": "image/png", "buffer": image})
                    say("Đăng ký học phần trong ảnh", "cần đăng nhập")
                    assert page.locator('.chat-auth input[type=password]').count() == 0
                    assert page.locator('input[type=password]').count() == 0
                    assert 'trực tiếp trong cửa sổ' in page.locator('.chat-auth').last.inner_text()
                    page.reload(wait_until="networkidle")
                    assert len(writes) == 1
                    page.locator("#question").fill("mật khẩu: do-not-send-in-chat")
                    page.locator("#question").press("Enter")
                    assert "do-not-send-in-chat" not in page.evaluate("sessionStorage.getItem('chat-transcript')")
                    assert not errors, errors
                    print("Chat browser passed: composer menu, keyboard access, file chooser, real Ctrl+V image/text, attachment removal, mobile layout, text/image upload, chat tasks and transcript reload")
                    check_telegram_chat(context)
                    check_hust_fixture(browser)
                finally:
                    browser.close()
        finally:
            server.should_exit = True; thread.join(timeout=10)


if __name__ == "__main__":
    main()
