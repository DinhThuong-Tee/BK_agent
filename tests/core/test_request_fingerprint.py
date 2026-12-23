"""Idempotency must cover all request fields that change routing or content."""
import hashlib
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import chat_store
from app.core.chat import api as chat_api
from app.schemas import ChatRequest, RetrievalMode
from app.core.tasks.helpers import reply


def test_default_fingerprint_remains_compatible_with_existing_receipts():
    request = ChatRequest(question='Hỏi quy định')
    legacy = hashlib.sha256(json.dumps({'question': request.question, 'attachment': 'None'}, ensure_ascii=False).encode()).hexdigest()
    assert chat_store.request_fingerprint(request) == legacy


@pytest.mark.parametrize('field,value', [
    # 'mode' is not here: ChatRequest always resolves it to auto, so a requested mode cannot change the request.
    ('project_id', str(uuid4())), ('draft_id', str(uuid4())),
    ('attachment_id', str(uuid4())), ('conversation', ['ngữ cảnh khác']),
])
def test_routing_or_content_change_changes_request_fingerprint(field, value):
    base = {'question': 'Hỏi quy định', 'session_id': str(uuid4()), 'request_id': str(uuid4())}
    first = ChatRequest.model_validate(base)
    second = ChatRequest.model_validate({**base, field: value})
    assert chat_store.request_fingerprint(first) != chat_store.request_fingerprint(second)


def test_same_request_id_with_different_mode_is_not_replayed(tmp_path):
    session, request_id = uuid4(), uuid4()
    first = ChatRequest(question='Điều kiện tốt nghiệp?', session_id=session, request_id=request_id, mode=RetrievalMode.LINEAR)
    second = first.model_copy(update={'mode': RetrievalMode.LOCAL})
    result = reply('nguồn')
    result.retrieval.linear = True
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'project_for_session', return_value=None), \
         patch.object(chat_api.agent, 'handle', return_value=None), \
         patch.object(chat_api.agent, 'advisory_question', return_value=first.question), \
         patch.object(chat_api, 'keyword_routes', return_value=()), \
         patch.object(chat_api.student_requests, 'requested_template', return_value=None), \
         patch.object(chat_api, 'select_skills', return_value=([], 'test')), \
         patch.object(chat_api.service, 'answer', return_value=result) as answer:
        assert chat_api.chat(first, None).answer == 'nguồn'
        with pytest.raises(HTTPException) as error:
            chat_api.chat(second, None)
    assert error.value.status_code == 409
    answer.assert_called_once()
