import json

from unittest.mock import Mock

import pytest

from backend.models.analysis import CEFRLevel
from backend.models.learning_priority import (
    LearningAction,
    LearningPlan,
    PracticeExample,
    PriorityItem,
    PriorityLevel,
)
from backend.models.learning_trend import TrendDirection
from backend.models.topic_mastery import MasteryStatus
from backend.services.conversation_guidance import (
    ConversationGuidanceService,
)


@pytest.fixture
def service():
    return ConversationGuidanceService()


def make_example(
    original="più meglio",
    corrected="meglio",
    natural="un po' meglio",
):
    return PracticeExample(
        original=original,
        corrected=corrected,
        natural_alternative=natural,
        explanation_tr="Test açıklaması",
        session_id="session-1",
    )


def make_priority(
    topic_id="comparatives_superlatives",
    action=LearningAction.PRACTICE,
    examples=None,
):
    return PriorityItem(
        topic_id=topic_id,
        topic_name="Comparativi",
        priority=PriorityLevel.MEDIUM,
        action=action,
        mastery_status=(
            MasteryStatus.INSUFFICIENT_EVIDENCE
        ),
        trend=TrendDirection.INSUFFICIENT_EVIDENCE,
        lifetime_errors=1,
        recent_errors=1,
        error_sessions=1,
        recent_error_sessions=1,
        recent_accuracy=0,
        examples=(
            [make_example()]
            if examples is None
            else examples
        ),
    )


def make_plan(
    priorities=None,
    target_ids=None,
    level=None,
    provisional=False,
    warnings=None,
):
    priorities = (
        [] if priorities is None
        else priorities
    )

    return LearningPlan(
        generated_at="2026-12-26T12:00:00+00:00",
        learner_level=level,
        level_is_provisional=provisional,
        priorities=priorities,
        conversation_topic_ids=(
            [item.topic_id for item in priorities][:3]
            if target_ids is None
            else target_ids
        ),
        warnings=(
            [] if warnings is None
            else warnings
        ),
    )


def test_empty_guidance(service):
    guidance = service.build_guidance(
        make_plan()
    )

    assert not guidance.adaptive_enabled
    assert guidance.learner_level is None
    assert guidance.targets == []


def test_level_only_guidance(service):
    guidance = service.build_guidance(
        make_plan(level=CEFRLevel.B1)
    )

    assert guidance.adaptive_enabled
    assert guidance.learner_level == CEFRLevel.B1
    assert not guidance.targets


def test_provisional_level_preserved(service):
    guidance = service.build_guidance(
        make_plan(
            level=CEFRLevel.B1,
            provisional=True,
        )
    )

    assert guidance.level_is_provisional


def test_target_without_level(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[make_priority()],
        )
    )

    assert guidance.adaptive_enabled
    assert guidance.learner_level is None
    assert len(guidance.targets) == 1


def test_selected_targets_preserved(service):
    priorities = [
        make_priority("topic_1"),
        make_priority("topic_2"),
        make_priority("topic_3"),
        make_priority("topic_4"),
    ]

    guidance = service.build_guidance(
        make_plan(
            priorities=priorities,
            target_ids=[
                "topic_3",
                "topic_1",
            ],
        )
    )

    assert guidance.target_topic_ids == [
        "topic_3",
        "topic_1",
    ]


def test_target_limit(service):
    priorities = [
        make_priority(f"topic_{i}")
        for i in range(5)
    ]

    guidance = service.build_guidance(
        make_plan(priorities=priorities)
    )

    assert len(guidance.targets) == 3


def test_duplicate_targets_ignored(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[make_priority("topic_1")],
            target_ids=[
                "topic_1",
                "topic_1",
            ],
        )
    )

    assert len(guidance.targets) == 1


def test_missing_target_warning(service):
    guidance = service.build_guidance(
        make_plan(
            target_ids=["unknown_topic"],
        )
    )

    assert not guidance.targets

    assert len(guidance.warnings) == 1


def test_one_example_per_target(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[
                make_priority(
                    examples=[
                        make_example(),
                        make_example(
                            original="più peggio",
                            corrected="peggio",
                        ),
                    ]
                )
            ]
        )
    )

    example = guidance.targets[0].example

    assert example.original == "più meglio"
    assert example.corrected == "meglio"


