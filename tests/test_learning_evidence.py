from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.models.analysis import (
    Evidence,
    EvidenceSource,
    ErrorCategory,
    Severity,
    CorrectionKind,
    ObservedCorrection,
)

from backend.models.learning_attempt import (
    AttemptOutcome,
)

from backend.services.learning_data_validator import (
    LearningDataValidator,
)


class TestRegistry:
    __test__ = False

    def exists(self, topic_id):
        return topic_id == "test_topic"

    def get_topic(self, topic_id):
        if self.exists(topic_id):
            return SimpleNamespace(
                name_it="Verbi ausiliari"
            )

        return None

    def is_category_allowed(
        self,
        topic_id,
        category,
    ):
        return self.exists(topic_id)


@pytest.fixture
def validator():
    return LearningDataValidator(
        registry=TestRegistry(),
    )


def create_message(
    text,
    message_id="message_1",
    speaker="user",
):
    return {
        "message_id": message_id,
        "speaker": speaker,
        "text": text,
    }


def create_mistake(
    quote,
    expression="ho andato",
    message_id="message_1",
    quote_start=None,
    expression_start=None,
    source=EvidenceSource.TRANSCRIPT,
    audio_start=None,
    audio_end=None,
    confidence=0.95,
):
    return SimpleNamespace(
        topic_id="test_topic",
        topic_name="Verbi ausiliari",
        original=expression,
        corrected="sono andato",
        category=ErrorCategory.GRAMMAR,
        severity=Severity.MEDIUM,
        possible_transcription_error=False,
        evidence=Evidence(
            message_id=message_id,
            source=source,
            quote=quote,
            quote_start=quote_start,
            expression_start=expression_start,
            audio_start_seconds=audio_start,
            audio_end_seconds=audio_end,
            confidence=confidence,
        ),
    )


def create_correct_usage(
    quote,
    expression="sono andato",
    message_id="message_1",
):
    return SimpleNamespace(
        topic_id="test_topic",
        topic_name="Verbi ausiliari",
        expression=expression,
        evidence=Evidence(
            message_id=message_id,
            source=EvidenceSource.TRANSCRIPT,
            quote=quote,
            confidence=0.95,
        ),
    )


def create_result(
    mistakes=None,
    correct_usages=None,
):
    return SimpleNamespace(
        mistakes=mistakes or [],
        correct_usages=correct_usages or [],
        topic_assessments=[],
        learning_priorities=[],
    )


def test_unique_mistake_location(validator):
    result = create_result(
        mistakes=[
            create_mistake("Ieri ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("Ieri ho andato a casa.")
        ],
    )

    attempt = data.attempts[0]

    assert attempt.outcome == (
        AttemptOutcome.INCORRECT
    )

    assert attempt.transcript_start == 5
    assert attempt.transcript_end == 14


def test_repeated_independent_mistakes(validator):
    text = (
        "Ieri ho andato a casa. "
        "Oggi ho andato al lavoro."
    )

    result = create_result(
        mistakes=[
            create_mistake("Ieri ho andato"),
            create_mistake("Oggi ho andato"),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[create_message(text)],
    )

    assert len(data.attempts) == 2

    assert data.attempts[0].attempt_id != (
        data.attempts[1].attempt_id
    )

    assert data.topic_statistics[0].incorrect_uses == 2


def test_duplicate_same_location(validator):
    result = create_result(
        mistakes=[
            create_mistake("Ieri ho andato"),
            create_mistake("ho andato a casa"),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("Ieri ho andato a casa.")
        ],
    )

    assert len(data.attempts) == 1

    assert data.topic_statistics[0].incorrect_uses == 1


def test_ambiguous_location(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato, ho andato"
            )
        ],
    )

    attempt = data.attempts[0]

    assert attempt.outcome == (
        AttemptOutcome.UNVERIFIED
    )

    assert attempt.reason == (
        "evidence_ambiguous_location"
    )

    assert data.topic_statistics[0].incorrect_uses == 0
    assert data.topic_statistics[0].accuracy is None


def test_ambiguous_location_resolved(validator):
    text = "ho andato, ho andato"

    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                expression_start=0,
            ),
            create_mistake(
                "ho andato",
                expression_start=11,
            ),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[create_message(text)],
    )

    assert len(data.attempts) == 2
    assert data.topic_statistics[0].incorrect_uses == 2


def test_missing_expression(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("Sono andato.")
        ],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )

    assert data.attempts[0].reason == (
        "evidence_expression_not_found"
    )


def test_invalid_message_id(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                message_id="missing",
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    assert data.attempts[0].reason == (
        "evidence_invalid_message"
    )


def test_tutor_message_not_accepted(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato",
                speaker="assistant",
            )
        ],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )


def test_incorrect_explicit_position(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                expression_start=1,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )


