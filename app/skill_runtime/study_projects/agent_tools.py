"""The study projects' agent tool (Skill.agent_tools; docs/agent_main_path_plan.md 5g): open the projects card.

The card is the one the keyword route shows (routing.respond): the student creates, opens, renames or deletes a
project and uploads its documents there, with its own buttons. The tool reads and writes nothing. Offered only on the
main path (AGENT_MAIN_PATH).
"""
from __future__ import annotations

from app.core.skills.api import AgentTool, Draft, Match, ToolArguments, Turn
from app.skill_runtime.study_projects import routing


class ProjectsCard(ToolArguments):
    pass


def open_projects(args: ProjectsCard) -> Draft:
    return Draft(None, {}, response=routing.respond(Turn(question=''), Match('study-projects', 'projects')))


OPEN_PROJECTS = AgentTool(
    name='open_projects',
    description=('Mở thẻ Dự án học tập trong chat: tạo, mở, đổi tên, xóa dự án và tải tài liệu vào dự án. Sinh viên tự '
                 'thao tác trên thẻ; tool không tạo hay xóa gì.'),
    arguments=ProjectsCard, run=open_projects, drafts=True, main_path_only=True,
    title=lambda arguments: 'Mở thẻ Dự án học tập',
)