def test_long_example_excluded(service):
    priority = make_priority(
        examples=[
            make_example(
                original="a" * 200,
            ),
            make_example(),
        ],
    )

    example = service.get_example(priority)

    assert example.original == "più meglio"


def test_empty_example_excluded(service):
    priority = make_priority(
        examples=[
            make_example(original=" "),
        ],
    )

    assert service.get_example(priority) is None


def test_missing_example_allowed(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[
                make_priority(examples=[]),
            ]
        )
    )

    assert len(guidance.targets) == 1
    assert guidance.targets[0].example is None


@pytest.mark.parametrize(
    "action",
    [
        LearningAction.PRACTICE,
        LearningAction.LESSON,
        LearningAction.REVIEW,
    ],
)
def test_action_preserved(service, action):
    guidance = service.build_guidance(
        make_plan(
            priorities=[
                make_priority(action=action),
            ]
        )
    )

    assert guidance.targets[0].action == action


def test_unknown_level_prompt_data(service):
    guidance = service.build_guidance(
        make_plan()
    )

    data = service.get_prompt_data(guidance)

    assert data["learner_level"] is None
    assert data["level_status"] == "unknown"


def test_provisional_level_prompt_data(service):
    guidance = service.build_guidance(
        make_plan(
            level=CEFRLevel.B1,
            provisional=True,
        )
    )

    data = service.get_prompt_data(guidance)

    assert data["learner_level"] == "B1"
    assert data["level_status"] == "provisional"


def test_consistent_level_prompt_data(service):
    guidance = service.build_guidance(
        make_plan(level=CEFRLevel.B2)
    )

    data = service.get_prompt_data(guidance)

    assert data["level_status"] == "consistent_estimate"


def test_base_prompt_preserved(service):
    guidance = service.build_guidance(
        make_plan()
    )

    instruction = service.build_instruction(
        "You are an Italian tutor.",
        guidance,
    )

    assert instruction.startswith(
        "You are an Italian tutor."
    )

    assert "ADAPTIVE CONVERSATION GUIDANCE" in (
        instruction
    )


def test_prompt_data_is_valid_json(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[make_priority()],
            level=CEFRLevel.B1,
        )
    )

    instruction = service.build_instruction(
        "Base prompt",
        guidance,
    )

    raw_data = instruction.split(
        "LEARNER PROFILE DATA (JSON):\n",
        1,
    )[1]

    data = json.loads(raw_data)

    assert data["learner_level"] == "B1"
    assert len(data["learning_targets"]) == 1


def test_private_metadata_not_in_prompt(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[make_priority()],
            warnings=["Internal warning"],
        )
    )

    instruction = service.build_instruction(
        "Base prompt",
        guidance,
    )

    assert "session-1" not in instruction
    assert "Test açıklaması" not in instruction
    assert "Internal warning" not in instruction


def test_adaptation_without_profile(service):
    guidance = service.build_guidance(
        make_plan()
    )

    instruction = service.build_instruction(
        "Base prompt",
        guidance,
    )

    assert "If the level is unknown" in instruction

    assert "gradually increase" in instruction


def test_natural_conversation_rules(service):
    instruction = service.build_instruction(
        "Base prompt",
        service.build_guidance(make_plan()),
    )

    assert "one clear follow-up question" in instruction

    assert "Do not interrupt the learner" in instruction

    assert "Do not force every target" in instruction


def test_default_plan_loading():
    priorities = Mock()

    priorities.build_plan.return_value = make_plan(
        level=CEFRLevel.B1,
    )

    service = ConversationGuidanceService(
        priorities=priorities,
    )

    guidance = service.build_guidance()

    priorities.build_plan.assert_called_once()

    assert guidance.learner_level == CEFRLevel.B1


def test_summary(service):
    guidance = service.build_guidance(
        make_plan(
            priorities=[make_priority()],
            level=CEFRLevel.B1,
            provisional=True,
        )
    )

    summary = service.get_summary(guidance)

    assert summary["adaptive_enabled"]
    assert summary["target_count"] == 1
    assert summary["learner_level"] == "B1"