def test_correct_usage_location(validator):
    result = create_result(
        correct_usages=[
            create_correct_usage(
                "Ieri sono andato"
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "Ieri sono andato al lavoro."
            )
        ],
    )

    attempt = data.attempts[0]

    assert attempt.outcome == (
        AttemptOutcome.CORRECT
    )

    assert attempt.transcript_start == 5
    assert attempt.transcript_end == 16


def test_correct_usage_without_evidence(validator):
    result = create_result(
        correct_usages=[
            create_correct_usage("sono andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )


def test_low_confidence_with_valid_location(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                confidence=0.4,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    attempt = data.attempts[0]

    assert attempt.outcome == (
        AttemptOutcome.UNCERTAIN
    )

    assert attempt.transcript_start == 0


def test_audio_evidence(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                message_id=None,
                source=EvidenceSource.AUDIO,
                audio_start=10.0,
                audio_end=12.0,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.INCORRECT
    )

    assert data.attempts[0].transcript_start is None


def test_audio_without_timestamps(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                message_id=None,
                source=EvidenceSource.AUDIO,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[],
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )

    assert data.attempts[0].reason == (
        "evidence_invalid_audio_range"
    )


def test_both_evidence_uses_transcript(validator):
    result = create_result(
        mistakes=[
            create_mistake(
                "ho andato",
                source=EvidenceSource.BOTH,
                audio_start=1.0,
                audio_end=2.0,
            ),
            create_mistake(
                "ho andato",
                source=EvidenceSource.BOTH,
                audio_start=1.1,
                audio_end=2.1,
            ),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    assert len(data.attempts) == 1
    assert data.topic_statistics[0].incorrect_uses == 1


def test_legacy_validation(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.version == "1.0"

    assert data.attempts[0].outcome == (
        AttemptOutcome.INCORRECT
    )

    assert data.attempts[0].transcript_start is None


def test_new_validation_version(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("ho andato")
        ],
    )

    assert data.version == "1.1"


def test_invalid_negative_evidence_position():
    with pytest.raises(ValidationError):
        Evidence(
            source=EvidenceSource.TRANSCRIPT,
            message_id="message_1",
            quote="ho andato",
            expression_start=-1,
            confidence=0.9,
        )


def test_old_evidence_without_positions():
    evidence = Evidence(
        source=EvidenceSource.TRANSCRIPT,
        message_id="message_1",
        quote="ho andato",
        confidence=0.9,
    )

    assert evidence.quote_start is None
    assert evidence.expression_start is None


def test_deterministic_attempt_id(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    messages = [
        create_message("ho andato")
    ]

    first = validator.validate(
        "session_1",
        result,
        messages=messages,
    )

    second = validator.validate(
        "session_1",
        result,
        messages=messages,
    )

    assert first.attempts[0].attempt_id == (
        second.attempts[0].attempt_id
    )


def test_different_sessions_different_ids(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    messages = [
        create_message("ho andato")
    ]

    first = validator.validate(
        "session_1",
        result,
        messages=messages,
    )

    second = validator.validate(
        "session_2",
        result,
        messages=messages,
    )

    assert first.attempts[0].attempt_id != (
        second.attempts[0].attempt_id
    )
    
def add_self_correction(
    mistake,
    quote="sono andato",
    confidence=0.95,
    message_id="message_1",
):
    mistake.observed_correction = ObservedCorrection(
        kind=CorrectionKind.SELF,
        expression="sono andato",
        evidence=Evidence(
            message_id=message_id,
            source=EvidenceSource.TRANSCRIPT,
            quote=quote,
            confidence=confidence,
        ),
    )

    return mistake


def test_verified_self_correction(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    result = create_result(
        mistakes=[mistake],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato... scusa, sono andato"
            )
        ],
    )

    assert len(data.corrections) == 1

    correction = data.corrections[0]

    assert correction.kind == CorrectionKind.SELF

    assert correction.mistake_attempt_id == (
        data.attempts[0].attempt_id
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.INCORRECT
    )


def test_self_correction_statistics(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato... sono andato"
            )
        ],
    )

    topic = data.topic_statistics[0]

    assert topic.incorrect_uses == 1
    assert topic.correct_uses == 0
    assert topic.self_corrections == 1
    assert topic.assisted_corrections == 0
    assert topic.total_corrections == 1
    assert topic.self_correction_rate == 100
    assert topic.opportunities == 1


def test_correction_not_double_counted(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    result = create_result(
        mistakes=[mistake],
        correct_usages=[
            create_correct_usage("sono andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato... sono andato"
            )
        ],
    )

    assert len(data.corrections) == 1
    assert len(data.attempts) == 1

    topic = data.topic_statistics[0]

    assert topic.correct_uses == 0
    assert topic.incorrect_uses == 1
    assert topic.self_corrections == 1


def test_independent_correct_usage_preserved(validator):
    mistake = add_self_correction(
        create_mistake("ho andato"),
        quote="scusa, sono andato",
    )

    result = create_result(
        mistakes=[mistake],
        correct_usages=[
            create_correct_usage(
                "Poi sono andato al lavoro"
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato... scusa, sono andato a casa. "
                "Poi sono andato al lavoro."
            )
        ],
    )

    topic = data.topic_statistics[0]

    assert topic.correct_uses == 1
    assert topic.incorrect_uses == 1
    assert topic.self_corrections == 1
    assert topic.accuracy == 50


def test_correction_not_found(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message("ho andato a casa")
        ],
    )

    assert data.corrections == []
    assert data.topic_statistics[0].incorrect_uses == 1


def test_correction_before_mistake(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "sono andato, poi ho andato"
            )
        ],
    )

    assert data.corrections == []


def test_ambiguous_correction(validator):
    mistake = add_self_correction(
        create_mistake("ho andato")
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato... sono andato, sono andato"
            )
        ],
    )

    assert data.corrections == []


def test_low_confidence_correction(validator):
    mistake = add_self_correction(
        create_mistake("ho andato"),
        confidence=0.4,
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato... sono andato"
            )
        ],
    )

    assert data.corrections == []


