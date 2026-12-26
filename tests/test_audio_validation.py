from types import SimpleNamespace

import pytest

from backend.models.analysis import (
    Evidence,
    EvidenceSource,
    ErrorCategory,
)

from backend.services.audio_validation import (
    AudioValidator,
    AudioValidationError,
)

from backend.models.analysis import (
    Evidence,
    EvidenceSource,
    ErrorCategory,
    Severity,
)


@pytest.fixture
def validator():
    return AudioValidator()


@pytest.fixture
def messages():
    return [
        {
            "message_id": "user-1",
            "speaker": "user",
            "text": "Oggi ho fatto una passeggiata.",
        },
        {
            "message_id": "tutor-1",
            "speaker": "assistant",
            "text": "Dove sei andato?",
        },
    ]


@pytest.fixture
def user_messages(messages):
    return {
        message["message_id"]: message
        for message in messages
        if message["speaker"] == "user"
    }


@pytest.fixture
def evidence():
    return Evidence(
        message_id="user-1",
        source=EvidenceSource.BOTH,
        quote="fatto",
        audio_start_seconds=2.0,
        audio_end_seconds=3.0,
        confidence=0.9,
    )


@pytest.fixture
def mistake(evidence):
    return SimpleNamespace(
        category=ErrorCategory.PRONUNCIATION,
        topic_id="pronunciation_double_consonants",
        severity=Severity.MEDIUM,
        original="fatto",
        evidence=evidence,
        possible_transcription_error=False,
    )


@pytest.fixture
def pronunciation():
    return SimpleNamespace(
        score=70,
        estimated_level="B1",
        confidence=0.8,
    )


@pytest.fixture
def result(mistake, pronunciation):
    return SimpleNamespace(
        mistakes=[mistake],
        correct_usages=[],
        learning_priorities=[],
        topic_assessments=[],
        assessment=SimpleNamespace(
            pronunciation=pronunciation,
            fluency_metrics=SimpleNamespace(
                user_speaking_seconds=80,
                words_per_minute=100,
                filler_count=4,
                repetition_count=3,
                hesitation_count=2,
                self_correction_count=1,
            ),
        ),
    )


def test_valid_combined_evidence(
    validator,
    evidence,
    user_messages,
):
    validator.validate_evidence(
        evidence,
        user_messages,
        10,
    )


def test_valid_audio_only_evidence(
    validator,
    evidence,
    user_messages,
):
    evidence.source = EvidenceSource.AUDIO
    evidence.message_id = None
    evidence.quote = "fato"

    validator.validate_evidence(
        evidence,
        user_messages,
        10,
    )


def test_valid_transcript_evidence(
    validator,
    evidence,
    user_messages,
):
    evidence.source = EvidenceSource.TRANSCRIPT
    evidence.audio_start_seconds = None
    evidence.audio_end_seconds = None

    validator.validate_evidence(
        evidence,
        user_messages,
        10,
    )


