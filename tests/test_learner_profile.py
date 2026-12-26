from types import SimpleNamespace

import pytest

from backend.models.learning_attempt import (
    LearningData,
    LearningTopicStatistics,
)

from backend.services.learner_profile import (
    LearnerProfileService,
)


class FakeStorage:
    def __init__(self):
        self.sessions = []

    def list_sessions(self):
        return self.sessions


class FakeAnalysisStorage:
    def __init__(self):
        self.records = {}
        self.calls = []

    def get_analysis(self, session_id, version=None):
        self.calls.append(
            (session_id, version)
        )

        key = (session_id, version)

        if key not in self.records:
            raise FileNotFoundError(key)

        return self.records[key]


class FakeRegistry:
    version = "1.0"

    def __init__(self):
        self.topics = [
            SimpleNamespace(
                topic_id="modal_verbs",
                name_it="Verbi modali",
            ),
            SimpleNamespace(
                topic_id="articles",
                name_it="Articoli",
            ),
        ]

    def list_topics(self):
        return self.topics

    def exists(self, topic_id):
        return any(
            topic.topic_id == topic_id
            for topic in self.topics
        )


@pytest.fixture
def service():
    return LearnerProfileService(
        storage=FakeStorage(),
        analyses=FakeAnalysisStorage(),
        registry=FakeRegistry(),
    )


def create_statistics(
    topic_id="modal_verbs",
    correct=0,
    incorrect=0,
    uncertain=0,
    suggestions=0,
    unverified=0,
    self_corrections=0,
    assisted_corrections=0,
):
    return LearningTopicStatistics(
        topic_id=topic_id,
        topic_name="Test topic",
        correct_uses=correct,
        incorrect_uses=incorrect,
        uncertain_uses=uncertain,
        suggestions=suggestions,
        unverified_uses=unverified,
        self_corrections=self_corrections,
        assisted_corrections=assisted_corrections,
    )


def create_record(
    session_id,
    statistics,
    assessments=None,
    learning_version="1.1",
):
    return SimpleNamespace(
        session_id=session_id,
        schema_version="1.2",
        audio_analyzed=True,
        learning_data=LearningData(
            version=learning_version,
            topic_statistics=statistics,
        ),
        result=SimpleNamespace(
            topic_assessments=(
                statistics
                if assessments is None
                else assessments
            ),
        ),
    )


def add_session(
    service,
    session_id,
    statistics=None,
    day=1,
    version=1,
    duration=600,
    status="completed",
    assessments=None,
):
    service.storage.sessions.append(
        {
            "session_id": session_id,
            "started_at": (
                f"2026-12-{day:02d}T12:00:00+00:00"
            ),
            "status": status,
            "duration_seconds": duration,
            "analysis_version": version,
        }
    )

    if statistics is not None:
        service.analyses.records[
            (session_id, version)
        ] = create_record(
            session_id,
            statistics,
            assessments=assessments,
        )


def test_empty_profile(service):
    profile = service.build_profile()

    assert profile.analyzed_sessions == 0
    assert profile.observed_topic_count == 0
    assert profile.conversation_seconds == 0


def test_all_catalog_topics_included(service):
    profile = service.build_profile()

    assert len(profile.topics) == 2

    assert profile.get_topic(
        "modal_verbs"
    ) is not None

    assert profile.get_topic(
        "articles"
    ) is not None


def test_unobserved_topic(service):
    profile = service.build_profile()

    topic = profile.get_topic(
        "modal_verbs"
    )

    assert not topic.has_observations
    assert topic.lifetime.accuracy is None
    assert topic.first_observed_at is None
    assert topic.last_error_at is None


def test_single_session(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=3,
                incorrect=1,
            )
        ],
    )

    profile = service.build_profile()

    assert profile.analyzed_sessions == 1
    assert profile.conversation_seconds == 600

    topic = profile.get_topic(
        "modal_verbs"
    )

    assert topic.lifetime.correct_uses == 3
    assert topic.lifetime.incorrect_uses == 1
    assert topic.lifetime.accuracy == 75
    assert topic.observed_sessions == 1


