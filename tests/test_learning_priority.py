from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.analysis import CEFRLevel
from backend.models.learner_profile import TopicProgress
from backend.models.learning_attempt import (
    LearningTopicStatistics,
)
from backend.models.learning_priority import (
    LearningAction,
    PriorityLevel,
)
from backend.models.learning_trend import TrendDirection
from backend.services.learning_priority import (
    LearningPriorityService,
)


@pytest.fixture
def service():
    return LearningPriorityService()


def make_topic(
    topic_id="modal_verbs",
    correct=0,
    incorrect=0,
    sessions=0,
    error_sessions=0,
    recent_correct=None,
    recent_incorrect=None,
    mismatches=0,
    suggestions=0,
):
    lifetime = LearningTopicStatistics(
        topic_id=topic_id,
        topic_name=topic_id,
        correct_uses=correct,
        incorrect_uses=incorrect,
        suggestions=suggestions,
    )

    recent = lifetime.model_copy(
        update={
            "correct_uses": (
                correct
                if recent_correct is None
                else recent_correct
            ),
            "incorrect_uses": (
                incorrect
                if recent_incorrect is None
                else recent_incorrect
            ),
        }
    )

    return TopicProgress(
        topic_id=topic_id,
        topic_name=topic_id,
        lifetime=lifetime,
        recent=recent,
        observed_sessions=sessions,
        confirmed_sessions=(
            sessions if correct + incorrect else 0
        ),
        error_sessions=error_sessions,
        recent_observed_sessions=min(sessions, 5),
        assessment_mismatch_sessions=mismatches,
    )


def make_occurrence(
    session_id,
    original="Ho dovuto fare",
    corrected="Sono dovuto andare",
):
    return SimpleNamespace(
        session_id=session_id,
        original=original,
        corrected=corrected,
        natural_alternative=None,
        explanation_tr="Test explanation",
    )


def make_history(*session_ids):
    return SimpleNamespace(
        occurrences=[
            make_occurrence(session_id)
            for session_id in session_ids
        ],
    )


def make_trend(
    *session_ids,
    direction=TrendDirection.INSUFFICIENT_EVIDENCE,
):
    return SimpleNamespace(
        direction=direction,
        observations=[
            SimpleNamespace(session_id=session_id)
            for session_id in session_ids
        ],
    )


def make_inputs(
    topics,
    histories=None,
    trends=None,
    level=None,
    provisional=None,
):
    histories = histories or {}
    trends = trends or {}

    profile = SimpleNamespace(
        topics=topics,
        warnings=[],
    )

    memory = Mock()
    memory.get_topic.side_effect = histories.get
    memory.warnings = []

    trend_report = Mock()
    trend_report.get_topic.side_effect = trends.get
    trend_report.warnings = []

    cefr = SimpleNamespace(
        overall=SimpleNamespace(
            estimated_level=level,
            provisional_level=provisional,
        ),
        warnings=[],
    )

    return profile, memory, trend_report, cefr


def test_unobserved_topic_excluded(service):
    topic = make_topic()

    assert service.evaluate_topic(topic) is None


def test_correct_only_topic_excluded(service):
    topic = make_topic(
        correct=10,
        sessions=3,
    )

    assert service.evaluate_topic(topic) is None


def test_suggestions_do_not_create_priority(service):
    topic = make_topic(
        suggestions=10,
        sessions=3,
    )

    assert service.evaluate_topic(topic) is None


def test_single_error_creates_practice(service):
    topic = make_topic(
        incorrect=1,
        sessions=1,
        error_sessions=1,
    )

    result = service.evaluate_topic(topic)

    assert result.action == LearningAction.PRACTICE
    assert result.priority == PriorityLevel.MEDIUM


def test_repeated_errors_same_session_not_lesson(
    service,
):
    topic = make_topic(
        incorrect=5,
        sessions=1,
        error_sessions=1,
    )

    result = service.evaluate_topic(
        topic,
        history=make_history("s1", "s1", "s1"),
        trend=make_trend("s1"),
    )

    assert result.action == LearningAction.PRACTICE
    assert result.recent_error_sessions == 1


def test_recurring_errors_create_lesson(service):
    topic = make_topic(
        incorrect=4,
        sessions=2,
        error_sessions=2,
    )

    result = service.evaluate_topic(
        topic,
        history=make_history("s1", "s2"),
        trend=make_trend("s1", "s2"),
    )

    assert result.action == LearningAction.LESSON
    assert result.priority == PriorityLevel.HIGH
    assert result.recent_error_sessions == 2


def test_historical_errors_not_recent(service):
    topic = make_topic(
        correct=10,
        incorrect=5,
        sessions=10,
        error_sessions=3,
        recent_correct=10,
        recent_incorrect=0,
    )

    assert service.evaluate_topic(topic) is None


def test_old_error_sessions_not_counted(service):
    topic = make_topic(
        correct=3,
        incorrect=5,
        sessions=8,
        error_sessions=3,
        recent_correct=3,
        recent_incorrect=1,
    )

    result = service.evaluate_topic(
        topic,
        history=make_history("s1", "s2", "s8"),
        trend=make_trend(
            "s1", "s2", "s3", "s4",
            "s5", "s6", "s7", "s8",
        ),
    )

    assert result.recent_error_sessions == 1
    assert result.action == LearningAction.PRACTICE


def test_strong_recent_performance_review(service):
    topic = make_topic(
        correct=18,
        incorrect=2,
        sessions=5,
        error_sessions=2,
    )

    result = service.evaluate_topic(
        topic,
        history=make_history("s1", "s2"),
        trend=make_trend("s1", "s2"),
    )

    assert result.action == LearningAction.REVIEW
    assert result.priority == PriorityLevel.LOW


