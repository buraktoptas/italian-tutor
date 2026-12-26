from types import SimpleNamespace

import pytest

from backend.models.learning_priority import (
    LearningAction,
    PriorityLevel,
)
from backend.models.target_tracking import (
    TargetStatus,
)
from backend.services.learning_priority import (
    LearningPriorityService,
)


@pytest.fixture
def service():
    return LearningPriorityService()


def make_priority(
    topic_id,
    priority=PriorityLevel.MEDIUM,
    action=LearningAction.PRACTICE,
    recent_errors=1,
    recent_error_sessions=1,
    recent_accuracy=0,
):
    return SimpleNamespace(
        topic_id=topic_id,
        priority=priority,
        action=action,
        recent_errors=recent_errors,
        recent_error_sessions=(
            recent_error_sessions
        ),
        recent_accuracy=recent_accuracy,
    )


def make_session(
    topic_ids,
    status=TargetStatus.CORRECT_ONLY,
):
    return SimpleNamespace(
        targets=[
            SimpleNamespace(
                topic_id=topic_id,
                status=status,
            )
            for topic_id in topic_ids
        ],
    )


def make_history(*sessions):
    return SimpleNamespace(
        sessions=list(sessions),
        warnings=[],
    )


@pytest.fixture
def priorities():
    return [
        make_priority(topic_id)
        for topic_id in [
            "topic_a",
            "topic_b",
            "topic_c",
            "topic_d",
            "topic_e",
            "topic_f",
        ]
    ]


def test_empty_priorities(service):
    assert service.select_conversation_topics(
        []
    ) == []


def test_without_history(
    service,
    priorities,
):
    result = service.select_conversation_topics(
        priorities
    )

    assert result == [
        "topic_a",
        "topic_b",
        "topic_c",
    ]


def test_empty_history(
    service,
    priorities,
):
    result = service.select_conversation_topics(
        priorities,
        target_history=make_history(),
    )

    assert result == [
        "topic_a",
        "topic_b",
        "topic_c",
    ]


def test_new_topics_prioritized(
    service,
    priorities,
):
    history = make_history(
        make_session([
            "topic_a",
            "topic_b",
            "topic_c",
        ]),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_d",
        "topic_e",
        "topic_f",
    ]


def test_oldest_selected_topics_first(
    service,
    priorities,
):
    history = make_history(
        make_session([
            "topic_a",
            "topic_b",
            "topic_c",
        ]),
        make_session([
            "topic_d",
            "topic_e",
            "topic_f",
        ]),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_a",
        "topic_b",
        "topic_c",
    ]


