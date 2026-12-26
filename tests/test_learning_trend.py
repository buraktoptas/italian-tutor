from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.learning_attempt import (
    LearningTopicStatistics,
)
from backend.models.learning_trend import (
    LearningTrendReport,
    SessionTopicObservation,
    TrendDirection,
)
from backend.services.learning_trend import (
    LearningTrendService,
)


@pytest.fixture
def service():
    return LearningTrendService()


def make_observation(
    number,
    correct=0,
    incorrect=0,
):
    return SessionTopicObservation(
        session_id=f"session-{number}",
        started_at=(
            f"2026-12-{number:02d}T10:00:00+00:00"
        ),
        correct_uses=correct,
        incorrect_uses=incorrect,
    )


def evaluate(
    service,
    observations,
    mismatch=False,
):
    return service.evaluate_topic(
        "modal_verbs",
        "Verbi modali",
        observations,
        assessment_mismatch=mismatch,
    )


def test_not_observed(service):
    result = evaluate(service, [])

    assert result.direction == (
        TrendDirection.NOT_OBSERVED
    )

    assert result.accuracy_change is None


def test_single_session(service):
    result = evaluate(
        service,
        [make_observation(1, correct=10)],
    )

    assert result.direction == (
        TrendDirection.INSUFFICIENT_EVIDENCE
    )


def test_three_sessions_insufficient(service):
    observations = [
        make_observation(i, correct=5)
        for i in range(1, 4)
    ]

    result = evaluate(service, observations)

    assert not result.sufficient_evidence


def test_four_sessions_sufficient(service):
    observations = [
        make_observation(i, correct=2)
        for i in range(1, 5)
    ]

    result = evaluate(service, observations)

    assert result.sufficient_evidence

    assert result.direction == (
        TrendDirection.STABLE
    )

    assert result.previous_period.sessions == 2
    assert result.recent_period.sessions == 2


def test_insufficient_confirmed_uses(service):
    observations = [
        make_observation(i, correct=1)
        for i in range(1, 5)
    ]

    result = evaluate(service, observations)

    assert not result.sufficient_evidence


def test_improving(service):
    result = evaluate(
        service,
        [
            make_observation(1, 1, 3),
            make_observation(2, 1, 3),
            make_observation(3, 3, 1),
            make_observation(4, 3, 1),
        ],
    )

    assert result.direction == TrendDirection.IMPROVING

    assert result.previous_period.accuracy == 25
    assert result.recent_period.accuracy == 75
    assert result.accuracy_change == 50


def test_declining(service):
    result = evaluate(
        service,
        [
            make_observation(1, 3, 1),
            make_observation(2, 3, 1),
            make_observation(3, 1, 3),
            make_observation(4, 1, 3),
        ],
    )

    assert result.direction == TrendDirection.DECLINING

    assert result.accuracy_change == -50


def test_stable(service):
    result = evaluate(
        service,
        [
            make_observation(1, 3, 1),
            make_observation(2, 3, 1),
            make_observation(3, 3, 1),
            make_observation(4, 3, 1),
        ],
    )

    assert result.direction == TrendDirection.STABLE
    assert result.accuracy_change == 0


@pytest.mark.parametrize(
    "change, expected",
    [
        (15, TrendDirection.IMPROVING),
        (14.99, TrendDirection.STABLE),
        (0, TrendDirection.STABLE),
        (-14.99, TrendDirection.STABLE),
        (-15, TrendDirection.DECLINING),
    ],
)
def test_trend_thresholds(
    service,
    change,
    expected,
):
    assert service.classify(change) == expected


def test_weighted_accuracy(service):
    period = service.build_period(
        [
            make_observation(1, 1, 0),
            make_observation(2, 2, 8),
        ]
    )

    assert period.correct_uses == 3
    assert period.incorrect_uses == 8

    assert period.accuracy == 27.27


def test_non_overlapping_periods(service):
    observations = [
        make_observation(i, 2, 1)
        for i in range(1, 7)
    ]

    result = evaluate(service, observations)

    previous = set(
        result.previous_period.session_ids
    )

    recent = set(
        result.recent_period.session_ids
    )

    assert not previous.intersection(recent)

    assert len(previous) == 3
    assert len(recent) == 3


def test_uses_latest_six_observations(service):
    observations = [
        make_observation(i, 3, 1)
        for i in range(1, 9)
    ]

    result = evaluate(service, observations)

    assert result.previous_period.session_ids == [
        "session-3",
        "session-4",
        "session-5",
    ]

    assert result.recent_period.session_ids == [
        "session-6",
        "session-7",
        "session-8",
    ]

    assert len(result.observations) == 8


def test_five_sessions_use_equal_windows(service):
    observations = [
        make_observation(i, 3, 1)
        for i in range(1, 6)
    ]

    result = evaluate(service, observations)

    assert result.previous_period.session_ids == [
        "session-2",
        "session-3",
    ]

    assert result.recent_period.session_ids == [
        "session-4",
        "session-5",
    ]