def test_declining_topic_high_priority(service):
    topic = make_topic(
        correct=5,
        incorrect=5,
        sessions=4,
        error_sessions=1,
    )

    result = service.evaluate_topic(
        topic,
        trend=make_trend(
            "s1",
            direction=TrendDirection.DECLINING,
        ),
    )

    assert result.priority == PriorityLevel.HIGH
    assert result.action == LearningAction.PRACTICE


def test_needs_practice_high_priority(service):
    topic = make_topic(
        correct=3,
        incorrect=7,
        sessions=3,
        error_sessions=1,
    )

    result = service.evaluate_topic(topic)

    assert result.priority == PriorityLevel.HIGH


def test_improvement_reason(service):
    topic = make_topic(
        correct=7,
        incorrect=3,
        sessions=4,
        error_sessions=1,
    )

    result = service.evaluate_topic(
        topic,
        trend=make_trend(
            "s1",
            direction=TrendDirection.IMPROVING,
        ),
    )

    assert any(
        "gelişim" in reason
        for reason in result.reasons_tr
    )


def test_examples_preserved(service):
    topic = make_topic(
        incorrect=1,
        sessions=1,
        error_sessions=1,
    )

    result = service.evaluate_topic(
        topic,
        history=make_history("s1"),
        trend=make_trend("s1"),
    )

    assert len(result.examples) == 1

    assert result.examples[0].session_id == "s1"


def test_duplicate_examples_removed(service):
    examples = service.get_examples(
        make_history("s1", "s2", "s3"),
        {"s1", "s2", "s3"},
    )

    assert len(examples) == 1


def test_examples_limited(service):
    history = SimpleNamespace(
        occurrences=[
            make_occurrence(
                f"s{i}",
                original=f"Wrong {i}",
                corrected=f"Correct {i}",
            )
            for i in range(5)
        ],
    )

    examples = service.get_examples(
        history,
        {f"s{i}" for i in range(5)},
    )

    assert len(examples) == 3


def test_mismatch_flag_preserved(service):
    topic = make_topic(
        incorrect=1,
        sessions=1,
        mismatches=1,
    )

    result = service.evaluate_topic(topic)

    assert result.assessment_mismatch


def test_priority_sorting(service):
    high = service.evaluate_topic(
        make_topic(
            topic_id="high",
            incorrect=10,
            sessions=3,
        )
    )

    medium = service.evaluate_topic(
        make_topic(
            topic_id="medium",
            incorrect=1,
            sessions=1,
        )
    )

    low = service.evaluate_topic(
        make_topic(
            topic_id="low",
            correct=19,
            incorrect=1,
            sessions=4,
        )
    )

    results = service.sort_priorities(
        [low, medium, high]
    )

    assert [
        item.topic_id
        for item in results
    ] == ["high", "medium", "low"]


def test_empty_plan(service):
    plan = service.build_plan(
        *make_inputs([])
    )

    assert not plan.priorities
    assert not plan.conversation_topic_ids
    assert not plan.lesson_topic_ids


def test_priority_limits(service):
    topics = [
        make_topic(
            topic_id=f"topic_{i}",
            incorrect=1,
            sessions=1,
        )
        for i in range(10)
    ]

    plan = service.build_plan(
        *make_inputs(topics)
    )

    assert len(plan.priorities) == 5
    assert len(plan.conversation_topic_ids) == 3


def test_provisional_level_preserved(service):
    plan = service.build_plan(
        *make_inputs(
            [],
            provisional=CEFRLevel.B1,
        )
    )

    assert plan.learner_level == CEFRLevel.B1
    assert plan.level_is_provisional


def test_consistent_level_preserved(service):
    plan = service.build_plan(
        *make_inputs(
            [],
            level=CEFRLevel.B2,
        )
    )

    assert plan.learner_level == CEFRLevel.B2
    assert not plan.level_is_provisional


def test_unknown_level_allowed(service):
    plan = service.build_plan(
        *make_inputs(
            [make_topic(incorrect=1, sessions=1)]
        )
    )

    assert plan.learner_level is None
    assert len(plan.priorities) == 1


def test_lesson_topics(service):
    topic = make_topic(
        incorrect=2,
        sessions=2,
        error_sessions=2,
    )

    plan = service.build_plan(
        *make_inputs(
            [topic],
            histories={
                topic.topic_id: make_history("s1", "s2"),
            },
            trends={
                topic.topic_id: make_trend("s1", "s2"),
            },
        )
    )

    assert plan.lesson_topic_ids == [
        topic.topic_id
    ]


def test_warnings_combined(service):
    profile, memory, trends, cefr = make_inputs([])

    profile.warnings = ["Warning A"]
    memory.warnings = ["Warning A", "Warning B"]
    trends.warnings = ["Warning C"]
    cefr.warnings = ["Warning C"]

    plan = service.build_plan(
        profile,
        memory,
        trends,
        cefr,
    )

    assert plan.warnings == [
        "Warning A",
        "Warning B",
        "Warning C",
    ]


def test_summary(service):
    plan = service.build_plan(
        *make_inputs(
            [make_topic(incorrect=1, sessions=1)],
            provisional=CEFRLevel.B1,
        )
    )

    summary = service.get_summary(plan)

    assert summary["learner_level"] == "B1"
    assert summary["priority_count"] == 1
    assert summary["level_is_provisional"]