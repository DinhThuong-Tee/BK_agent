"""Declaration of the built-in skill `student-qa` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill

from app.skill_runtime.student_qa.agent_tools import SEARCH_REGULATIONS

SKILL = Skill(
    id='student-qa',
    handler='retrieval',
    version='1.0.0',
    # The agent loop's search_regulations tool: when to call it is in references/retrieval_api.md (also POST /retrieval).
    agent_tools=(SEARCH_REGULATIONS,),
)