def test_repetition_is_not_correction(validator):
    mistake = create_mistake(
        "ho andato",
        expression_start=0,
    )

    mistake.observed_correction = ObservedCorrection(
        kind=CorrectionKind.SELF,
        expression="ho andato",
        evidence=Evidence(
            message_id="message_1",
            source=EvidenceSource.TRANSCRIPT,
            quote="poi ho andato",
            confidence=0.95,
        ),
    )

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato, poi ho andato"
            )
        ],
    )

    assert data.corrections == []

    assert data.attempts[0].outcome == (
        AttemptOutcome.INCORRECT
    )


def create_assisted_mistake():
    mistake = create_mistake("ho andato")

    mistake.observed_correction = ObservedCorrection(
        kind=CorrectionKind.TUTOR_ASSISTED,
        expression="sono andato",
        evidence=Evidence(
            message_id="message_3",
            source=EvidenceSource.TRANSCRIPT,
            quote="sono andato",
            confidence=0.95,
        ),
        tutor_evidence=Evidence(
            message_id="message_2",
            source=EvidenceSource.TRANSCRIPT,
            quote="Devi dire sono andato",
            confidence=0.95,
        ),
    )

    return mistake


def test_verified_assisted_correction(validator):
    mistake = create_assisted_mistake()

    result = create_result(
        mistakes=[mistake],
        correct_usages=[
            create_correct_usage(
                "sono andato",
                message_id="message_3",
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message(
                "ho andato",
                message_id="message_1",
            ),
            create_message(
                "Devi dire sono andato",
                message_id="message_2",
                speaker="assistant",
            ),
            create_message(
                "sono andato",
                message_id="message_3",
            ),
        ],
    )

    assert len(data.corrections) == 1

    correction = data.corrections[0]

    assert correction.kind == (
        CorrectionKind.TUTOR_ASSISTED
    )

    topic = data.topic_statistics[0]

    assert topic.assisted_corrections == 1
    assert topic.self_corrections == 0
    assert topic.incorrect_uses == 1
    assert topic.correct_uses == 0


def test_assisted_correction_without_tutor(validator):
    mistake = create_assisted_mistake()

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato",
                message_id="message_1",
            ),
            create_message(
                "sono andato",
                message_id="message_3",
            ),
        ],
    )

    assert data.corrections == []


def test_tutor_did_not_provide_correction(validator):
    mistake = create_assisted_mistake()

    data = validator.validate(
        "session_1",
        create_result(mistakes=[mistake]),
        messages=[
            create_message(
                "ho andato",
                message_id="message_1",
            ),
            create_message(
                "Interessante!",
                message_id="message_2",
                speaker="assistant",
            ),
            create_message(
                "sono andato",
                message_id="message_3",
            ),
        ],
    )

    assert data.corrections == []


def test_conflicting_correction_claims(validator):
    first = add_self_correction(
        create_mistake(
            "ho andato",
            expression_start=0,
        )
    )

    second = add_self_correction(
        create_mistake(
            "ho andato",
            expression_start=11,
        )
    )

    data = validator.validate(
        "session_1",
        create_result(
            mistakes=[first, second]
        ),
        messages=[
            create_message(
                "ho andato, ho andato... sono andato"
            )
        ],
    )

    assert data.corrections == []
    assert len(data.attempts) == 2

    assert any(
        "Conflicting correction claims" in warning
        for warning in data.warnings
    )


def test_legacy_analysis_without_corrections(validator):
    result = create_result(
        mistakes=[
            create_mistake("ho andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.corrections == []
    assert data.topic_statistics[0].self_corrections == 0
    assert data.topic_statistics[0].assisted_corrections == 0


def test_no_mistake_self_correction_rate(validator):
    result = create_result(
        correct_usages=[
            create_correct_usage("sono andato")
        ],
    )

    data = validator.validate(
        "session_1",
        result,
        messages=[
            create_message("sono andato")
        ],
    )

    assert (
        data.topic_statistics[0].self_correction_rate
        is None
    )