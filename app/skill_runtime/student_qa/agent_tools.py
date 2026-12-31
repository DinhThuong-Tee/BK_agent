"""The agent loop's ``search_regulations`` tool (Skill.agent_tools; the same search as POST /retrieval)."""
from __future__ import annotations

import re

from pydantic import Field

from app.core.chat.follow_up import names_nothing, previous_for
from app.core.progress import quoted
from app.core.skills.api import AgentTool, ToolArguments
from app.schemas import ChatResponse, RetrievalMode
from app.skill_runtime.student_qa.retrieval.api import merged_searches, prefetch, recent_search, search_for_agent
from app.skill_runtime.student_qa.school_updates import lookup

REGULATIONS_TITLE = 'Tra cứu quy chế sinh viên'  # also the step of the regulations answer (app/core/chat/api.py)
NOT_FOUND = 'Mình chưa tìm thấy căn cứ trong quy chế và văn bản của Trường cho câu này.'


class RegulationQuery(ToolArguments):
    query: str = Field(min_length=1, max_length=500)


def _clean(value) -> str:
    return str(value).replace('|', '\\|').replace('\n', ' ')


def render(result: dict) -> str:
    if not result.get('found'):
        return 'Chưa tìm thấy căn cứ trong quy chế và văn bản của Trường cho câu này.'
    quotes = ['> ' + _clean(item['text'][:400]) for item in result.get('passages', [])[:3]]
    sources = ['• ' + _clean(item['title']) + ', ' + _clean(item['section']) + (f" ({item['url']})" if item.get('url') else '')
               for item in result.get('sources', [])[:6]]
    return 'Trích từ quy chế:\n' + '\n\n'.join(quotes) + '\n\nNguồn:\n' + '\n'.join(sources)


def title(arguments: dict) -> str:
    query = arguments.get('query')
    return REGULATIONS_TITLE + (': ' + quoted(str(query)) if query else '')


UNREAD_ATTACHMENT = '\n\nLưu ý: câu trả lời này chưa đọc được tệp đính kèm của bạn; hãy thử lại sau.'


def answer(goal: str, arguments: dict, attachment: str = '') -> ChatResponse:
    """The main path's answer after search_regulations: the regulations answer model over the passages that step
    found (searched again only if this process no longer has them), with its sources and link policy. No cited
    passage: the same refusal as /hoi, never an answer from the GraphRAG summary alone. ``attachment`` (the file the
    chat holds) is shown to the answer model, not searched, as on the old chain (app/core/chat/api.py): a question
    about the file is answered from it even without a cited passage (T-DOC-01)."""
    return answer_many(goal, [arguments], attachment)


SEARCHED_PARTS = ('\n(Ghi chú của hệ thống: câu hỏi có nhiều ý, app đã tra quy chế cho từng câu sau: {queries}. Trả lời đủ '
                  'mọi ý của câu hỏi; ý nào các đoạn có nguồn không nói tới thì nói rõ là chưa tìm thấy.)')
CONTINUES = ('\n(Ghi chú của hệ thống: câu hỏi quy chế trước đó trong cuộc trò chuyện: «{previous}». Ý nào của câu này nói '
             'tiếp nó, như "có được xét không", thì hiểu theo nó; không trả lời lại câu trước.)')
MAX_PARTS = 4
SYSTEM_NOTE = '\n(Ghi chú của hệ thống:'  # what the app appends to a question; not a part of it
_PART_END = re.compile(r'[?;]+|,\s*(?=còn\s)', re.IGNORECASE)


def question_parts(goal: str) -> list[str]:
    """The questions one message asks ("… có được xét không? còn ngoại ngữ cần bao nhiêu điểm?"), or [] for one."""
    parts = [part.strip(' ,.') for part in _PART_END.split(goal.split(SYSTEM_NOTE)[0])]
    parts = [part + '?' for part in parts if len(part.split()) >= 3]
    return parts[:MAX_PARTS] if len(parts) > 1 else []


def answer_many(goal: str, calls: list[dict], attachment: str = '', previous: str = '') -> ChatResponse:
    """``_answer_many`` with, above it, what the app found of a student number in the documents the student added
    (school_updates/lookup.py). The number itself stays masked for the model; with no passage, the row is the answer."""
    looked = lookup.report(goal.split(SYSTEM_NOTE)[0])
    if looked is None:
        return _answer_many(goal, calls, attachment, previous)
    result = _answer_many(goal + lookup.NOTE, calls, attachment, previous)
    alone = result.generated_by in ('no-retrieval', 'grounded-fallback')  # no model wrote about it
    return result.model_copy(update={
        'answer': looked.text if alone else looked.text + '\n\n' + result.answer,
        'links': None if result.links is None else [*looked.links, *result.links],
        'task_status': 'done' if alone and looked.found else result.task_status})