def test_aggregate_multiple_sessions(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=3,
                incorrect=2,
            )
        ],
        day=1,
    )

    add_session(
        service,
        "session_2",
        statistics=[
            create_statistics(
                correct=4,
                incorrect=1,
            )
        ],
        day=2,
    )

    profile = service.build_profile()

    topic = profile.get_topic(
        "modal_verbs"
    )

    assert profile.analyzed_sessions == 2
    assert topic.lifetime.correct_uses == 7
    assert topic.lifetime.incorrect_uses == 3
    assert topic.lifetime.accuracy == 70


def test_recurring_errors(service):
    for index in range(2):
        add_session(
            service,
            f"session_{index}",
            statistics=[
                create_statistics(
                    incorrect=1
                )
            ],
            day=index + 1,
        )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.error_sessions == 2
    assert topic.has_recurring_errors


def test_multiple_errors_same_session(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                incorrect=5
            )
        ],
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.error_sessions == 1
    assert not topic.has_recurring_errors


def test_recent_observation_window(service):
    for index in range(6):
        add_session(
            service,
            f"session_{index}",
            statistics=[
                create_statistics(
                    correct=1,
                )
            ],
            day=index + 1,
        )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.observed_sessions == 6
    assert topic.lifetime.correct_uses == 6
    assert topic.recent.correct_uses == 5
    assert topic.recent_observed_sessions == 5


def test_recent_accuracy_change(service):
    add_session(
        service,
        "old_session",
        statistics=[
            create_statistics(
                incorrect=5
            )
        ],
    )

    for index in range(5):
        add_session(
            service,
            f"new_session_{index}",
            statistics=[
                create_statistics(
                    correct=1
                )
            ],
            day=index + 2,
        )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.lifetime.accuracy == 50
    assert topic.recent.accuracy == 100
    assert topic.accuracy_change == 50


def test_only_latest_analysis_version_used(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=3,
            )
        ],
        version=2,
    )

    service.analyses.records[
        ("session_1", 1)
    ] = create_record(
        "session_1",
        [
            create_statistics(
                incorrect=10
            )
        ],
    )

    profile = service.build_profile()

    topic = profile.get_topic(
        "modal_verbs"
    )

    assert profile.analyzed_sessions == 1
    assert topic.lifetime.correct_uses == 3
    assert topic.lifetime.incorrect_uses == 0

    assert service.analyses.calls == [
        ("session_1", 2)
    ]


def test_rebuild_does_not_duplicate_statistics(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=2,
            )
        ],
    )

    first = service.build_profile()
    second = service.build_profile()

    assert first.topics == second.topics
    assert second.total_correct_uses == 2


def test_reanalysis_replaces_old_statistics(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                incorrect=3
            )
        ],
    )

    first = service.build_profile()

    assert first.total_incorrect_uses == 3

    service.storage.sessions[0][
        "analysis_version"
    ] = 2

    service.analyses.records[
        ("session_1", 2)
    ] = create_record(
        "session_1",
        [
            create_statistics(
                correct=4,
                incorrect=1,
            )
        ],
    )

    second = service.build_profile()

    assert second.analyzed_sessions == 1
    assert second.total_correct_uses == 4
    assert second.total_incorrect_uses == 1


def test_pending_analysis_ignored(service):
    add_session(
        service,
        "session_1",
        version=None,
    )

    profile = service.build_profile()

    assert profile.analyzed_sessions == 0
    assert not service.analyses.calls


def test_active_session_ignored(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=2
            )
        ],
        status="in_progress",
    )

    profile = service.build_profile()

    assert profile.analyzed_sessions == 0


def test_missing_analysis_file(service):
    add_session(
        service,
        "session_1",
        version=1,
    )

    profile = service.build_profile()

    assert profile.analyzed_sessions == 0

    assert profile.skipped_session_ids == [
        "session_1"
    ]

    assert profile.warnings


