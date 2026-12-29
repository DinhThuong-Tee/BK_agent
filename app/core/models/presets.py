"""Model providers offered as ready cards, on the first screen and in «Cài đặt model»: the student only pastes a key
(docs/model_settings.md, «Thêm nhanh»).

What a card says about price, limits, age and the use of the text was read on the provider's own pages on ``CHECKED``. It
changes without notice, so each card links to those pages, and ``models`` names several ids: ``connect`` keeps the first
one that really answers with this key.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.core.models import client as routed_client
from app.core.models import router as model_router

logger = logging.getLogger(__name__)
CHECKED = "2026-12-29"
RECOMMENDED = "gemini"  # C1 in docs/packaging_plan.md
HELLO = [{"role": "user", "content": 'Trả lời đúng một đối tượng JSON: {"ok": true}'}]
# Models that think count their thinking in max_tokens: the app's own limits (2,000 for a decision) would cut the answer.
ROOM_TO_THINK = {"reasoning_effort": "low", "max_tokens": 8000}


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    base_url: str
    models: tuple[str, ...]  # tried in this order
    free: bool
    price: str
    limits: str
    privacy: str
    steps: tuple[str, ...]
    key_url: str
    links: tuple[tuple[str, str], ...]  # (words, address): where the facts above come from
    options: dict = field(default_factory=dict)


PRESETS = (
    Preset(
        id="gemini", name="Gemini", base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        models=("gemini-helium", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.5-flash-lite"),
        free=True, price="Miễn phí, không cần thẻ ngân hàng.",
        limits="Google giới hạn số lượt mỗi phút và mỗi ngày. Hết lượt trong phút thì app tự chờ; hết lượt trong ngày thì phải đợi hôm sau.",
        privacy="Ở gói miễn phí, Google dùng nội dung bạn gửi để cải tiến sản phẩm, có thể có người đọc, và yêu cầu không gửi thông tin cá nhân. "
                "Chỉ nên hỏi quy chế; đừng dùng gói này cho lịch, điểm hay hồ sơ của bạn. App không gửi lịch Google cho Gemini, trừ khi bạn xác nhận ở phần Nâng cao.",
        steps=("Mở Google AI Studio, đăng nhập bằng Gmail (Google yêu cầu đủ 18 tuổi).", "Bấm «Create API key» rồi sao chép key.",
               "Dán key vào ô dưới đây."),
        key_url="https://aistudio.google.com/apikey",
        links=(("Điều khoản của Google", "https://ai.google.dev/gemini-api/terms"), ("Hạn mức", "https://ai.google.dev/gemini-api/docs/rate-limits")),
        options={**ROOM_TO_THINK, "wait_for_quota": True},
    ),
    Preset(
        id="deepseek", name="DeepSeek", base_url="https://api.deepseek.com", models=("deepseek-flash", "deepseek-v4-flash"),
        free=False, price="Trả phí theo lượng dùng, ước tính 100–300 đồng mỗi câu hỏi. Phải nạp tiền trước.",
        limits="Không giới hạn số lượt mỗi ngày. Đây là model BK-Agent được đo nhiều nhất.",
        privacy="DeepSeek xử lý và lưu dữ liệu tại Trung Quốc. Bạn có quyền yêu cầu họ không dùng dữ liệu của bạn để huấn luyện. "
                "App không gửi lịch Google cho DeepSeek, trừ khi bạn xác nhận ở phần Nâng cao.",
        steps=("Mở trang DeepSeek Platform, tạo tài khoản rồi nạp tiền ở mục Top up.", "Vào «API keys», bấm «Create new API key» rồi sao chép key.",
               "Dán key vào ô dưới đây."),
        key_url="https://platform.deepseek.com/api_keys",
        links=(("Bảng giá", "https://api-docs.deepseek.com/quick_start/pricing"),
               ("Chính sách dữ liệu", "https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html")),
    ),
    Preset(
        id="openrouter", name="OpenRouter", base_url="https://openrouter.ai/api/v1",
        models=("~z-ai/glm-latest:free", "z-ai/glm-5.3:free", "google/gemma-4-31b-it:free", "openrouter/free"),
        free=True, price="Miễn phí, không cần thẻ ngân hàng.",
        limits="50 lượt gọi model mỗi ngày, khoảng 10–15 câu hỏi. Tài khoản từng nạp từ 10 USD được 1.000 lượt mỗi ngày.",
        privacy="Model miễn phí do nhiều nhà cung cấp chạy; một số nơi lưu nội dung và dùng để huấn luyện. Đừng dùng cho lịch, điểm hay hồ sơ của bạn. "
                "App không gửi lịch Google cho OpenRouter, trừ khi bạn xác nhận ở phần Nâng cao.",
        steps=("Mở OpenRouter, tạo tài khoản (OpenRouter yêu cầu đủ 18 tuổi).", "Vào «Keys», bấm «Create API key» rồi sao chép key.",
               "Dán key vào ô dưới đây."),
        key_url="https://openrouter.ai/settings/keys",
        links=(("Hạn mức gói miễn phí", "https://openrouter.ai/docs/api/reference/limits"),
               ("Cài đặt riêng tư", "https://openrouter.ai/settings/privacy")),
        options={**ROOM_TO_THINK, "wait_for_quota": True},
    ),
)


def get(preset_id: str) -> Preset:
    for preset in PRESETS:
        if preset.id == preset_id:
            return preset
    raise KeyError(preset_id)


def saved(preset: Preset) -> model_router.Model | None:
    """The model a card made earlier, or one the student added by hand for the same provider with a key."""
    for item in model_router.models():
        if item.type == "llm" and item.base_url == preset.base_url and model_router.key_for(item):
            return item
    return None


def connect(preset: Preset, key: str) -> tuple[model_router.Model, str]:
    """Save ``key`` with the first model of the card that answers, as the default model. Returns the model and what to tell
    the student; ValueError when the key cannot be used (nothing is saved then).

    Each model tried gets one very short question, which counts as one of the key's calls: listing the models would accept
    a DeepSeek account without money, and any key at all at OpenRouter."""
    import openai

    old = saved(preset)
    names = list(dict.fromkeys([*([old.model_id] if old else []), *preset.models]))  # a model the student chose stays while it answers
    listed = routed_client.test_endpoint(preset.base_url, key, most=None).get("models") or []
    order = [name for name in names if name in listed] or names
    for name in order:
        item = model_router.Model(id=preset.id, type="llm", name=preset.name, model_id=name, base_url=preset.base_url, options=preset.options)
        try:
            routed_client.ask(item, key, HELLO)
            return _keep(preset, name, key), ""
        except openai.NotFoundError:
            continue  # retired, or not for this key: the next one
        except openai.RateLimitError as error:
            quota = model_router.quota(error)
            if quota.none and name != order[-1]:
                continue  # this model has no free calls at all for this key
            return _keep(preset, name, key), f"Key đúng, nhưng {quota.words}."
        except openai.APIStatusError as error:
            if error.status_code == 402:
                return _keep(preset, name, key), "Key đúng, nhưng tài khoản chưa có tiền: nạp tiền xong là hỏi được."
            logger.warning("preset %s: %s answered %s", preset.id, name, error.status_code)
            raise ValueError(f"{preset.name} không nhận key này: {model_router.failure_reason(error)}.") from None
        except openai.OpenAIError as error:
            raise ValueError(f"Chưa thử được key: {model_router.failure_reason(error)}. Kiểm tra mạng rồi thử lại.") from None
    raise ValueError(f"Key này không dùng được model nào của {preset.name} mà BK-Agent biết. "
                     "Bạn thêm model bằng tay ở «Thêm model» trong Cài đặt model.")


def _keep(preset: Preset, name: str, key: str) -> model_router.Model:
    old = saved(preset)
    if old is not None:
        options = {**preset.options, **old.options}
        options.pop("google_calendar", None)  # said of the old key's plan (google_rule.py)
        item = model_router.update_model(old.id, {"model_id": name, "enabled": True, "options": options}, key)
    else:
        item = model_router.add_model("llm", preset.name, name, preset.base_url, key, preset.options)
    model_router.set_default(item.id)
    return item