def _answer_many(goal: str, calls: list[dict], attachment: str, previous: str) -> ChatResponse:
    """``answer`` over the passages of every search the run made. The decision model is told to search each part of a
    question of several, but does not always: when it made fewer searches than there are parts, each part is searched
    here (passages only, never GraphRAG). A question of several parts also keeps the passages of the ``previous`` one it
    may go on from, since the model's own query can miss them ("CPA 1.9 thì có được xét không?" after "Điều kiện xét
    tốt nghiệp là gì?" lost its CPA half both ways, 2026-12-24). A query that is a follow-up as typed ("Còn K67 thì
    sao?") names no topic and finds other rules: it is searched again after ``previous``, passages only; one with words
    of its own ("Còn học phí K66 thì sao?") keeps the passages it found too (2026-12-25)."""
    from app.skill_runtime.student_qa.runtime_service import service

    queries = list(dict.fromkeys(str(call.get('query') or goal) for call in calls))
    parts = question_parts(goal)
    framed = {query: service.follow_up_query(topic, query) for query in queries
              if not parts and (topic := previous_for(query, previous))}
    searches = [service.search(text, RetrievalMode.LINEAR) for text in framed.values()]
    searches += [recent_search(query) or service.search(query, RetrievalMode.AUTO) for query in queries
                 if query not in framed or not names_nothing(query)]
    queries = [framed.get(query, query) for query in queries]
    missing = parts if len(queries) < len(parts) else []
    added = [text for text in [previous if parts else '', *missing] if text and text not in queries]
    searches += [recent_search(text) or service.search(text, RetrievalMode.LINEAR) for text in added]
    queries += missing
    searched = searches[0] if len(searches) == 1 else merged_searches(searches)
    asked, follows = goal, None
    if len(queries) > 1:
        asked += SEARCHED_PARTS.format(queries='; '.join(f'«{query}»' for query in dict.fromkeys(queries)))
        asked += CONTINUES.format(previous=previous) if previous else ''
    else:
        follows = previous_for(goal.split(SYSTEM_NOTE)[0], previous)  # "Còn K67 thì sao?": answered in the frame of the earlier question
    refused = ChatResponse(answer=NOT_FOUND, citations=[], retrieval=searched.retrieval, generated_by='no-retrieval',
                           task_status='needs_information', links=[])
    if not searched.retrieval.linear and not attachment:
        return refused
    result = service.answer_searched(asked, searched, previous=follows, attachment=attachment or None)
    if not result.retrieval.linear and (not result.answer.strip() or result.generated_by == 'grounded-fallback'):
        return refused  # only the file could answer, and no model read it
    result.actions.append({'type': 'builtin_skill', 'skill_id': 'student-qa'})
    if attachment and result.generated_by != 'grounded-fallback':
        result.actions.append({'type': 'builtin_skill', 'skill_id': 'document-reader'})
    elif attachment:
        result.answer += UNREAD_ATTACHMENT  # the grounded fallback does not read the file (review F047)
    return result


SEARCH_REGULATIONS = AgentTool(
    name='search_regulations',
    description=('Tra cứu quy chế, quy định, thủ tục, mốc thời gian, mức phí, đầu mối của Trường (skill '
                 'tra-cuu-quy-che). Gọi khi người dùng muốn BIẾT một điều trong quy chế/thủ tục, hoặc khi '
                 'việc cần làm phụ thuộc quy định (hạn chót, điều kiện). query = câu hỏi nguyên văn; '
                 'câu nối tiếp thì viết đủ chủ đề. Cả khi hỏi một mã số sinh viên có trong danh sách Trường công bố không: app tự tra mã số đã che. Chỉ nêu điều có trong passages kèm nguồn; found=false thì nói chưa tìm thấy căn cứ.'),
    arguments=RegulationQuery,
    run=lambda args: search_for_agent(args.query),
    title=title,
    found=lambda result: result.get('detail') or '',
    render=render,
    answer=answer,
    answer_many=answer_many,
    reusable=True,  # the corpus changes only when an index is activated (app/core/agent/read_cache.py)
    prefetch=prefetch,  # the passages of "query = câu hỏi nguyên văn", searched while the model decides
)
