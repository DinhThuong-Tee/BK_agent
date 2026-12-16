"""Reading images (mcp_servers/services/document_reader/ocr.py): plan items R6 (consent before the outside vision service)
and R7 (a real OCR run on a sample image, no API)."""
import io
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from mcp_servers.services.document_reader import ocr

VISION_ENV = {"VISION_API_KEY": "test-key", "VISION_BASE_URL": "https://vision.example/v1", "VISION_MODEL": "reader"}


def sample_png(text="IT3083 162558", size=(900, 160)) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).text((30, 40), text, fill="black", font=ImageFont.load_default(size=64))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_only_languages_tesseract_has_are_asked_for():
    ocr.languages.cache_clear()
    listed = SimpleNamespace(stdout=b'List of available languages in "tessdata" (3):\neng\nosd\n')
    with patch.object(ocr.subprocess, "run", return_value=listed):
        assert ocr.languages("tesseract-eng-only") == "eng"  # asking for vie too made every image fail
    ocr.languages.cache_clear()
    listed = SimpleNamespace(stdout=b"List of available languages:\neng\nvie\n")
    with patch.object(ocr.subprocess, "run", return_value=listed):
        assert ocr.languages("tesseract-both") == "vie+eng"
    ocr.languages.cache_clear()


def test_the_outside_vision_service_needs_the_students_consent(monkeypatch):
    for key, value in VISION_ENV.items():
        monkeypatch.setenv(key, value)
    image = sample_png()
    calls = []
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: calls.append(kwargs) or SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="IT3083 162558"))]))))
    with patch.object(ocr, "_tesseract", return_value=None), patch("app.core.models.llm.make_client", return_value=client):
        with pytest.raises(HTTPException) as asked:
            ocr.read_image_bytes(image)
        assert asked.value.status_code == 428 and "vision.example" in asked.value.detail
        assert calls == []  # nothing left this computer
        assert ocr.read_image_bytes(image, allow_remote=True) == "IT3083 162558"
        assert len(calls) == 1

        from app.main import app
        upload = lambda headers: TestClient(app).post(  # noqa: E731
            f"/v1/chat/attachments?session_id={uuid4()}", content=image,
            headers={"Content-Type": "image/png", "X-Filename": "tkb.png", **headers})
        assert upload({}).status_code == 428
        assert len(calls) == 1
        agreed = upload({"X-Allow-Remote-OCR": "1"})
    assert agreed.status_code == 200 and agreed.json()["text"] == "IT3083 162558"


@pytest.mark.skipif(ocr._tesseract() is None, reason="no Tesseract on this machine")
def test_tesseract_reads_course_and_class_codes_from_an_image():
    text = ocr.read_image_bytes(sample_png())
    assert "IT3083" in text and "162558" in text


def tsv(*confidences):
    header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [f"5\t1\t1\t1\t1\t{index}\t0\t0\t10\t10\t{score}\tword{index}" for index, score in enumerate(confidences, 1)]
    return "\n".join([header, "1\t1\t0\t0\t0\t0\t0\t0\t900\t160\t-1\t", *rows]).encode()


def fake_tesseract(confidences):
    """--list-langs, then the plain text run, then the TSV run."""
    def run(command, **kwargs):
        if "--list-langs" in command:
            return SimpleNamespace(stdout=b"eng\n", returncode=0)
        if command[-1] == "tsv":
            return SimpleNamespace(stdout=tsv(*confidences), returncode=0)
        return SimpleNamespace(stdout=b"IT3O83 1G2558", returncode=0)
    return run


@pytest.mark.parametrize("confidences, remote", [((35, 42, 50), True), ((91, 88, 95), False)])
def test_a_poor_local_reading_offers_the_outside_service(monkeypatch, confidences, remote):
    # skill_specs 7.8 step 4 (T-DOC-06/07): asked only when the local reading is poor; refusing sends nothing.
    for key, value in VISION_ENV.items():
        monkeypatch.setenv(key, value)
    ocr.languages.cache_clear()
    calls = []
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: calls.append(kwargs) or SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="IT3083 162558"))]))))
    with patch.object(ocr, "_tesseract", return_value="tesseract"), \
         patch.object(ocr.subprocess, "run", side_effect=fake_tesseract(confidences)), \
         patch("app.core.models.llm.make_client", return_value=client):
        if remote:
            with pytest.raises(HTTPException) as asked:
                ocr.read_image_bytes(sample_png())
            assert asked.value.status_code == 428 and "chưa rõ" in asked.value.detail and calls == []
            assert ocr.read_image_bytes(sample_png(), allow_remote=True) == "IT3083 162558"
            assert len(calls) == 1
        else:
            assert ocr.read_image_bytes(sample_png()) == "IT3O83 1G2558" and calls == []
    ocr.languages.cache_clear()


def test_without_an_outside_service_the_local_reading_is_kept(monkeypatch):
    for key in VISION_ENV:
        monkeypatch.delenv(key, raising=False)
    ocr.languages.cache_clear()
    with patch.object(ocr, "_tesseract", return_value="tesseract"), \
         patch.object(ocr.subprocess, "run", side_effect=fake_tesseract((20,))) as run:
        assert ocr.read_image_bytes(sample_png()) == "IT3O83 1G2558"
    assert not any(call.args[0][-1] == "tsv" for call in run.call_args_list)  # not even measured
    ocr.languages.cache_clear()


