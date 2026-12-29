"""Tool ``draft_profile_facts``: dữ kiện sinh viên gõ trong chat thành bản nháp hồ sơ học tập, chưa lưu gì."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.agent import tools as agent_tools
from app.core.skills.api import ToolRetry, ToolStop
from app.skill_runtime.study_profile import draft_facts, task_profile


def draft(**arguments):
    return draft_facts.draft_profile_facts(draft_facts.ProfileDraft.model_validate(arguments))


def test_the_loop_offers_it_as_a_drafting_tool():
    entry = agent_tools.catalog()['draft_profile_facts']
    assert entry['terminal'] is True and 'facts' in entry['parameters']['properties']


def test_a_typed_grade_becomes_a_draft_and_nothing_more():
    made = draft(facts=[{'code': 'IT1110', 'grade': 'b+', 'credits': 4}])
    fact, = made.intent.facts
    assert made.intent.action == 'index_document' and (fact.code, fact.grade, fact.credits) == ('IT1110', 'B+', Decimal(4))
    assert made.record == {'courses': 1, 'semester': None}  # no grade in the run's trace
    assert task_profile.describe_fact(fact) == '• IT1110: điểm B+; 4 tín chỉ'


def test_a_prerequisite_and_a_credit_limit_are_drafted():
    fact, = draft(facts=[{'code': 'MI1124', 'prerequisites': ['MI1114']}]).intent.facts
    assert task_profile.describe_fact(fact) == '• MI1124: tiên quyết: MI1114'
    intent = draft(semester='20262', credit_limit=18).intent
    assert (intent.semester, intent.credit_limit, intent.facts) == ('20262', 18, [])


def test_a_grade_off_the_scale_stops_the_whole_draft():
    with pytest.raises(ToolStop, match='E\\+.*không có trong thang điểm|không có trong thang điểm: IT1110: “E\\+”'):
        draft(facts=[{'code': 'IT1110', 'grade': 'E+'}, {'code': 'MI1111', 'grade': 'A'}])


@pytest.mark.parametrize('arguments', [{}, {'facts': [{'code': 'IT1110'}]}, {'facts': [{'code': 'IT1110', 'grade': 'F', 'passed': True}]}])
def test_nothing_to_save_or_facts_that_disagree_go_back_to_the_model(arguments):
    with pytest.raises(ToolRetry):
        draft(**arguments)
