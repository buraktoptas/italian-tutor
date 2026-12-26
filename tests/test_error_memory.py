from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.analysis import (
    CorrectionKind,
    ErrorCategory,
    Severity,
)
from backend.models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
)
from backend.services.error_memory import ErrorMemoryService


def make_session(
    session_id="session-1",
    version=1,
    started_at="2026-12-25T10:00:00+00:00",
):
    return SimpleNamespace(
        session_id=session_id,
        analysis_version=version,
        started_at=started_at,
    )


def make_profile(*sessions):
    return SimpleNamespace(
        sessions=list(sessions),
        warnings=[],
    )


def make_attempt(
    attempt_id="attempt-1",
    topic_id="comparatives",
    outcome=AttemptOutcome.INCORRECT,
    source=ObservationSource.MISTAKE,
    source_index=0,
):
    return SimpleNamespace(
        attempt_id=attempt_id,
        topic_id=topic_id,
        topic_name="Comparativi",
        message_id="message-1",
        expression="più meglio",
        outcome=outcome,
        source=source,
        source_index=source_index,
        confidence=0.95,
        transcript_start=10,
        transcript_end=20,
    )


def make_mistake(
    topic_id="comparatives",
    possible_transcription_error=False,
):
    return SimpleNamespace(
        topic_id=topic_id,
        category=ErrorCategory.GRAMMAR,
        severity=Severity.MEDIUM,
        original="più meglio",
        corrected="meglio",
        natural_alternative="molto meglio",
        explanation_tr="Meglio zaten karşılaştırma bildirir.",
        possible_transcription_error=(
            possible_transcription_error
        ),
        evidence=SimpleNamespace(
            quote="Vorrei parlare più meglio",
            audio_start_seconds=None,
            audio_end_seconds=None,
        ),
    )


def make_record(
    session_id="session-1",
    attempts=None,
    mistakes=None,
    corrections=None,
):
    return SimpleNamespace(
        session_id=session_id,
        learning_data=SimpleNamespace(
            version="1.1",
            attempts=(
                [make_attempt()]
                if attempts is None
                else attempts
            ),
            corrections=(
                [] if corrections is None
                else corrections
            ),
        ),
        result=SimpleNamespace(
            mistakes=(
                [make_mistake()]
                if mistakes is None
                else mistakes
            ),
        ),
    )


@pytest.fixture
def analyses():
    return Mock()


@pytest.fixture
def service(analyses):
    return ErrorMemoryService(
        analyses=analyses,
    )


def test_empty_memory(service):
    memory = service.build_memory(
        make_profile()
    )

    assert memory.total_errors == 0
    assert memory.observed_topic_count == 0
    assert memory.recurring_topic_count == 0


def test_single_error(service, analyses):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 1
    assert memory.observed_topic_count == 1


def test_original_and_correction_preserved(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(make_session())
    )

    occurrence = memory.topics[0].occurrences[0]

    assert occurrence.original == "più meglio"
    assert occurrence.corrected == "meglio"

    assert occurrence.natural_alternative == (
        "molto meglio"
    )


def test_evidence_preserved(service, analyses):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(make_session())
    )

    occurrence = memory.topics[0].occurrences[0]

    assert occurrence.message_id == "message-1"

    assert occurrence.evidence_quote == (
        "Vorrei parlare più meglio"
    )

    assert occurrence.transcript_start == 10
    assert occurrence.transcript_end == 20
    assert occurrence.confidence == 0.95


@pytest.mark.parametrize(
    "outcome",
    [
        AttemptOutcome.CORRECT,
        AttemptOutcome.UNCERTAIN,
        AttemptOutcome.SUGGESTION,
        AttemptOutcome.UNVERIFIED,
    ],
)
def test_non_errors_excluded(
    service,
    analyses,
    outcome,
):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(outcome=outcome)
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0