def test_empty_observations_excluded(service):
    result = evaluate(
        service,
        [
            make_observation(1),
            make_observation(2, 5, 1),
        ],
    )

    assert len(result.observations) == 1

    assert result.direction == (
        TrendDirection.INSUFFICIENT_EVIDENCE
    )


def test_chronological_order(service):
    result = evaluate(
        service,
        [
            make_observation(4, 3, 1),
            make_observation(1, 1, 3),
            make_observation(3, 3, 1),
            make_observation(2, 1, 3),
        ],
    )

    assert result.direction == (
        TrendDirection.IMPROVING
    )

    assert result.previous_period.session_ids == [
        "session-1",
        "session-2",
    ]


def test_mismatch_flag_preserved(service):
    result = evaluate(
        service,
        [
            make_observation(i, 3, 1)
            for i in range(1, 5)
        ],
        mismatch=True,
    )

    assert result.assessment_mismatch
    assert "ihtiyatla" in result.explanation_tr


def make_profile(*sessions):
    return SimpleNamespace(
        sessions=list(sessions),
        topics=[
            SimpleNamespace(
                topic_id="modal_verbs",
                topic_name="Verbi modali",
                has_assessment_mismatches=False,
            ),
            SimpleNamespace(
                topic_id="articles",
                topic_name="Articoli",
                has_assessment_mismatches=False,
            ),
        ],
        warnings=[],
    )


def make_session(number=1, version=1):
    return SimpleNamespace(
        session_id=f"session-{number}",
        analysis_version=version,
        started_at=(
            f"2026-12-{number:02d}T10:00:00+00:00"
        ),
    )


def make_record(
    session_id="session-1",
    correct=2,
    incorrect=1,
):
    return SimpleNamespace(
        session_id=session_id,
        learning_data=SimpleNamespace(
            version="1.1",
            topic_statistics=[
                LearningTopicStatistics(
                    topic_id="modal_verbs",
                    topic_name="Verbi modali",
                    correct_uses=correct,
                    incorrect_uses=incorrect,
                )
            ],
        ),
    )


def test_empty_profile():
    service = LearningTrendService(
        analyses=Mock(),
    )

    report = service.build_report(make_profile())

    assert len(report.topics) == 2

    assert all(
        topic.direction == TrendDirection.NOT_OBSERVED
        for topic in report.topics
    )


def test_real_report_structure():
    analyses = Mock()

    analyses.get_analysis.return_value = make_record()

    service = LearningTrendService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    topic = report.get_topic("modal_verbs")

    assert len(topic.observations) == 1

    assert topic.observations[0].correct_uses == 2

    assert topic.observations[0].incorrect_uses == 1


def test_explicit_version():
    analyses = Mock()

    analyses.get_analysis.return_value = make_record()

    service = LearningTrendService(
        analyses=analyses,
    )

    service.build_report(
        make_profile(make_session(version=3))
    )

    analyses.get_analysis.assert_called_once_with(
        "session-1",
        version=3,
    )


def test_duplicate_session_ignored():
    analyses = Mock()

    analyses.get_analysis.return_value = make_record()

    service = LearningTrendService(
        analyses=analyses,
    )

    session = make_session()

    report = service.build_report(
        make_profile(session, session)
    )

    topic = report.get_topic("modal_verbs")

    assert len(topic.observations) == 1

    assert analyses.get_analysis.call_count == 1


def test_missing_analysis():
    analyses = Mock()

    analyses.get_analysis.side_effect = FileNotFoundError

    service = LearningTrendService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    assert len(report.warnings) == 1


def test_missing_learning_data():
    analyses = Mock()

    record = make_record()

    record.learning_data = None

    analyses.get_analysis.return_value = record

    service = LearningTrendService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    assert len(report.warnings) == 1


def test_legacy_learning_data():
    analyses = Mock()

    record = make_record()

    record.learning_data.version = "1.0"

    analyses.get_analysis.return_value = record

    service = LearningTrendService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    assert len(report.warnings) == 1


def test_summary(service):
    topic = evaluate(
        service,
        [
            make_observation(1, 1, 3),
            make_observation(2, 1, 3),
            make_observation(3, 3, 1),
            make_observation(4, 3, 1),
        ],
    )

    report = LearningTrendReport(
        generated_at="2026-12-26T10:00:00+00:00",
        topics=[topic],
    )

    summary = service.get_summary(report)

    assert summary["total_topics"] == 1
    assert summary["by_direction"]["improving"] == 1
    assert summary["sufficient_evidence_topics"] == 1


def test_default_profile_loading():
    analyses = Mock()
    profiles = Mock()

    profiles.build_profile.return_value = (
        make_profile()
    )

    service = LearningTrendService(
        analyses=analyses,
        profiles=profiles,
    )

    service.build_report()

    profiles.build_profile.assert_called_once()


def test_zero_accuracy_is_valid(service):
    observations = [
        make_observation(i, incorrect=5)
        for i in range(1, 5)
    ]

    result = evaluate(service, observations)

    assert result.sufficient_evidence
    assert result.direction == TrendDirection.STABLE
    assert result.recent_period.accuracy == 0