from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_reports_loaded_documents() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["documents"] > 0


def test_chat_returns_citations_without_calling_provider(monkeypatch) -> None:
    from app.main import service

    monkeypatch.setattr(service, "_generate", lambda question, context, previous=None: ("Câu trả lời kiểm thử", "test"))
    monkeypatch.setattr(service.graph, "enabled", False)  # mode is always auto; keep the test off paid GraphRAG
    response = client.post("/v1/chat", json={"question": "Điều kiện xét tốt nghiệp là gì?", "mode": "linear"})
    payload = response.json()
    assert response.status_code == 200
    assert payload["answer"] == "Câu trả lời kiểm thử"
    assert payload["citations"]
    assert payload["retrieval"]["linear"] is True


def test_requested_mode_is_ignored_and_auto_is_used(monkeypatch) -> None:
    from app.main import service

    monkeypatch.setattr(service, "_generate", lambda question, context, previous=None: ("Câu trả lời kiểm thử", "test"))
    monkeypatch.setattr(service.graph, "enabled", False)
    response = client.post("/v1/chat", json={"question": "Đơn phúc tra điểm nộp ở đâu?", "mode": "graph"})
    assert response.status_code == 200
    assert response.json()["retrieval"]["selected_mode"] != "graph"  # the router decided, not the client
