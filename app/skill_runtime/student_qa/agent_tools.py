"""The agent loop's ``search_regulations`` tool (Skill.agent_tools; the same search as POST /retrieval)."""
from __future__ import annotations

from pydantic import Field

from app.core.progress import quoted
from app.core.skills.api import AgentTool, ToolArguments
from app.schemas import ChatResponse, RetrievalMode
from app.skill_runtime.student_qa.retrieval.api import prefetch, recent_search, search_for_agent

REGULATIONS_TITLE = 'Tra cứu quy chế sinh viên'  # also the step of the regulations answer (app/core/chat/api.py)
NOT_FOUND = 'Mình chưa tìm thấy căn cứ trong quy chế và văn bản của Trường cho câu này.'


class RegulationQuery(ToolArguments):
    query: str = Field(min_length=1, max_length=500)


def _clean(value) -> str:
    return str(value).replace('|', '\\|').replace('\n', ' ')


def render(result: dict) -> str:
    if not result.get('found'):
        return 'Chưa tìm thấy căn cứ trong quy chế và văn bản của Trường cho câu này.'
    if result.get('summary'):
        return 'Tổng hợp từ đồ thị tri thức (chưa đối chiếu với văn bản gốc):\n\n' + result['summary']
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
    from app.skill_runtime.student_qa.runtime_service import service

    query = str(arguments.get('query') or goal)
    searched = recent_search(query) or service.search(query, RetrievalMode.AUTO)
    refused = ChatResponse(answer=NOT_FOUND, citations=[], retrieval=searched.retrieval, generated_by='no-retrieval',
                           task_status='needs_information', links=[])
    if not searched.retrieval.answerable and not attachment:
        return refused
    result = service.answer_searched(goal, searched, attachment=attachment or None)
    if not result.retrieval.answerable and (not result.answer.strip() or result.generated_by == 'grounded-fallback'):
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
                 'việc cần làm phụ thuộc quy định (hạn chót, điều kiện). query = câu hỏi nguyên văn. Chỉ '
                 'nêu điều có trong passages kèm nguồn; found=false thì nói chưa tìm thấy căn cứ.'),
    arguments=RegulationQuery,
    run=lambda args: search_for_agent(args.query),
    title=title,
    found=lambda result: result.get('detail') or '',
    render=render,
    answer=answer,
    reusable=True,  # the corpus changes only when an index is activated (app/core/agent/read_cache.py)
    prefetch=prefetch,  # the passages of "query = câu hỏi nguyên văn", searched while the model decides
)
