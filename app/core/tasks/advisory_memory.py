"""What a regulations answer leaves for the next turn of the chat (``TaskAgentCore`` inherits ``AdvisoryMemoryMixin``):
the exchange in the history and the receipt, the dates it gave (handoff to personal-calendar), the sources it cited
(handoff to student-requests: the form card names them) and its topic (a follow-up continues it)."""
from __future__ import annotations

from app import chat_store
from app.core import progress
from app.core.settings import TURN_TEXT_LIMIT
from app.core.tasks import intents as task_intents
from app.core.tasks.session_locks import session_lock

SOURCE_FIELDS = {'id', 'source', 'section', 'excerpt', 'score', 'article', 'retriever', 'source_id', 'title', 'url', 'verified'}


def advisory_sources(citations, limit=3):
    """Up to ``limit`` cited documents, one per (document, article), with a short excerpt, to hand on."""
    sources, seen = [], set()
    for citation in citations or ():
        item = citation.model_dump(mode='json', include=SOURCE_FIELDS)
        key = (item.get('source_id') or item.get('source'), item.get('article'))
        if key in seen:
            continue
        seen.add(key)
        item['excerpt'] = item['excerpt'][:500]
        sources.append(item)
        if len(sources) == limit:
            break
    return sources


def keep_advisory(state, topic, citations):
    """What an agent run's regulations answer leaves for a form card asked next (``advisory_topic``,
    ``advisory_sources``), in ``state``, which the caller saves."""
    state['advisory_topic'] = topic[:1000]
    sources = advisory_sources(citations)
    if sources:
        state['advisory_sources'] = sources
    else:
        state.pop('advisory_sources', None)


class AdvisoryMemoryMixin:
    def remember_advisory(self, request, response, topic=None):
        """Record the exchange; ``topic`` is the regulations topic a later follow-up continues."""
        if not request.session_id or not request.request_id:
            return
        with session_lock(str(request.session_id)):
            session = str(request.session_id)
            state = chat_store.get_state(session)
            state['history'] = [*state.get('history', [])[-10:], {'role': 'user', 'text': request.question[:TURN_TEXT_LIMIT]}, {'role': 'assistant', 'text': response.answer[:TURN_TEXT_LIMIT]}]
            # Dates the answer gave stay for the next calendar request (handoff to personal-calendar, T-X-02/T-X-08).
            # A reply without dates on the same topic (a form card) keeps them; a new question drops the old ones.
            dates = task_intents.mentioned_dates(response.answer)
            if dates:
                state['advisory_dates'] = dates
            elif topic != state.get('advisory_topic') or not topic:
                state.pop('advisory_dates', None)
            # The sources it cited go the same way (handoff to student-requests: the form card names them).
            sources = advisory_sources(response.citations)
            if sources:
                state['advisory_sources'] = sources
            elif topic != state.get('advisory_topic') or not topic:
                state.pop('advisory_sources', None)
            if topic:
                state['advisory_topic'] = topic[:1000]
            else:
                state.pop('advisory_topic', None)
            chat_store.put_state(session, state)
            fingerprint = chat_store.request_fingerprint(request)
            saved = progress.with_steps(response.model_dump(mode='json'))  # the steps shown again with the history
            chat_store.put_receipt(session, str(request.request_id), fingerprint, saved)
            chat_store.record_exchange(session, str(request.request_id), request.question, saved, hidden=request.resume)

    def advisory_sources(self, request):
        """The sources the last regulations answer cited (``advisory_sources``), as Citation dicts."""
        if not request.session_id:
            return []
        return chat_store.get_state(str(request.session_id)).get('advisory_sources', [])

    def advisory_topic(self, request):
        """The last standalone regulations question in this chat, if any."""
        if not request.session_id:
            return None
        return chat_store.get_state(str(request.session_id)).get('advisory_topic')
