from types import SimpleNamespace

import pytest

from backend.models.learning_attempt import (
    LearningTopicStatistics,
)
from backend.models.learner_profile import TopicProgress
from backend.models.topic_mastery import MasteryStatus
from backend.services.topic_mastery import (
    TopicMasteryService,
)


@pytest.fixture
def service():
    return TopicMasteryService()


def make_topic(
    correct=0,
    incorrect=0,
    uncertain=0,
    sessions=0,
    error_sessions=0,
    recent_correct=None,
    recent_incorrect=None,
    mismatches=0,
    self_corrections=0,
    assisted_corrections=0,
    suggestions=0,
    unverified=0,
):
    lifetime = LearningTopicStatistics(
        topic_id="test_topic",
        topic_name="Test topic",
        correct_uses=correct,
        incorrect_uses=incorrect,
        uncertain_uses=uncertain,
        suggestions=suggestions,
        unverified_uses=unverified,
        self_corrections=self_corrections,
        assisted_corrections=assisted_corrections,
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
        topic_id="test_topic",
        topic_name="Test topic",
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


def test_not_observed(service):
    topic = make_topic()

    assert service.classify(topic) == (
        MasteryStatus.NOT_OBSERVED
    )


def test_uncertain_only(service):
    topic = make_topic(
        uncertain=5,
        sessions=2,
    )

    assert service.classify(topic) == (
        MasteryStatus.UNCONFIRMED
    )


def test_suggestions_do_not_establish_mastery(service):
    topic = make_topic(
        suggestions=10,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.UNCONFIRMED
    )


def test_unverified_uses_do_not_establish_mastery(service):
    topic = make_topic(
        unverified=10,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.UNCONFIRMED
    )


def test_single_correct_use(service):
    topic = make_topic(
        correct=1,
        sessions=1,
    )

    assert service.classify(topic) == (
        MasteryStatus.INSUFFICIENT_EVIDENCE
    )


def test_many_uses_in_single_session(service):
    topic = make_topic(
        correct=20,
        sessions=1,
    )

    assert service.classify(topic) == (
        MasteryStatus.INSUFFICIENT_EVIDENCE
    )


def test_insufficient_recent_evidence(service):
    topic = make_topic(
        correct=20,
        incorrect=5,
        sessions=8,
        recent_correct=3,
        recent_incorrect=1,
    )

    assert service.classify(topic) == (
        MasteryStatus.INSUFFICIENT_EVIDENCE
    )


def test_minimum_evidence(service):
    topic = make_topic(
        correct=6,
        incorrect=2,
        sessions=3,
    )

    assert service.has_sufficient_evidence(topic)


def test_needs_practice(service):
    topic = make_topic(
        correct=3,
        incorrect=7,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.NEEDS_PRACTICE
    )


def test_developing(service):
    topic = make_topic(
        correct=7,
        incorrect=3,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.DEVELOPING
    )


def test_strong(service):
    topic = make_topic(
        correct=9,
        incorrect=1,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.STRONG
    )


def test_practice_threshold_boundary(service):
    topic = make_topic(
        correct=6,
        incorrect=4,
        sessions=3,
    )

    assert service.classify(topic) == (
        MasteryStatus.DEVELOPING
    )


def test_strong_threshold_boundary(service):
    topic = make_topic(
        correct=17,
        incorrect=3,
        sessions=4,
    )

    assert service.classify(topic) == (
        MasteryStatus.STRONG
    )


def test_assessment_mismatch_prevents_strong(service):
    topic = make_topic(
        correct=10,
        sessions=4,
        mismatches=1,
    )

    result = service.evaluate_topic(topic)

    assert result.status == MasteryStatus.DEVELOPING
    assert result.assessment_mismatch


def test_recurring_errors_with_insufficient_evidence(service):
    topic = make_topic(
        incorrect=2,
        sessions=2,
        error_sessions=2,
    )

    result = service.evaluate_topic(topic)

    assert result.recurring_errors
    assert not result.sufficient_evidence

    assert result.status == (
        MasteryStatus.INSUFFICIENT_EVIDENCE
    )


def test_recent_improvement(service):
    topic = make_topic(
        correct=15,
        incorrect=15,
        sessions=10,
        recent_correct=9,
        recent_incorrect=1,
    )

    result = service.evaluate_topic(topic)

    assert result.lifetime_accuracy == 50
    assert result.recent_accuracy == 90
    assert result.status == MasteryStatus.STRONG


def test_recent_decline(service):
    topic = make_topic(
        correct=45,
        incorrect=5,
        sessions=10,
        recent_correct=4,
        recent_incorrect=5,
    )

    result = service.evaluate_topic(topic)

    assert result.lifetime_accuracy == 90

    assert result.status == (
        MasteryStatus.NEEDS_PRACTICE
    )


def test_correction_statistics_preserved(service):
    topic = make_topic(
        correct=6,
        incorrect=4,
        sessions=4,
        self_corrections=2,
        assisted_corrections=1,
    )

    result = service.evaluate_topic(topic)

    assert result.self_corrections == 2
    assert result.assisted_corrections == 1
    assert result.self_correction_rate == 50


def test_no_accuracy_without_confirmed_uses(service):
    topic = make_topic(
        uncertain=5,
        sessions=3,
    )

    result = service.evaluate_topic(topic)

    assert result.lifetime_accuracy is None
    assert result.recent_accuracy is None


def test_evaluate_profile(service):
    profile = SimpleNamespace(
        topics=[
            make_topic(),
            make_topic(
                correct=9,
                incorrect=1,
                sessions=3,
            ),
        ]
    )

    results = service.evaluate_profile(profile)

    assert len(results) == 2

    assert results[0].status == (
        MasteryStatus.NOT_OBSERVED
    )

    assert results[1].status == (
        MasteryStatus.STRONG
    )


def test_summary(service):
    profile = SimpleNamespace(
        topics=[
            make_topic(),
            make_topic(
                correct=9,
                incorrect=1,
                sessions=3,
            ),
            make_topic(
                incorrect=5,
                sessions=3,
                error_sessions=3,
            ),
        ]
    )

    summary = service.get_summary(profile)

    assert summary["total_topics"] == 3
    assert summary["by_status"]["not_observed"] == 1
    assert summary["by_status"]["strong"] == 1

    assert (
        summary["by_status"]["insufficient_evidence"]
        == 1
    )

    assert summary["recurring_error_topics"] == 1

    assert summary["sufficient_evidence_topics"] == 1


def test_empty_summary(service):
    profile = SimpleNamespace(topics=[])

    summary = service.get_summary(profile)

    assert summary["total_topics"] == 0
    assert sum(summary["by_status"].values()) == 0