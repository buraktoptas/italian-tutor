from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.learning_attempt import (
    LearningTopicStatistics,
)
from backend.models.target_tracking import TargetStatus
from backend.services.target_tracking import (
    TargetTrackingService,
)


def make_statistics(
    correct=0,
    incorrect=0,
    uncertain=0,
    suggestions=0,
    unverified=0,
    topic_id="comparatives",
):
    return LearningTopicStatistics(
        topic_id=topic_id,
        topic_name="Comparativi",
        correct_uses=correct,
        incorrect_uses=incorrect,
        uncertain_uses=uncertain,
        suggestions=suggestions,
        unverified_uses=unverified,
    )


def make_metadata(
    target_ids=None,
    version=1,
    analysis_status="completed",
):
    if target_ids is None:
        target_ids = ["comparatives"]

    return {
        "session_id": "session-1",
        "started_at": "2026-12-26T10:00:00+00:00",
        "status": "completed",
        "analysis_status": analysis_status,
        "analysis_version": version,
        "conversation_guidance": {
            "target_topic_ids": target_ids,
            "guidance": {
                "targets": [
                    {
                        "topic_id": topic_id,
                        "topic_name": topic_id,
                    }
                    for topic_id in target_ids
                ],
            },
        },
    }


def make_record(statistics=None):
    return SimpleNamespace(
        session_id="session-1",
        learning_data=SimpleNamespace(
            version="1.1",
            topic_statistics=(
                []
                if statistics is None
                else statistics
            ),
        ),
    )


@pytest.fixture
def storage():
    return Mock()


@pytest.fixture
def analyses():
    return Mock()


@pytest.fixture
def service(storage, analyses):
    return TargetTrackingService(
        storage=storage,
        analyses=analyses,
    )


def test_not_observed(service):
    assert service.classify(None) == (
        TargetStatus.NOT_OBSERVED
    )


def test_empty_statistics(service):
    assert service.classify(make_statistics()) == (
        TargetStatus.NOT_OBSERVED
    )


@pytest.mark.parametrize(
    "statistics",
    [
        make_statistics(uncertain=2),
        make_statistics(suggestions=2),
        make_statistics(unverified=2),
    ],
)
def test_unconfirmed(service, statistics):
    assert service.classify(statistics) == (
        TargetStatus.UNCONFIRMED
    )


def test_correct_only(service):
    result = service.classify(
        make_statistics(correct=3)
    )

    assert result == TargetStatus.CORRECT_ONLY


def test_incorrect_only(service):
    result = service.classify(
        make_statistics(incorrect=3)
    )

    assert result == TargetStatus.INCORRECT_ONLY


def test_mixed(service):
    result = service.classify(
        make_statistics(
            correct=2,
            incorrect=1,
        )
    )

    assert result == TargetStatus.MIXED


def test_pending_analysis(service):
    report = service.build_session_report(
        make_metadata(
            version=None,
            analysis_status="pending",
        )
    )

    assert not report.learning_data_available

    assert report.targets[0].status == (
        TargetStatus.NOT_ANALYZED
    )

    assert report.observation_coverage is None


def test_no_targets(service, analyses):
    report = service.build_session_report(
        make_metadata(target_ids=[])
    )

    assert report.target_count == 0

    analyses.get_analysis.assert_not_called()


def test_legacy_session_without_guidance(service):
    metadata = make_metadata()

    del metadata["conversation_guidance"]

    report = service.build_session_report(metadata)

    assert report.target_count == 0


def test_duplicate_targets_removed(service):
    targets = service.get_targets(
        make_metadata(
            target_ids=[
                "comparatives",
                "comparatives",
            ]
        )
    )

    assert len(targets) == 1


def test_completed_target_report(service, analyses):
    analyses.get_analysis.return_value = make_record(
        [
            make_statistics(
                correct=2,
                incorrect=1,
            )
        ]
    )

    report = service.build_session_report(
        make_metadata()
    )

    assert report.learning_data_available

    assert report.targets[0].status == TargetStatus.MIXED

    assert report.targets[0].accuracy == 66.67

    assert report.observation_coverage == 100

    assert report.confirmed_target_count == 1


def test_unobserved_target_report(service, analyses):
    analyses.get_analysis.return_value = make_record()

    report = service.build_session_report(
        make_metadata()
    )

    assert report.learning_data_available

    assert report.targets[0].status == (
        TargetStatus.NOT_OBSERVED
    )

    assert report.observation_coverage == 0

    assert report.targets[0].accuracy is None


def test_non_target_statistics_excluded(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        [
            make_statistics(
                correct=5,
                topic_id="unrelated_topic",
            )
        ]
    )

    report = service.build_session_report(
        make_metadata()
    )

    assert report.observed_target_count == 0


def test_explicit_analysis_version(service, analyses):
    analyses.get_analysis.return_value = make_record()

    service.build_session_report(
        make_metadata(version=4)
    )

    analyses.get_analysis.assert_called_once_with(
        "session-1",
        version=4,
    )


def test_missing_analysis(service, analyses):
    analyses.get_analysis.side_effect = FileNotFoundError

    report = service.build_session_report(
        make_metadata()
    )

    assert not report.learning_data_available
    assert report.warnings

    assert report.targets[0].status == (
        TargetStatus.NOT_ANALYZED
    )


def test_missing_learning_data(service, analyses):
    record = make_record()

    record.learning_data = None

    analyses.get_analysis.return_value = record

    report = service.build_session_report(
        make_metadata()
    )

    assert not report.learning_data_available
    assert report.warnings


def test_previous_analysis_after_failed_reanalysis(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        [make_statistics(correct=2)]
    )

    report = service.build_session_report(
        make_metadata(
            version=1,
            analysis_status="failed",
        )
    )

    assert report.learning_data_available

    assert report.targets[0].status == (
        TargetStatus.CORRECT_ONLY
    )


def test_active_session_excluded(
    service,
    storage,
):
    metadata = make_metadata()

    metadata["status"] = "in_progress"

    storage.list_sessions.return_value = [
        metadata
    ]

    history = service.build_history()

    assert history.sessions == []


def test_sessions_without_targets_excluded(
    service,
    storage,
):
    storage.list_sessions.return_value = [
        make_metadata(target_ids=[])
    ]

    history = service.build_history()

    assert history.sessions == []


def test_target_history(
    service,
    storage,
    analyses,
):
    storage.list_sessions.return_value = [
        make_metadata()
    ]

    analyses.get_analysis.return_value = make_record(
        [make_statistics(correct=1)]
    )

    history = service.build_history()

    results = history.get_topic_history("comparatives")

    assert len(results) == 1

    session, target = results[0]

    assert session.session_id == "session-1"

    assert target.status == TargetStatus.CORRECT_ONLY


def test_summary(
    service,
    storage,
    analyses,
):
    storage.list_sessions.return_value = [
        make_metadata(
            target_ids=[
                "comparatives",
                "modal_verbs",
            ]
        )
    ]

    analyses.get_analysis.return_value = make_record(
        [
            make_statistics(correct=2),
        ]
    )

    summary = service.get_summary()

    assert summary["sessions_with_targets"] == 1
    assert summary["evaluated_sessions"] == 1
    assert summary["target_count"] == 2

    assert summary["observed_targets"] == 1
    assert summary["confirmed_targets"] == 1

    assert summary["by_status"]["correct_only"] == 1

    assert summary["by_status"]["not_observed"] == 1

    assert (
        summary["sessions"][0]["observation_coverage"]
        == 50
    )