def test_empty_quote_rejected(
    validator,
    evidence,
    user_messages,
):
    evidence.quote = " "

    with pytest.raises(
        AudioValidationError,
        match="quote is empty",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_invalid_message_id(
    validator,
    evidence,
    user_messages,
):
    evidence.message_id = "unknown"

    with pytest.raises(
        AudioValidationError,
        match="Invalid student message ID",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_tutor_message_rejected(
    validator,
    evidence,
    user_messages,
):
    evidence.message_id = "tutor-1"

    with pytest.raises(AudioValidationError):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_transcript_evidence_requires_message_id(
    validator,
    evidence,
    user_messages,
):
    evidence.message_id = None

    with pytest.raises(
        AudioValidationError,
        match="requires a message ID",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_invalid_transcript_quote(
    validator,
    evidence,
    user_messages,
):
    evidence.quote = "invented expression"

    with pytest.raises(
        AudioValidationError,
        match="not found in transcript",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_missing_audio_timestamps_allowed(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_start_seconds = None
    evidence.audio_end_seconds = None

    validator.validate_evidence(
        evidence,
        user_messages,
        10,
    )


def test_incomplete_timestamps_rejected(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_end_seconds = None

    with pytest.raises(
        AudioValidationError,
        match="Incomplete audio timestamps",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_negative_timestamp_rejected(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_start_seconds = -1

    with pytest.raises(
        AudioValidationError,
        match="Invalid audio timestamps",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_reversed_timestamps_rejected(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_start_seconds = 5
    evidence.audio_end_seconds = 3

    with pytest.raises(AudioValidationError):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_timestamp_exceeds_duration(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_end_seconds = 11

    with pytest.raises(
        AudioValidationError,
        match="exceeds recording duration",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_timestamp_at_duration_boundary(
    validator,
    evidence,
    user_messages,
):
    evidence.audio_end_seconds = 10

    validator.validate_evidence(
        evidence,
        user_messages,
        10,
    )


def test_transcript_cannot_have_audio_timestamps(
    validator,
    evidence,
    user_messages,
):
    evidence.source = EvidenceSource.TRANSCRIPT

    with pytest.raises(
        AudioValidationError,
        match="cannot have audio timestamps",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_valid_pronunciation_mistake(
    validator,
    mistake,
    user_messages,
):
    validator.validate_mistake(
        mistake,
        user_messages,
        10,
    )


def test_pronunciation_requires_audio(
    validator,
    mistake,
    user_messages,
):
    mistake.evidence.source = EvidenceSource.TRANSCRIPT
    mistake.evidence.audio_start_seconds = None
    mistake.evidence.audio_end_seconds = None

    with pytest.raises(
        AudioValidationError,
        match="requires audio evidence",
    ):
        validator.validate_mistake(
            mistake,
            user_messages,
            10,
        )


def test_low_pronunciation_confidence(
    validator,
    mistake,
    user_messages,
):
    mistake.evidence.confidence = 0.74

    with pytest.raises(
        AudioValidationError,
        match="confidence is too low",
    ):
        validator.validate_mistake(
            mistake,
            user_messages,
            10,
        )


def test_pronunciation_confidence_boundary(
    validator,
    mistake,
    user_messages,
):
    mistake.evidence.confidence = 0.75

    validator.validate_mistake(
        mistake,
        user_messages,
        10,
    )


def test_grammar_not_subject_to_pronunciation_threshold(
    validator,
    mistake,
    user_messages,
):
    mistake.category = ErrorCategory.GRAMMAR
    mistake.topic_id = "passato_prossimo_auxiliary"
    mistake.evidence.confidence = 0.6

    validator.validate_mistake(
        mistake,
        user_messages,
        10,
    )


def test_original_expression_not_in_evidence(
    validator,
    mistake,
    user_messages,
):
    mistake.original = "andato"

    with pytest.raises(
        AudioValidationError,
        match="Original expression not found",
    ):
        validator.validate_mistake(
            mistake,
            user_messages,
            10,
        )


def test_valid_correct_usage(
    validator,
    evidence,
    user_messages,
):
    usage = SimpleNamespace(
        topic_id="passato_prossimo_auxiliary",
        expression="fatto",
        evidence=evidence,
    )

    validator.validate_correct_usage(
        usage,
        user_messages,
        10,
    )


def test_invalid_correct_usage(
    validator,
    evidence,
    user_messages,
):
    usage = SimpleNamespace(
        topic_id="passato_prossimo_auxiliary",
        expression="andato",
        evidence=evidence,
    )

    with pytest.raises(
        AudioValidationError,
        match="Correct expression not found",
    ):
        validator.validate_correct_usage(
            usage,
            user_messages,
            10,
        )


def test_valid_pronunciation_assessment(
    validator,
    pronunciation,
):
    validator.validate_pronunciation_assessment(
        pronunciation
    )


def test_unavailable_pronunciation_allowed(
    validator,
    pronunciation,
):
    pronunciation.score = None
    pronunciation.estimated_level = None
    pronunciation.confidence = 0

    validator.validate_pronunciation_assessment(
        pronunciation
    )


def test_pronunciation_level_requires_score(
    validator,
    pronunciation,
):
    pronunciation.score = None

    with pytest.raises(
        AudioValidationError,
        match="level requires a score",
    ):
        validator.validate_pronunciation_assessment(
            pronunciation
        )


def test_unavailable_pronunciation_confidence(
    validator,
    pronunciation,
):
    pronunciation.score = None
    pronunciation.estimated_level = None

    with pytest.raises(
        AudioValidationError,
        match="requires zero confidence",
    ):
        validator.validate_pronunciation_assessment(
            pronunciation
        )


def test_pronunciation_score_requires_confidence(
    validator,
    pronunciation,
):
    pronunciation.confidence = 0

    with pytest.raises(
        AudioValidationError,
        match="requires positive confidence",
    ):
        validator.validate_pronunciation_assessment(
            pronunciation
        )


def test_local_metrics_override_model(
    validator,
    result,
):
    activity = {
        "detected_speech_seconds": 99.1,
        "words_per_minute": 63.52,
    }

    validator.apply_local_metrics(
        result,
        activity,
    )

    metrics = result.assessment.fluency_metrics

    assert metrics.user_speaking_seconds == 99.1
    assert metrics.words_per_minute == 63.52


def test_unavailable_local_metrics(
    validator,
    result,
):
    validator.apply_local_metrics(
        result,
        {},
    )

    metrics = result.assessment.fluency_metrics

    assert metrics.user_speaking_seconds is None
    assert metrics.words_per_minute is None


def test_other_fluency_metrics_preserved(
    validator,
    result,
):
    validator.apply_local_metrics(
        result,
        {
            "detected_speech_seconds": 99.1,
            "words_per_minute": 63.52,
        },
    )

    metrics = result.assessment.fluency_metrics

    assert metrics.filler_count == 4
    assert metrics.repetition_count == 3
    assert metrics.hesitation_count == 2
    assert metrics.self_correction_count == 1


def test_full_audio_validation(
    validator,
    result,
    messages,
):
    validated = validator.validate(
        result=result,
        messages=messages,
        duration_seconds=142.64,
        speech_activity={
            "detected_speech_seconds": 99.1,
            "words_per_minute": 63.52,
        },
    )

    assert validated is result

    assert (
        validated.assessment.fluency_metrics.words_per_minute
        == 63.52
    )


def test_invalid_recording_duration(
    validator,
    result,
    messages,
):
    with pytest.raises(
        AudioValidationError,
        match="Invalid audio recording duration",
    ):
        validator.validate(
            result=result,
            messages=messages,
            duration_seconds=0,
            speech_activity={},
        )


def test_full_validation_rejects_invalid_mistake(
    validator,
    result,
    messages,
):
    result.mistakes[0].evidence.confidence = 0.5

    with pytest.raises(AudioValidationError):
        validator.validate(
            result=result,
            messages=messages,
            duration_seconds=142.64,
            speech_activity={},
        )
        
@pytest.mark.parametrize(
    "duration",
    [float("nan"), float("inf"), float("-inf")],
)
def test_non_finite_recording_duration(
    validator,
    result,
    messages,
    duration,
):
    with pytest.raises(
        AudioValidationError,
        match="Invalid audio recording duration",
    ):
        validator.validate(
            result,
            messages,
            duration,
            {},
        )


@pytest.mark.parametrize(
    "timestamp",
    [float("nan"), float("inf"), float("-inf")],
)
def test_non_finite_audio_timestamp(
    validator,
    evidence,
    user_messages,
    timestamp,
):
    evidence.audio_end_seconds = timestamp

    with pytest.raises(
        AudioValidationError,
        match="Invalid audio timestamps",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


@pytest.mark.parametrize(
    "confidence",
    [float("nan"), float("inf"), -0.1, 1.1],
)
def test_invalid_evidence_confidence(
    validator,
    evidence,
    user_messages,
    confidence,
):
    evidence.confidence = confidence

    with pytest.raises(
        AudioValidationError,
        match="Invalid evidence confidence",
    ):
        validator.validate_evidence(
            evidence,
            user_messages,
            10,
        )


def test_empty_original_expression(
    validator,
    mistake,
    user_messages,
):
    mistake.original = ""

    with pytest.raises(
        AudioValidationError,
        match="Original expression not found",
    ):
        validator.validate_mistake(
            mistake,
            user_messages,
            10,
        )


def test_valid_pronunciation_correct_usage(
    validator,
    evidence,
    user_messages,
):
    usage = SimpleNamespace(
        topic_id="pronunciation_double_consonants",
        expression="fatto",
        evidence=evidence,
    )

    validator.validate_correct_usage(
        usage,
        user_messages,
        10,
    )


def test_pronunciation_correct_usage_requires_audio(
    validator,
    evidence,
    user_messages,
):
    evidence.source = EvidenceSource.TRANSCRIPT
    evidence.audio_start_seconds = None
    evidence.audio_end_seconds = None

    usage = SimpleNamespace(
        topic_id="pronunciation_double_consonants",
        expression="fatto",
        evidence=evidence,
    )

    with pytest.raises(
        AudioValidationError,
        match="Pronunciation requires audio evidence",
    ):
        validator.validate_correct_usage(
            usage,
            user_messages,
            10,
        )


def test_pronunciation_correct_usage_low_confidence(
    validator,
    evidence,
    user_messages,
):
    evidence.confidence = 0.5

    usage = SimpleNamespace(
        topic_id="pronunciation_double_consonants",
        expression="fatto",
        evidence=evidence,
    )

    with pytest.raises(
        AudioValidationError,
        match="Pronunciation confidence is too low",
    ):
        validator.validate_correct_usage(
            usage,
            user_messages,
            10,
        )


def test_empty_correct_expression(
    validator,
    evidence,
    user_messages,
):
    usage = SimpleNamespace(
        topic_id="present_tense",
        expression="",
        evidence=evidence,
    )

    with pytest.raises(
        AudioValidationError,
        match="Correct expression not found",
    ):
        validator.validate_correct_usage(
            usage,
            user_messages,
            10,
        )


@pytest.mark.parametrize(
    "score",
    [float("nan"), float("inf"), -1, 101],
)
def test_invalid_pronunciation_score(
    validator,
    pronunciation,
    score,
):
    pronunciation.score = score

    with pytest.raises(
        AudioValidationError,
        match="Invalid pronunciation score",
    ):
        validator.validate_pronunciation_assessment(
            pronunciation
        )


@pytest.mark.parametrize(
    "confidence",
    [float("nan"), float("inf"), -0.1, 1.1],
)
def test_invalid_pronunciation_assessment_confidence(
    validator,
    pronunciation,
    confidence,
):
    pronunciation.confidence = confidence

    with pytest.raises(
        AudioValidationError,
        match="Invalid pronunciation confidence",
    ):
        validator.validate_pronunciation_assessment(
            pronunciation
        )


def test_supported_pronunciation_priority(
    validator,
    result,
):
    result.learning_priorities = [
        SimpleNamespace(
            topic_id="pronunciation_double_consonants"
        )
    ]

    validator.validate_pronunciation_priorities(result)


def test_unsupported_pronunciation_priority(
    validator,
    result,
):
    result.learning_priorities = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress"
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="priority requires a confirmed mistake",
    ):
        validator.validate_pronunciation_priorities(
            result
        )


def test_uncertain_mistake_cannot_support_priority(
    validator,
    result,
):
    result.mistakes[0].possible_transcription_error = True

    result.learning_priorities = [
        SimpleNamespace(
            topic_id="pronunciation_double_consonants"
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="priority requires a confirmed mistake",
    ):
        validator.validate_pronunciation_priorities(
            result
        )


def test_suggestion_cannot_support_priority(
    validator,
    result,
):
    result.mistakes[0].severity = Severity.SUGGESTION

    result.learning_priorities = [
        SimpleNamespace(
            topic_id="pronunciation_double_consonants"
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="priority requires a confirmed mistake",
    ):
        validator.validate_pronunciation_priorities(
            result
        )


def test_grammar_priority_unaffected(
    validator,
    result,
):
    result.learning_priorities = [
        SimpleNamespace(
            topic_id="modal_verbs_infinitive"
        )
    ]

    validator.validate_pronunciation_priorities(result)


def test_supported_incorrect_pronunciation_uses(
    validator,
    result,
):
    result.topic_assessments = [
        SimpleNamespace(
            topic_id="pronunciation_double_consonants",
            correct_uses=0,
            incorrect_uses=1,
        )
    ]

    validator.validate_pronunciation_topic_assessments(
        result
    )


def test_unsupported_incorrect_pronunciation_uses(
    validator,
    result,
):
    result.topic_assessments = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress",
            correct_uses=0,
            incorrect_uses=1,
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="Incorrect pronunciation uses require evidence",
    ):
        validator.validate_pronunciation_topic_assessments(
            result
        )


def test_supported_correct_pronunciation_uses(
    validator,
    result,
    evidence,
):
    result.correct_usages = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress",
            expression="fatto",
            evidence=evidence,
        )
    ]

    result.topic_assessments = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress",
            correct_uses=1,
            incorrect_uses=0,
        )
    ]

    validator.validate_pronunciation_topic_assessments(
        result
    )


def test_unsupported_correct_pronunciation_uses(
    validator,
    result,
):
    result.topic_assessments = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress",
            correct_uses=1,
            incorrect_uses=0,
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="Correct pronunciation uses require evidence",
    ):
        validator.validate_pronunciation_topic_assessments(
            result
        )


def test_uncertain_pronunciation_uses_allowed(
    validator,
    result,
):
    result.topic_assessments = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress",
            correct_uses=0,
            incorrect_uses=0,
            uncertain_uses=1,
        )
    ]

    validator.validate_pronunciation_topic_assessments(
        result
    )


def test_pronunciation_score_without_mistakes_allowed(
    validator,
    result,
    messages,
):
    result.mistakes = []

    validated = validator.validate(
        result,
        messages,
        10,
        {},
    )

    assert validated.assessment.pronunciation.score == 70


def test_full_validation_rejects_unsupported_priority(
    validator,
    result,
    messages,
):
    result.learning_priorities = [
        SimpleNamespace(
            topic_id="pronunciation_word_stress"
        )
    ]

    with pytest.raises(
        AudioValidationError,
        match="priority requires a confirmed mistake",
    ):
        validator.validate(
            result,
            messages,
            10,
            {},
        )


def test_pronunciation_topic_cannot_bypass_audio_validation(
    validator,
    mistake,
    user_messages,
):
    mistake.category = ErrorCategory.GRAMMAR

    mistake.evidence.source = EvidenceSource.TRANSCRIPT
    mistake.evidence.audio_start_seconds = None
    mistake.evidence.audio_end_seconds = None

    with pytest.raises(
        AudioValidationError,
        match="Pronunciation requires audio evidence",
    ):
        validator.validate_mistake(
            mistake,
            user_messages,
            10,
        )