# --- 2026-12-07: page mode, a poor reading, the image reader on this computer's Ollama ------------------------------

def test_tesseract_reads_the_page_as_one_block():
    # The default page segmentation cut a timetable into column blocks: codes no longer stood on their row.
    ocr.languages.cache_clear()
    with patch.object(ocr.subprocess, "run", side_effect=fake_tesseract((91,))) as run:
        with patch.object(ocr, "_tesseract", return_value="tesseract"):
            ocr.read_image_bytes(sample_png())
            ocr.local_quality("tesseract", sample_png())
    runs = [call.args[0] for call in run.call_args_list if "--list-langs" not in call.args[0]]
    assert runs and all(command[command.index("--psm") + 1] == "6" for command in runs)
    ocr.languages.cache_clear()


@pytest.mark.parametrize("confidences, is_poor", [
    ((91, 92, 90, 93, 89, 95, 94, 90, 91, 92), False),      # a clear image
    ((80, 78, 76, 79, 81, 77, 80, 78, 79, 80), True),       # every word middling: mean under 85
    ((95, 96, 94, 97, 95, 96, 94, 95, 40, 30), True),       # a high mean, but a fifth of the words are weak
])
def test_a_poor_reading_is_told_by_the_mean_or_by_the_weak_words(confidences, is_poor):
    ocr.languages.cache_clear()
    with patch.object(ocr.subprocess, "run", side_effect=fake_tesseract(confidences)):
        assert ocr.poor(ocr.local_quality("tesseract", sample_png())) is is_poor
    ocr.languages.cache_clear()


@pytest.fixture
def routed_ollama_reader(monkeypatch):
    """The router on, with the image reader on this computer's Ollama; returns a setter for what Ollama reports."""
    from app.core.models import router as model_router
    for key in VISION_ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    model_router.save_settings(model_router._empty())
    reader = model_router.add_model("ocr", "Ollama", "qwen2.5vl:7b", model_router.OLLAMA_BASE)
    model_router.set_tasks({"ocr": reader.id})
    reported = {"state": "not_running", "models": []}
    monkeypatch.setattr(model_router, "ollama_state", lambda refresh=False: reported)
    return lambda state, models=(): reported.update(state=state, models=list(models))


def test_an_ollama_reader_counts_only_while_ollama_runs_and_has_the_model(routed_ollama_reader):
    from app.core.models import llm
    assert llm.vision_model() is None                       # Ollama stopped
    routed_ollama_reader("ready", ["qwen2.5:7b"])
    assert llm.vision_model() is None                       # only the chat model pulled: no consent question to fail
    with patch.object(ocr, "_tesseract", return_value=None), pytest.raises(HTTPException) as missing:
        ocr.read_image_bytes(sample_png())
    assert missing.value.status_code == 503 and "Tesseract" in missing.value.detail
    routed_ollama_reader("ready", ["qwen2.5:7b", "qwen2.5vl:7b"])
    assert llm.vision_model() == "auto"


def test_the_consent_question_says_an_ollama_reader_keeps_the_image_on_this_computer(routed_ollama_reader):
    routed_ollama_reader("ready", ["qwen2.5vl:7b"])
    with patch.object(ocr, "_tesseract", return_value=None), pytest.raises(HTTPException) as asked:
        ocr.read_image_bytes(sample_png())
    assert asked.value.status_code == 428
    assert "trên chính máy này" in asked.value.detail and "không gửi ra ngoài" in asked.value.detail
    assert "bên ngoài (127.0.0.1)" not in asked.value.detail


def test_an_ollama_cloud_model_is_still_an_outside_service(routed_ollama_reader):
    from app.core.models import router as model_router
    from app.core.models import ollama as ollama_setup
    cloud = model_router.add_model("ocr", "Ollama cloud", "qwen3-vl:235b-cloud", model_router.OLLAMA_BASE)
    model_router.set_tasks({"ocr": cloud.id})
    assert ollama_setup.is_cloud_model("qwen3-vl:235b-cloud") and not ollama_setup.on_this_computer("ocr")
    with patch.object(ocr, "_tesseract", return_value=None), pytest.raises(HTTPException) as asked:
        ocr.read_image_bytes(sample_png())
    assert asked.value.status_code == 428 and "bên ngoài" in asked.value.detail


def test_the_app_starts_ollama_for_an_ollama_reader_without_pulling(routed_ollama_reader, monkeypatch, tmp_path):
    from app.core.models import ollama as ollama_setup
    from app.core.models import router as model_router
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(model_router, "OLLAMA_EXE", tmp_path / "ollama.exe")  # Ollama is in the app's folder
    model_router.OLLAMA_EXE.write_bytes(b"MZ")
    launched, started = [], []
    monkeypatch.setattr(ollama_setup, "launch", lambda: launched.append(True))
    monkeypatch.setattr(ollama_setup, "start", lambda model=None: started.append(model))
    ollama_setup.on_startup()                               # the default model is not Ollama; the reader is
    assert launched == [True] and started == []
    routed_ollama_reader("ready", [])
    ollama_setup.on_startup()                               # already running: nothing to do
    assert launched == [True]
