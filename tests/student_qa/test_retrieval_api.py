"""POST /retrieval and the agent's search_regulations tool (app/skill_runtime/student_qa/retrieval/, SKILL.md there)."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.contracts.regulations import RegulationSearchResult
from app.main import app
from app.schemas import Citation, RetrievalMode, RetrievalStatus
from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER
from app.skill_runtime.student_qa.retrieval import api
from app.skill_runtime.student_qa.runtime_service import service

ROOT_DIR = Path(__file__).resolve().parents[2]

CONTEXT = (
    "[Nguồn: Quy định chuẩn ngoại ngữ | Điều 3. Chuẩn đầu ra | Trang: https://ctt.hust.edu.vn/a]\n"
    "> Văn bản: QĐ 1234\nSinh viên K68 cần TOEIC 500.\n\n"
    "[Nguồn: Sổ tay sinh viên | Ngoại ngữ]\nNộp chứng chỉ tại Ban Đào tạo.\n\n"
    + GRAPH_HEADER + "\nTổng hợp tự động."
)


def searched(context=CONTEXT, linear=True):
    citation = Citation(id="c1", source="kb_ngoai_ngu.md", section="Điều 3. Chuẩn đầu ra", excerpt="TOEIC 500", score=3.2,
                        title="Quy định chuẩn ngoại ngữ", url="https://ctt.hust.edu.vn/a")
    return RegulationSearchResult(query="q", context=context if linear else "", citations=[citation] if linear else [],
                                  retrieval=RetrievalStatus(linear=linear, graph=linear, selected_mode=RetrievalMode.HYBRID,
                                                            selection_reason="test"))


def post(body, **headers):
    with patch.object(service, "search", return_value=searched()) as search:
        reply = TestClient(app).post("/retrieval", content=body, headers=headers)
    return reply, search


def test_returns_the_passages_their_sources_and_the_graph_summary_apart():
    reply, search = post('{"query": "đầu ra tiếng anh"}'.encode(), **{"Content-Type": "application/json"})
    assert reply.status_code == 200
    search.assert_called_once_with("đầu ra tiếng anh", RetrievalMode.AUTO)  # mode is always auto
    data = reply.json()
    assert data["found"] is True and data["mode"] == "hybrid" and data["graph"] is True
    assert data["passages"] == [
        {"source": "Quy định chuẩn ngoại ngữ", "section": "Điều 3. Chuẩn đầu ra", "page": "https://ctt.hust.edu.vn/a",
         "text": "> Văn bản: QĐ 1234\nSinh viên K68 cần TOEIC 500."},
        {"source": "Sổ tay sinh viên", "section": "Ngoại ngữ", "page": None, "text": "Nộp chứng chỉ tại Ban Đào tạo."}]
    assert data["graph_summary"] == "Tổng hợp tự động."  # never mixed into the passages
    assert data["citations"][0]["url"] == "https://ctt.hust.edu.vn/a"


def test_curl_dash_d_without_a_json_content_type_works():
    reply, _ = post('{"query": "đầu ra tiếng anh"}'.encode(), **{"Content-Type": "application/x-www-form-urlencoded"})
    assert reply.status_code == 200 and reply.json()["found"] is True


def test_another_website_is_refused_and_bad_bodies_are_explained():
    reply, search = post(b'{"query": "x"}', Origin="https://evil.example")
    assert reply.status_code == 403 and not search.called
    assert post(b"{'query': 'x'}")[0].status_code == 422  # single quotes are not JSON
    assert post(b'{"query": ""}')[0].status_code == 422
    assert post(b'{"query": "x", "mode": "local"}')[0].status_code == 422  # no mode: the app chooses


def test_nothing_found_says_so():
    with patch.object(service, "search", return_value=searched(linear=False)):
        data = TestClient(app).post("/retrieval", json={"query": "giá vé máy bay"}).json()
    assert data["found"] is False and data["passages"] == []


def test_the_agent_tool_searches_through_the_skill_and_shows_its_step():
    assert agent_tools.find("search_regulations") is not None
    args = agent_tools.find("search_regulations").arguments(query="đầu ra tiếng anh")
    with patch.object(service, "search", return_value=searched()):
        result = agent_tools.execute_read("search_regulations", args, {}, datetime.now())
    assert result["found"] and result["detail"] == "2 đoạn từ 1 văn bản: Quy định chuẩn ngoại ngữ"
    assert agent_runtime.tool_title("search_regulations", {"query": "đầu ra tiếng anh"}) == \
        "Tra cứu quy chế sinh viên: “đầu ra tiếng anh”"
    assert agent_runtime.found("search_regulations", result) == result["detail"]
    shown = agent_tools.render_result("search_regulations", result)
    assert "TOEIC 500" in shown and "https://ctt.hust.edu.vn/a" in shown
    assert agent_tools.render_result("search_regulations", {"found": False}).startswith("Chưa tìm thấy căn cứ")


def test_skill_file_says_when_to_call_and_how():
    path = ROOT_DIR / "skills" / "student_qa" / "references" / "retrieval_api.md"
    skill = path.read_text(encoding="utf-8")
    assert skill.startswith("---\nname: tra-cuu-quy-che\n")
    assert "## Khi nào gọi" in skill and "**Không gọi**" in skill
    assert "http://127.0.0.1:8000/retrieval" in skill and "search_regulations" in skill


def test_a_recent_search_is_reused_only_for_the_same_profile_and_not_after_it_expires(monkeypatch):
    """Skills review 2026-12-08: the cache was keyed by the query alone, so a search ranked without the student's
    cohort (POST /retrieval, or before a profile change) was reused for a personal turn, and it never expired."""
    from app.core.persona.personalization import SearchProfile, search_profile
    api._recent.clear()
    with patch.object(service, "search", return_value=searched()):
        api.retrieve("chuẩn ngoại ngữ")  # no profile, like POST /retrieval
    assert api.recent_search("chuẩn ngoại ngữ") is not None
    token = search_profile.set(SearchProfile(cohort=68))
    try:
        assert api.recent_search("chuẩn ngoại ngữ") is None
        with patch.object(service, "search", return_value=searched()):
            api.retrieve("chuẩn ngoại ngữ")
        assert api.recent_search("chuẩn ngoại ngữ") is not None
        clock = api.time.monotonic() + api.RECENT_SECONDS + 1
        monkeypatch.setattr(api.time, "monotonic", lambda: clock)
        assert api.recent_search("chuẩn ngoại ngữ") is None
    finally:
        search_profile.reset(token)
        api._recent.clear()

