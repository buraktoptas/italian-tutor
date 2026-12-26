import pytest

from pydantic import ValidationError

from backend.models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
    LearningAttempt,
    LearningTopicStatistics,
    LearningData,
)


@pytest.fixture
def attempt():
    return LearningAttempt(
        attempt_id="attempt_1",
        topic_id="modal_verbs_infinitive",
        topic_name="Verbi modali con infinito",
        message_id="message_1",
        expression="Posso parlare",
        outcome=AttemptOutcome.CORRECT,
        confidence=0.9,
        source=ObservationSource.CORRECT_USAGE,
        source_index=0,
    )


@pytest.fixture
def statistics():
    return LearningTopicStatistics(
        topic_id="modal_verbs_infinitive",
        topic_name="Verbi modali con infinito",
        correct_uses=3,
        incorrect_uses=1,
        uncertain_uses=2,
        suggestions=1,
        unverified_uses=1,
    )


def test_valid_learning_attempt(attempt):
    assert attempt.outcome == AttemptOutcome.CORRECT
    assert attempt.confidence == 0.9
    assert attempt.source_index == 0


def test_optional_message_id(attempt):
    data = attempt.model_dump()
    data["message_id"] = None

    validated = LearningAttempt.model_validate(data)

    assert validated.message_id is None


def test_optional_reason(attempt):
    assert attempt.reason is None


@pytest.mark.parametrize(
    "outcome,expected",
    [
        (AttemptOutcome.CORRECT, True),
        (AttemptOutcome.INCORRECT, True),
        (AttemptOutcome.UNCERTAIN, False),
        (AttemptOutcome.SUGGESTION, False),
        (AttemptOutcome.UNVERIFIED, False),
    ],
)
def test_counts_towards_accuracy(
    attempt,
    outcome,
    expected,
):
    attempt.outcome = outcome

    assert (
        attempt.counts_towards_accuracy
        is expected
    )


@pytest.mark.parametrize(
    "confidence",
    [
        -0.1,
        1.1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_confidence(attempt, confidence):
    data = attempt.model_dump()
    data["confidence"] = confidence

    with pytest.raises(ValidationError):
        LearningAttempt.model_validate(data)


@pytest.mark.parametrize(
    "confidence",
    [0, 1],
)
def test_confidence_boundaries(attempt, confidence):
    data = attempt.model_dump()
    data["confidence"] = confidence

    validated = LearningAttempt.model_validate(data)

    assert validated.confidence == confidence


def test_negative_source_index(attempt):
    data = attempt.model_dump()
    data["source_index"] = -1

    with pytest.raises(ValidationError):
        LearningAttempt.model_validate(data)


@pytest.mark.parametrize(
    "field",
    [
        "attempt_id",
        "topic_id",
        "topic_name",
        "expression",
    ],
)
def test_required_nonempty_fields(attempt, field):
    data = attempt.model_dump()
    data[field] = ""

    with pytest.raises(ValidationError):
        LearningAttempt.model_validate(data)


def test_confirmed_uses(statistics):
    assert statistics.confirmed_uses == 4


def test_opportunities(statistics):
    assert statistics.opportunities == 6


def test_total_observations(statistics):
    assert statistics.total_observations == 8


def test_accuracy(statistics):
    assert statistics.accuracy == 75.0


def test_uncertain_uses_do_not_change_accuracy(
    statistics,
):
    statistics.uncertain_uses = 100

    assert statistics.accuracy == 75.0


def test_suggestions_do_not_change_accuracy(
    statistics,
):
    statistics.suggestions = 100

    assert statistics.accuracy == 75.0


def test_unverified_uses_do_not_change_accuracy(
    statistics,
):
    statistics.unverified_uses = 100

    assert statistics.accuracy == 75.0


def test_accuracy_without_confirmed_uses(
    statistics,
):
    statistics.correct_uses = 0
    statistics.incorrect_uses = 0

    assert statistics.accuracy is None


def test_perfect_accuracy(statistics):
    statistics.incorrect_uses = 0

    assert statistics.accuracy == 100.0


def test_zero_accuracy(statistics):
    statistics.correct_uses = 0

    assert statistics.accuracy == 0.0


def test_accuracy_rounding(statistics):
    statistics.correct_uses = 2
    statistics.incorrect_uses = 1

    assert statistics.accuracy == 66.67


@pytest.mark.parametrize(
    "field",
    [
        "correct_uses",
        "incorrect_uses",
        "uncertain_uses",
        "suggestions",
        "unverified_uses",
    ],
)
def test_negative_statistics_rejected(
    statistics,
    field,
):
    data = statistics.model_dump()
    data[field] = -1

    with pytest.raises(ValidationError):
        LearningTopicStatistics.model_validate(data)


def test_empty_statistics():
    statistics = LearningTopicStatistics(
        topic_id="present_tense",
        topic_name="Presente indicativo",
    )

    assert statistics.confirmed_uses == 0
    assert statistics.opportunities == 0
    assert statistics.total_observations == 0
    assert statistics.accuracy is None


def test_empty_learning_data():
    data = LearningData()

    assert data.version == "1.0"
    assert data.attempts == []
    assert data.topic_statistics == []
    assert data.eligible_priority_topic_ids == []
    assert data.warnings == []


def test_duplicate_attempt_ids(attempt):
    with pytest.raises(
        ValidationError,
        match="Duplicate learning attempt IDs",
    ):
        LearningData(
            attempts=[attempt, attempt]
        )


def test_duplicate_topic_statistics(statistics):
    with pytest.raises(
        ValidationError,
        match="Duplicate learning topic statistics",
    ):
        LearningData(
            topic_statistics=[
                statistics,
                statistics,
            ]
        )


def test_duplicate_priority_topics():
    with pytest.raises(
        ValidationError,
        match="Duplicate eligible priority topics",
    ):
        LearningData(
            eligible_priority_topic_ids=[
                "present_tense",
                "present_tense",
            ]
        )


def test_learning_data_json_roundtrip(
    attempt,
    statistics,
):
    data = LearningData(
        attempts=[attempt],
        topic_statistics=[statistics],
        eligible_priority_topic_ids=[
            "modal_verbs_infinitive"
        ],
        warnings=["Example warning"],
    )

    restored = LearningData.model_validate_json(
        data.model_dump_json()
    )

    assert restored == data
    assert restored.topic_statistics[0].accuracy == 75.0