def test_legacy_record_without_learning_data(service):
    add_session(
        service,
        "session_1",
    )

    record = create_record(
        "session_1",
        [],
    )

    record.learning_data = None

    service.analyses.records[
        ("session_1", 1)
    ] = record

    profile = service.build_profile()

    assert profile.analyzed_sessions == 0

    assert "session_1" in (
        profile.skipped_session_ids
    )


def test_unsupported_learning_data_version(service):
    add_session(
        service,
        "session_1",
    )

    service.analyses.records[
        ("session_1", 1)
    ] = create_record(
        "session_1",
        [
            create_statistics(
                correct=3
            )
        ],
        learning_version="1.0",
    )

    profile = service.build_profile()

    assert profile.analyzed_sessions == 0
    assert profile.skipped_session_ids == [
        "session_1"
    ]


def test_self_correction_statistics(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                incorrect=3,
                self_corrections=2,
                assisted_corrections=1,
            )
        ],
    )

    profile = service.build_profile()

    topic = profile.get_topic(
        "modal_verbs"
    )

    assert profile.total_self_corrections == 2
    assert profile.total_assisted_corrections == 1

    assert topic.lifetime.self_correction_rate == (
        66.67
    )


def test_suggestions_do_not_count_as_errors(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                suggestions=5
            )
        ],
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.lifetime.suggestions == 5
    assert topic.lifetime.incorrect_uses == 0
    assert topic.confirmed_sessions == 0
    assert topic.lifetime.accuracy is None


def test_uncertain_observations(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                uncertain=3,
                unverified=2,
            )
        ],
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.lifetime.uncertain_uses == 3
    assert topic.lifetime.unverified_uses == 2
    assert topic.lifetime.confirmed_uses == 0
    assert topic.lifetime.accuracy is None


def test_assessment_mismatch_detected(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=1,
                incorrect=1,
            )
        ],
        assessments=[
            create_statistics(
                correct=3,
                incorrect=1,
            )
        ],
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.has_assessment_mismatches

    assert topic.assessment_mismatch_sessions == 1

    assert topic.lifetime.correct_uses == 1


def test_matching_assessment(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=3,
                incorrect=1,
            )
        ],
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert not topic.has_assessment_mismatches


def test_unknown_topic_ignored(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                topic_id="unknown_topic",
                incorrect=5,
            )
        ],
    )

    profile = service.build_profile()

    assert profile.get_topic(
        "unknown_topic"
    ) is None

    assert profile.total_incorrect_uses == 0

    assert any(
        "Unknown profile topic" in warning
        for warning in profile.warnings
    )


def test_observation_dates(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                incorrect=2
            )
        ],
        day=1,
    )

    add_session(
        service,
        "session_2",
        statistics=[
            create_statistics(
                correct=3
            )
        ],
        day=5,
    )

    topic = service.build_profile().get_topic(
        "modal_verbs"
    )

    assert topic.first_observed_at == (
        "2026-12-01T12:00:00+00:00"
    )

    assert topic.last_observed_at == (
        "2026-12-05T12:00:00+00:00"
    )

    assert topic.last_error_at == (
        "2026-12-01T12:00:00+00:00"
    )


def test_chronological_order(service):
    add_session(
        service,
        "later_session",
        statistics=[],
        day=10,
    )

    add_session(
        service,
        "earlier_session",
        statistics=[],
        day=1,
    )

    profile = service.build_profile()

    assert [
        session.session_id
        for session in profile.sessions
    ] == [
        "earlier_session",
        "later_session",
    ]


def test_last_successful_version_after_failed_retry(service):
    add_session(
        service,
        "session_1",
        statistics=[
            create_statistics(
                correct=3
            )
        ],
    )

    service.storage.sessions[0][
        "analysis_status"
    ] = "failed"

    profile = service.build_profile()

    assert profile.analyzed_sessions == 1
    assert profile.total_correct_uses == 3