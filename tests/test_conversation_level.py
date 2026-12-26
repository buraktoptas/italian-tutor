from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.models.analysis import CEFRLevel
from backend.models.cefr_progress import (
    EstimateStatus,
    SkillType,
)
from backend.models.conversation_guidance import (
    ConversationGuidance,
)
from backend.services.cefr_progress import (
    CEFRProgressService,
)
from backend.services.conversation_guidance import (
    ConversationGuidanceService,
)
from backend.services.learning_priority import (
    LearningPriorityService,
)


@pytest.fixture
def service():
    return CEFRProgressService()


def make_observations(levels):
    from backend.models.cefr_progress import (
        SkillObservation,
    )

    started_at = datetime(
        2026,
        1,
        1,
        tzinfo=timezone.utc,
    )

    return [
        SkillObservation(
            session_id=f"session-{index}",
            analysis_version=1,
            started_at=(
                started_at + timedelta(days=index)
            ).isoformat(),
            duration_seconds=300,
            skill=SkillType.OVERALL,
            estimated_level=level,
            confidence=0.9,
            audio_analyzed=True,
            model="test-model",
        )
        for index, level in enumerate(levels)
    ]


def evaluate(service, levels):
    return service.evaluate_skill(
        SkillType.OVERALL,
        make_observations(levels),
    )


def test_no_observations(service):
    estimate = evaluate(
        service,
        [],
    )

    assert service.get_conversation_level(
        estimate
    ) is None


def test_provisional_level_used(service):
    estimate = evaluate(
        service,
        [CEFRLevel.B1],
    )

    assert estimate.status == (
        EstimateStatus.PROVISIONAL
    )

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.B1


def test_consistent_level_used(service):
    estimate = evaluate(
        service,
        [
            CEFRLevel.B1,
            CEFRLevel.B1,
            CEFRLevel.B2,
        ],
    )

    assert estimate.status == (
        EstimateStatus.CONSISTENT
    )

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.B1


def test_inconsistent_estimate_lower_median(
    service,
):
    estimate = evaluate(
        service,
        [
            CEFRLevel.A2,
            CEFRLevel.B1,
        ],
    )

    assert estimate.estimated_level is None
    assert estimate.provisional_level is None

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.A2


def test_inconsistent_estimate_odd_count(
    service,
):
    estimate = evaluate(
        service,
        [
            CEFRLevel.A2,
            CEFRLevel.B1,
            CEFRLevel.B2,
        ],
    )

    assert estimate.status == (
        EstimateStatus.INCONSISTENT
    )

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.B1


def test_high_outlier_does_not_dominate(
    service,
):
    estimate = evaluate(
        service,
        [
            CEFRLevel.B1,
            CEFRLevel.B1,
            CEFRLevel.C2,
        ],
    )

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.B1


def test_low_outlier_does_not_dominate(
    service,
):
    estimate = evaluate(
        service,
        [
            CEFRLevel.B1,
            CEFRLevel.B1,
            CEFRLevel.A1,
        ],
    )

    assert service.get_conversation_level(
        estimate
    ) == CEFRLevel.B1


def test_conversation_level_ignores_chronological_order(
    service,
):
    first = evaluate(
        service,
        [
            CEFRLevel.A2,
            CEFRLevel.B1,
            CEFRLevel.B2,
        ],
    )

    second = evaluate(
        service,
        [
            CEFRLevel.B2,
            CEFRLevel.B1,
            CEFRLevel.A2,
        ],
    )

    assert service.get_conversation_level(
        first
    ) == service.get_conversation_level(
        second
    )


def test_cefr_estimate_not_modified(service):
    estimate = evaluate(
        service,
        [
            CEFRLevel.A2,
            CEFRLevel.B1,
        ],
    )

    original = estimate.model_dump()

    service.get_conversation_level(
        estimate
    )

    assert estimate.model_dump() == original


def test_adaptive_enabled_by_conversation_level():
    guidance = ConversationGuidance(
        generated_at="2026-01-01T00:00:00+00:00",
        learner_level=None,
        conversation_level=CEFRLevel.B1,
    )

    assert guidance.adaptive_enabled


def test_legacy_guidance_remains_valid():
    guidance = ConversationGuidance(
        generated_at="2026-01-01T00:00:00+00:00",
        learner_level=CEFRLevel.B1,
    )

    assert guidance.conversation_level is None
    assert guidance.adaptive_enabled


def test_prompt_distinguishes_levels():
    guidance = ConversationGuidance(
        generated_at="2026-01-01T00:00:00+00:00",
        learner_level=None,
        conversation_level=CEFRLevel.B1,
    )

    data = ConversationGuidanceService(
    ).get_prompt_data(guidance)

    assert data["learner_level"] is None
    assert data["level_status"] == "unknown"
    assert data["conversation_level"] == "B1"


def test_identical_levels_not_duplicated():
    guidance = ConversationGuidance(
        generated_at="2026-01-01T00:00:00+00:00",
        learner_level=CEFRLevel.B1,
        conversation_level=CEFRLevel.B1,
        level_is_provisional=True,
    )

    data = ConversationGuidanceService(
    ).get_prompt_data(guidance)

    assert data["learner_level"] == "B1"

    assert "conversation_level" not in data


def test_guidance_uses_conversation_level():
    plan = SimpleNamespace(
        learner_level=None,
        conversation_level=CEFRLevel.A2,
        level_is_provisional=False,
        warnings=[],
        conversation_topic_ids=[],
    )

    guidance = ConversationGuidanceService(
    ).build_guidance(plan)

    assert guidance.learner_level is None

    assert guidance.conversation_level == (
        CEFRLevel.A2
    )

    assert guidance.adaptive_enabled


def test_guidance_falls_back_to_learner_level():
    plan = SimpleNamespace(
        learner_level=CEFRLevel.B1,
        conversation_level=None,
        level_is_provisional=True,
        warnings=[],
        conversation_topic_ids=[],
    )

    guidance = ConversationGuidanceService(
    ).build_guidance(plan)

    assert guidance.conversation_level == (
        CEFRLevel.B1
    )


def test_learning_plan_keeps_levels_separate(
    service,
):
    estimate = evaluate(
        service,
        [
            CEFRLevel.A2,
            CEFRLevel.B1,
        ],
    )

    profile = SimpleNamespace(
        topics=[],
        warnings=[],
    )

    memory = SimpleNamespace(
        warnings=[],
    )

    trends = SimpleNamespace(
        warnings=[],
    )

    cefr = SimpleNamespace(
        overall=estimate,
        warnings=[],
    )

    plan = LearningPriorityService().build_plan(
        profile=profile,
        memory=memory,
        trends=trends,
        cefr=cefr,
    )

    assert plan.learner_level is None

    assert plan.conversation_level == (
        CEFRLevel.A2
    )

    assert not plan.level_is_provisional