def test_correct_usage_source_excluded(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(
                source=ObservationSource.CORRECT_USAGE,
            )
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0


def test_multiple_errors_same_session_not_recurring(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(attempt_id="attempt-1"),
            make_attempt(
                attempt_id="attempt-2",
                source_index=1,
            ),
        ],
        mistakes=[
            make_mistake(),
            make_mistake(),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    topic = memory.topics[0]

    assert topic.total_errors == 2
    assert topic.error_sessions == 1
    assert not topic.is_recurring


def test_errors_across_sessions_are_recurring(
    service,
    analyses,
):
    analyses.get_analysis.side_effect = [
        make_record(session_id="session-1"),
        make_record(session_id="session-2"),
    ]

    memory = service.build_memory(
        make_profile(
            make_session("session-1"),
            make_session("session-2"),
        )
    )

    topic = memory.topics[0]

    assert topic.total_errors == 2
    assert topic.error_sessions == 2
    assert topic.is_recurring

    assert memory.recurring_topic_count == 1
    assert len(memory.get_recurring_topics()) == 1


def test_duplicate_attempt_not_counted(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(),
            make_attempt(),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 1


def test_different_topics_kept_separate(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(),
            make_attempt(
                attempt_id="attempt-2",
                topic_id="modal_verbs",
                source_index=1,
            ),
        ],
        mistakes=[
            make_mistake(),
            make_mistake(
                topic_id="modal_verbs",
            ),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.observed_topic_count == 2
    assert memory.total_errors == 2


def test_explicit_analysis_version_used(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(
            make_session(version=3)
        )
    )

    analyses.get_analysis.assert_called_once_with(
        "session-1",
        version=3,
    )

    assert (
        memory.topics[0]
        .occurrences[0]
        .analysis_version == 3
    )


def test_missing_learning_data(
    service,
    analyses,
):
    record = make_record()

    record.learning_data = None

    analyses.get_analysis.return_value = record

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_legacy_learning_data(
    service,
    analyses,
):
    record = make_record()

    record.learning_data.version = "1.0"

    analyses.get_analysis.return_value = record

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_missing_analysis(service, analyses):
    analyses.get_analysis.side_effect = FileNotFoundError

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_none_analysis(service, analyses):
    analyses.get_analysis.return_value = None

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_session_id_mismatch(service, analyses):
    analyses.get_analysis.return_value = make_record(
        session_id="different-session",
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_invalid_mistake_index(service, analyses):
    analyses.get_analysis.return_value = make_record(
        attempts=[
            make_attempt(source_index=10),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_mismatching_topic(service, analyses):
    analyses.get_analysis.return_value = make_record(
        mistakes=[
            make_mistake(topic_id="another_topic"),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0
    assert len(memory.warnings) == 1


def test_transcription_error_excluded(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record(
        mistakes=[
            make_mistake(
                possible_transcription_error=True,
            ),
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.total_errors == 0


@pytest.mark.parametrize(
    "kind",
    [
        CorrectionKind.SELF,
        CorrectionKind.TUTOR_ASSISTED,
    ],
)
def test_verified_correction_preserved(
    service,
    analyses,
    kind,
):
    analyses.get_analysis.return_value = make_record(
        corrections=[
            SimpleNamespace(
                mistake_attempt_id="attempt-1",
                kind=kind,
                expression="meglio",
            )
        ],
    )

    memory = service.build_memory(
        make_profile(make_session())
    )

    topic = memory.topics[0]

    occurrence = topic.occurrences[0]

    assert occurrence.correction_kind == kind

    assert occurrence.correction_expression == (
        "meglio"
    )

    assert topic.self_corrections == int(
        kind == CorrectionKind.SELF
    )

    assert topic.assisted_corrections == int(
        kind == CorrectionKind.TUTOR_ASSISTED
    )

    assert topic.total_errors == 1


def test_first_and_last_observation_dates(
    service,
    analyses,
):
    analyses.get_analysis.side_effect = [
        make_record(session_id="session-1"),
        make_record(session_id="session-2"),
    ]

    memory = service.build_memory(
        make_profile(
            make_session(
                "session-1",
                started_at="2026-12-26T10:00:00+00:00",
            ),
            make_session(
                "session-2",
                started_at="2026-12-25T10:00:00+00:00",
            ),
        )
    )

    topic = memory.topics[0]

    assert topic.first_observed_at == (
        "2026-12-25T10:00:00+00:00"
    )

    assert topic.last_observed_at == (
        "2026-12-26T10:00:00+00:00"
    )


def test_get_topic(service, analyses):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(make_session())
    )

    assert memory.get_topic("comparatives") is not None
    assert memory.get_topic("unknown") is None


def test_summary(service, analyses):
    analyses.get_analysis.return_value = make_record()

    memory = service.build_memory(
        make_profile(make_session())
    )

    summary = service.get_summary(memory)

    assert summary["total_errors"] == 1
    assert summary["observed_topic_count"] == 1
    assert summary["recurring_topic_count"] == 0
    assert summary["self_corrections"] == 0
    assert summary["assisted_corrections"] == 0


def test_profile_warnings_preserved(service):
    profile = make_profile()

    profile.warnings = ["Existing warning"]

    memory = service.build_memory(profile)

    assert memory.warnings == ["Existing warning"]


def test_rebuild_does_not_duplicate_errors(
    service,
    analyses,
):
    analyses.get_analysis.return_value = make_record()

    profile = make_profile(make_session())

    first = service.build_memory(profile)

    second = service.build_memory(profile)

    assert first.total_errors == 1
    assert second.total_errors == 1


def test_default_profile_loading(analyses):
    profiles = Mock()

    profiles.build_profile.return_value = (
        make_profile(make_session())
    )

    analyses.get_analysis.return_value = make_record()

    service = ErrorMemoryService(
        analyses=analyses,
        profiles=profiles,
    )

    memory = service.build_memory()

    profiles.build_profile.assert_called_once()

    assert memory.total_errors == 1
