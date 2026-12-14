"""Versionable contracts shared by the future agent, skills, and adapters.

In use: PendingAction (app/agent/approvals.py) and RegulationSearchInput/Result (student_qa). The schedule,
conversation, memory and skills contracts are planned only; their modules say what the real data is (F141).
"""

from app.contracts.actions import PendingAction, PendingActionStatus
from app.contracts.conversation import ConversationEnvelope, SkillInvocation
from app.contracts.memory import MemoryFact, MemoryFactSource
from app.contracts.regulations import RegulationSearchInput, RegulationSearchResult
from app.contracts.schedule import ScheduleEvent, ScheduleEventStatus, ScheduleSource
from app.contracts.skills import SkillMetadata, SkillPermission

__all__ = [
    "ConversationEnvelope",
    "MemoryFact",
    "MemoryFactSource",
    "PendingAction",
    "PendingActionStatus",
    "RegulationSearchInput",
    "RegulationSearchResult",
    "ScheduleEvent",
    "ScheduleEventStatus",
    "ScheduleSource",
    "SkillInvocation",
    "SkillMetadata",
    "SkillPermission",
]