@pytest.mark.parametrize(
    "status",
    [
        TargetStatus.NOT_OBSERVED,
        TargetStatus.UNCONFIRMED,
    ],
)
def test_retry_unobserved_target(
    service,
    priorities,
    status,
):
    history = make_history(
        make_session(
            [
                "topic_a",
                "topic_b",
                "topic_c",
            ],
            status=status,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_a",
        "topic_d",
        "topic_e",
    ]


def test_maximum_one_retry(
    service,
    priorities,
):
    history = make_history(
        make_session(
            [
                "topic_a",
                "topic_b",
                "topic_c",
            ],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert len(
        set(result) & {
            "topic_a",
            "topic_b",
            "topic_c",
        }
    ) == 1


def test_consecutive_targets_not_retried(
    service,
    priorities,
):
    history = make_history(
        make_session([
            "topic_a",
            "topic_b",
            "topic_c",
        ]),
        make_session(
            [
                "topic_a",
                "topic_b",
                "topic_c",
            ],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_d",
        "topic_e",
        "topic_f",
    ]


def test_pending_analysis_not_retried(
    service,
    priorities,
):
    history = make_history(
        make_session(
            [
                "topic_a",
                "topic_b",
                "topic_c",
            ],
            status=TargetStatus.NOT_ANALYZED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_d",
        "topic_e",
        "topic_f",
    ]


def test_high_priority_preserved(service):
    priorities = [
        make_priority(
            "high_topic",
            priority=PriorityLevel.HIGH,
        ),
        make_priority("medium_a"),
        make_priority("medium_b"),
        make_priority("medium_c"),
    ]

    history = make_history(
        make_session(["high_topic"]),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result[0] == "high_topic"


def test_medium_retry_does_not_override_high(
    service,
):
    priorities = [
        make_priority(
            "high_a",
            priority=PriorityLevel.HIGH,
        ),
        make_priority(
            "high_b",
            priority=PriorityLevel.HIGH,
        ),
        make_priority(
            "high_c",
            priority=PriorityLevel.HIGH,
        ),
        make_priority("medium_a"),
    ]

    history = make_history(
        make_session(
            ["medium_a"],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "high_a",
        "high_b",
        "high_c",
    ]


def test_review_targets_not_automatically_retried(
    service,
):
    priorities = [
        make_priority(
            "review_a",
            priority=PriorityLevel.LOW,
            action=LearningAction.REVIEW,
        ),
        make_priority(
            "review_b",
            priority=PriorityLevel.LOW,
            action=LearningAction.REVIEW,
        ),
        make_priority(
            "review_c",
            priority=PriorityLevel.LOW,
            action=LearningAction.REVIEW,
        ),
        make_priority(
            "review_d",
            priority=PriorityLevel.LOW,
            action=LearningAction.REVIEW,
        ),
    ]

    history = make_history(
        make_session(
            ["review_a"],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "review_b",
        "review_c",
        "review_d",
    ]


def test_fewer_than_three_candidates(
    service,
):
    priorities = [
        make_priority("topic_a"),
        make_priority("topic_b"),
    ]

    assert service.select_conversation_topics(
        priorities
    ) == [
        "topic_a",
        "topic_b",
    ]


def test_small_candidate_pool_remains_usable(
    service,
):
    priorities = [
        make_priority("topic_a"),
        make_priority("topic_b"),
    ]

    history = make_history(
        make_session([
            "topic_a",
            "topic_b",
        ]),
        make_session(
            [
                "topic_a",
                "topic_b",
            ],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert set(result) == {
        "topic_a",
        "topic_b",
    }


def test_target_ids_are_unique(
    service,
    priorities,
):
    history = make_history(
        make_session(
            ["topic_a"],
            status=TargetStatus.NOT_OBSERVED,
        ),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert len(result) == len(set(result))


def test_equal_history_preserves_error_priority(
    service,
):
    priorities = [
        make_priority(
            "topic_a",
            recent_errors=1,
        ),
        make_priority(
            "topic_b",
            recent_errors=5,
        ),
        make_priority(
            "topic_c",
            recent_errors=3,
        ),
    ]

    history = make_history(
        make_session(["unrelated_topic"]),
    )

    result = service.select_conversation_topics(
        priorities,
        target_history=history,
    )

    assert result == [
        "topic_b",
        "topic_c",
        "topic_a",
    ]


def test_plan_contains_rotated_targets(
    service,
    priorities,
):
    selected = [
        "topic_d",
        "topic_e",
        "topic_f",
    ]

    result = service.select_plan_priorities(
        priorities,
        selected,
    )

    result_ids = {
        item.topic_id
        for item in result
    }

    assert set(selected).issubset(result_ids)


def test_plan_priority_limit(
    service,
    priorities,
):
    result = service.select_plan_priorities(
        priorities,
        ["topic_d", "topic_e", "topic_f"],
    )

    assert len(result) == 5


def test_plan_preserves_priority_order(
    service,
    priorities,
):
    result = service.select_plan_priorities(
        priorities,
        ["topic_d", "topic_e", "topic_f"],
    )

    assert [
        item.topic_id
        for item in result
    ] == [
        "topic_a",
        "topic_b",
        "topic_d",
        "topic_e",
        "topic_f",
    ]


def test_plan_without_rotation(
    service,
    priorities,
):
    result = service.select_plan_priorities(
        priorities,
        [
            "topic_a",
            "topic_b",
            "topic_c",
        ],
    )

    assert [
        item.topic_id
        for item in result
    ] == [
        "topic_a",
        "topic_b",
        "topic_c",
        "topic_d",
        "topic_e",
    ]