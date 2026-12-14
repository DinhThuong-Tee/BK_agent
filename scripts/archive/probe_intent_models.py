"""Compare configured-provider models using invented data, never saved user messages."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from openai import OpenAI
from app.core.settings import settings

PROMPT = '''Bạn phân tích yêu cầu tiếng Việt thành JSON, không trả lời hội thoại.
Ngày hiện tại 2026-10-23, múi giờ UTC+7. Không cần từ khóa cố định.
Trả JSON gồm action (calendar_add/advisory/clarify), title, day (YYYY-MM-DD), start (HH:MM), reminder_minutes.
Ví dụ giả lập: Sáng mai lúc 8 rưỡi có buổi chạy bộ, báo mình sớm 10 phút nha.
'''


def probe(model):
    started = time.monotonic()
    try:
        client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url, timeout=18, max_retries=0)
        response = client.chat.completions.create(model=model, temperature=0, max_tokens=350,
            response_format={'type': 'json_object'}, messages=[{'role': 'user', 'content': PROMPT}])
        result = json.loads(response.choices[0].message.content)
        return {'model': model, 'seconds': round(time.monotonic() - started, 2), 'ok': True, 'result': result}
    except Exception as exc:
        return {'model': model, 'seconds': round(time.monotonic() - started, 2), 'ok': False,
                'error': type(exc).__name__, 'status': getattr(exc, 'status_code', None)}


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(probe, ['deepseek-chat', 'deepseek-v4-flash', 'qwen-plus', 'qwen-max']):
            print(json.dumps(result, ensure_ascii=True), flush=True)
