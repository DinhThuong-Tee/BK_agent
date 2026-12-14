from datetime import datetime, timedelta, timezone
from uuid import uuid4

import unittest
from pydantic import ValidationError

from app.contracts import (
    ConversationEnvelope,
    MemoryFact,
    MemoryFactSource,
    PendingAction,
    PendingActionStatus,
    RegulationSearchInput,
    ScheduleEvent,
    ScheduleEventStatus,
    ScheduleSource,
    SkillInvocation,
    SkillMetadata,
    SkillPermission,
)
from app.schemas import RetrievalMode


class ContractTests(unittest.TestCase):
    def test_conversation_and_skill_invocation_json_round_trip(self):
        ids = (uuid4(), uuid4())
        envelope = ConversationEnvelope(
            conversation_id=ids[0], request_id=ids[1], user_input="Hỏi điều kiện phúc tra",
        )
        self.assertEqual(ConversationEnvelope.model_validate_json(envelope.model_dump_json()), envelope)

        invocation = SkillInvocation(
            skill_id="student-forms", conversation_id=ids[0], request_id=ids[1],
            user_input="Soạn email hỏi Ban Đào tạo", context={"locale": "vi"},
        )
        self.assertEqual(SkillInvocation.model_validate_json(invocation.model_dump_json()), invocation)

    def test_regulation_tool_contract_reuses_existing_mode_enum(self):
        result = RegulationSearchInput(query="Điều kiện tốt nghiệp", mode=RetrievalMode.AUTO)
        self.assertEqual(RegulationSearchInput.model_validate_json(result.model_dump_json()), result)
        with self.assertRaises(ValidationError):
            RegulationSearchInput(query="", mode="other")

    def test_skill_metadata_has_explicit_permission_and_rejects_extra_fields(self):
        metadata = SkillMetadata(
            id="schedule-reminder", version="1.0.0", name="Nhắc lịch",
            description="Tạo nhắc lịch sau khi sinh viên duyệt bản xem trước.",
            permissions=[SkillPermission.SCHEDULE_WRITE, SkillPermission.TELEGRAM_SEND],
            publisher="builtin", content_hash="a" * 64,
        )
        self.assertEqual(SkillMetadata.model_validate_json(metadata.model_dump_json()), metadata)
        with self.assertRaises(ValidationError):
            SkillMetadata(**{**metadata.model_dump(), "admin": True})

    def test_sensitive_memory_fact_requires_consent_and_preserves_provenance(self):
        now = datetime.now(timezone.utc)
        fact = MemoryFact(
            id=uuid4(), namespace="academic", subject="MATH101", predicate="credits",
            value=3, source=MemoryFactSource.USER_CONFIRMED, confirmed=True,
            sensitive=True, consent_id=uuid4(), created_at=now, updated_at=now,
        )
        self.assertEqual(MemoryFact.model_validate_json(fact.model_dump_json()), fact)
        with self.assertRaises(ValidationError):
            MemoryFact(
                id=uuid4(), namespace="profile", subject="student", predicate="student_id",
                value="12345678", source=MemoryFactSource.USER_CONFIRMED,
                sensitive=True, created_at=now, updated_at=now,
            )

    def test_schedule_contract_requires_aware_positive_interval(self):
        now = datetime.now(timezone.utc)
        event = ScheduleEvent(
            id=uuid4(), title="Ôn tập", start_at=now, end_at=now + timedelta(hours=1),
            timezone="Asia/Ho_Chi_Minh", status=ScheduleEventStatus.TENTATIVE,
            source=ScheduleSource.MANUAL,
        )
        self.assertEqual(ScheduleEvent.model_validate_json(event.model_dump_json()), event)
        with self.assertRaises(ValidationError):
            ScheduleEvent(title="Sai giờ", start_at=now, end_at=now)
        with self.assertRaises(ValidationError):
            ScheduleEvent(title="Thiếu timezone", start_at=datetime.now(), end_at=datetime.now() + timedelta(hours=1))

    def test_pending_action_requires_idempotency_and_timezone_aware_expiry(self):
        now = datetime.now(timezone.utc)
        action = PendingAction(
            id=uuid4(), conversation_id=uuid4(), request_id=uuid4(), skill_id="schedule-reminder",
            action_type="schedule.create", status=PendingActionStatus.AWAITING_APPROVAL,
            payload={"title": "Nộp báo cáo"}, preview="Tạo nhắc lúc 20:00", payload_hash="b" * 64,
            idempotency_key="conversation/request/action", created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        self.assertEqual(PendingAction.model_validate_json(action.model_dump_json()), action)
        with self.assertRaises(ValidationError):
            PendingAction.model_validate({**action.model_dump(), "expires_at": (now - timedelta(seconds=1))})
