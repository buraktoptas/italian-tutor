from types import SimpleNamespace

import pytest

from backend.models.analysis import (
    Evidence,
    EvidenceSource,
    ErrorCategory,
    Severity,
    Mistake,
    CorrectUsage,
    TopicAssessment,
    LearningPriority,
)
from backend.models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
)
from backend.services.learning_data_validator import (
    LearningDataValidator,
)


TOPIC_ID = "modal_verbs_infinitive"
TOPIC_NAME = "Verbi modali con infinito"


@pytest.fixture
def validator():
    return LearningDataValidator()


def create_evidence(
    expression,
    message_id="message_1",
    confidence=0.9,
):
    return Evidence(
        message_id=message_id,
        source=EvidenceSource.TRANSCRIPT,
        quote=expression,
        confidence=confidence,
    )


def create_mistake(
    expression="Devo essere farlo",
    topic_id=TOPIC_ID,
    category=ErrorCategory.GRAMMAR,
    severity=Severity.HIGH,
    confidence=0.9,
    transcription_error=False,
    message_id="message_1",
):
    return Mistake(
        category=category,
        severity=severity,
        topic_id=topic_id,
        topic_name=TOPIC_NAME,
        original=expression,
        corrected="Devo farlo",
        explanation_tr="Örnek açıklama.",
        evidence=create_evidence(
            expression,
            message_id,
            confidence,
        ),
        possible_transcription_error=(
            transcription_error
        ),
    )


def create_correct_usage(
    expression="Posso parlare",
    topic_id=TOPIC_ID,
    confidence=0.9,
    message_id="message_1",
):
    return CorrectUsage(
        topic_id=topic_id,
        topic_name=TOPIC_NAME,
        expression=expression,
        explanation_tr="Doğru kullanım.",
        evidence=create_evidence(
            expression,
            message_id,
            confidence,
        ),
    )


def create_assessment(
    correct=0,
    incorrect=0,
    uncertain=0,
    topic_id=TOPIC_ID,
):
    return TopicAssessment(
        topic_id=topic_id,
        topic_name=TOPIC_NAME,
        opportunities=(
            correct + incorrect + uncertain
        ),
        correct_uses=correct,
        incorrect_uses=incorrect,
        uncertain_uses=uncertain,
        explanation_tr="Örnek değerlendirme.",
    )


def create_priority(
    topic_id=TOPIC_ID,
    priority=1,
):
    return LearningPriority(
        topic_id=topic_id,
        topic_name=TOPIC_NAME,
        priority=priority,
        reason_tr="Örnek neden.",
        learning_objective_tr="Örnek hedef.",
    )


def create_result(
    mistakes=None,
    correct_usages=None,
    assessments=None,
    priorities=None,
):
    return SimpleNamespace(
        mistakes=mistakes or [],
        correct_usages=correct_usages or [],
        topic_assessments=assessments or [],
        learning_priorities=priorities or [],
    )


def test_confirmed_mistake(validator):
    outcome, reason = validator.classify_mistake(
        create_mistake()
    )

    assert outcome == AttemptOutcome.INCORRECT
    assert reason is None


def test_confirmed_correct_usage(validator):
    outcome, reason = (
        validator.classify_correct_usage(
            create_correct_usage()
        )
    )

    assert outcome == AttemptOutcome.CORRECT
    assert reason is None


def test_transcription_error(validator):
    outcome, reason = validator.classify_mistake(
        create_mistake(
            transcription_error=True
        )
    )

    assert outcome == AttemptOutcome.UNCERTAIN
    assert reason == "possible_transcription_error"


@pytest.mark.parametrize(
    "confidence",
    [0, 0.5, 0.74],
)
def test_low_confidence_mistake(
    validator,
    confidence,
):
    outcome, reason = validator.classify_mistake(
        create_mistake(confidence=confidence)
    )

    assert outcome == AttemptOutcome.UNCERTAIN
    assert reason == "low_confidence"


def test_confidence_threshold(validator):
    outcome, _ = validator.classify_mistake(
        create_mistake(confidence=0.75)
    )

    assert outcome == AttemptOutcome.INCORRECT


def test_low_confidence_correct_usage(validator):
    outcome, reason = (
        validator.classify_correct_usage(
            create_correct_usage(confidence=0.5)
        )
    )

    assert outcome == AttemptOutcome.UNCERTAIN
    assert reason == "low_confidence"


def test_stylistic_suggestion(validator):
    outcome, reason = validator.classify_mistake(
        create_mistake(
            severity=Severity.SUGGESTION
        )
    )

    assert outcome == AttemptOutcome.SUGGESTION
    assert reason == "stylistic_suggestion"


def test_unknown_mistake_topic(validator):
    outcome, reason = validator.classify_mistake(
        create_mistake(
            topic_id="unknown_topic"
        )
    )

    assert outcome == AttemptOutcome.UNVERIFIED
    assert reason == "unknown_topic"


def test_unknown_correct_usage_topic(validator):
    outcome, reason = (
        validator.classify_correct_usage(
            create_correct_usage(
                topic_id="unknown_topic"
            )
        )
    )

    assert outcome == AttemptOutcome.UNVERIFIED
    assert reason == "unknown_topic"


def test_incompatible_category(validator):
    outcome, reason = validator.classify_mistake(
        create_mistake(
            category=ErrorCategory.VOCABULARY
        )
    )

    assert outcome == AttemptOutcome.UNVERIFIED
    assert reason == "incompatible_category"


def test_attempt_source_reference(validator):
    result = create_result(
        mistakes=[create_mistake()],
        correct_usages=[create_correct_usage()],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.attempts[0].source == (
        ObservationSource.MISTAKE
    )

    assert data.attempts[0].source_index == 0

    assert data.attempts[1].source == (
        ObservationSource.CORRECT_USAGE
    )

    assert data.attempts[1].source_index == 0


def test_deterministic_attempt_ids(validator):
    result = create_result(
        mistakes=[create_mistake()]
    )

    first = validator.validate(
        "session_1",
        result,
    )

    second = validator.validate(
        "session_1",
        result,
    )

    assert (
        first.attempts[0].attempt_id
        == second.attempts[0].attempt_id
    )


def test_different_sessions_have_different_ids(
    validator,
):
    result = create_result(
        mistakes=[create_mistake()]
    )

    first = validator.validate(
        "session_1",
        result,
    )

    second = validator.validate(
        "session_2",
        result,
    )

    assert (
        first.attempts[0].attempt_id
        != second.attempts[0].attempt_id
    )


def test_duplicate_correct_usage(validator):
    result = create_result(
        correct_usages=[
            create_correct_usage(),
            create_correct_usage(),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1
    assert data.topic_statistics[0].correct_uses == 1

    assert any(
        "duplicate_observation" in warning
        for warning in data.warnings
    )


def test_duplicate_mistake(validator):
    result = create_result(
        mistakes=[
            create_mistake(),
            create_mistake(),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1
    assert data.topic_statistics[0].incorrect_uses == 1


def test_duplicate_keeps_higher_confidence(
    validator,
):
    result = create_result(
        correct_usages=[
            create_correct_usage(confidence=0.8),
            create_correct_usage(confidence=0.95),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1
    assert data.attempts[0].confidence == 0.95
    assert data.attempts[0].source_index == 1


def test_same_expression_different_messages(
    validator,
):
    result = create_result(
        correct_usages=[
            create_correct_usage(
                message_id="message_1"
            ),
            create_correct_usage(
                message_id="message_2"
            ),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 2
    assert data.topic_statistics[0].correct_uses == 2


def test_expression_normalization(validator):
    assert validator.normalize_expression(
        "  POSSO   parlare "
    ) == "posso parlare"

    assert validator.normalize_expression(
        "L’ITALIANO"
    ) == "l'italiano"


def test_conflicting_observations(validator):
    expression = "Posso parlare"

    result = create_result(
        mistakes=[
            create_mistake(expression=expression)
        ],
        correct_usages=[
            create_correct_usage(
                expression=expression
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNCERTAIN
    )

    assert data.attempts[0].reason == (
        "conflicting_observations"
    )

    assert data.topic_statistics[0].accuracy is None


def test_uncertain_duplicate(validator):
    result = create_result(
        mistakes=[
            create_mistake(),
            create_mistake(
                transcription_error=True
            ),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNCERTAIN
    )


def test_unverified_duplicate(validator):
    result = create_result(
        mistakes=[
            create_mistake(),
            create_mistake(
                category=ErrorCategory.VOCABULARY
            ),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNVERIFIED
    )


def test_correct_usage_and_suggestion(validator):
    expression = "Posso parlare"

    result = create_result(
        mistakes=[
            create_mistake(
                expression=expression,
                severity=Severity.SUGGESTION,
                confidence=0.99,
            )
        ],
        correct_usages=[
            create_correct_usage(
                expression=expression,
                confidence=0.8,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1

    assert data.attempts[0].outcome == (
        AttemptOutcome.CORRECT
    )

    assert data.attempts[0].confidence == 0.8


def test_incorrect_usage_and_suggestion(validator):
    result = create_result(
        mistakes=[
            create_mistake(),
            create_mistake(
                severity=Severity.SUGGESTION
            ),
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.attempts[0].outcome == (
        AttemptOutcome.UNCERTAIN
    )


def test_deterministic_statistics(validator):
    result = create_result(
        mistakes=[create_mistake()],
        correct_usages=[
            create_correct_usage("Posso parlare"),
            create_correct_usage("Posso fare"),
            create_correct_usage("Devo studiare"),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    topic = data.topic_statistics[0]

    assert topic.correct_uses == 3
    assert topic.incorrect_uses == 1
    assert topic.opportunities == 4
    assert topic.accuracy == 75.0


def test_unknown_topic_excluded_from_statistics(
    validator,
):
    result = create_result(
        mistakes=[
            create_mistake(
                topic_id="unknown_topic"
            )
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert len(data.attempts) == 1
    assert data.topic_statistics == []


def test_incompatible_category_excluded_from_accuracy(
    validator,
):
    result = create_result(
        mistakes=[
            create_mistake(
                category=ErrorCategory.VOCABULARY
            )
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    topic = data.topic_statistics[0]

    assert topic.unverified_uses == 1
    assert topic.incorrect_uses == 0
    assert topic.accuracy is None


def test_matching_reported_statistics(validator):
    result = create_result(
        mistakes=[create_mistake()],
        correct_usages=[create_correct_usage()],
        assessments=[
            create_assessment(
                correct=1,
                incorrect=1,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.warnings == []


def test_reported_count_mismatch(validator):
    result = create_result(
        mistakes=[create_mistake()],
        correct_usages=[create_correct_usage()],
        assessments=[
            create_assessment(
                correct=5,
                incorrect=1,
            )
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.topic_statistics[0].correct_uses == 1

    assert any(
        "Topic count mismatch" in warning
        for warning in data.warnings
    )


def test_reported_counts_without_evidence(validator):
    result = create_result(
        assessments=[
            create_assessment(correct=5)
        ]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.topic_statistics == []

    assert any(
        "No supporting observations" in warning
        for warning in data.warnings
    )


def test_missing_reported_assessment(validator):
    result = create_result(
        mistakes=[create_mistake()]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert any(
        "Missing reported assessment" in warning
        for warning in data.warnings
    )


def test_duplicate_reported_assessment(validator):
    result = create_result(
        correct_usages=[create_correct_usage()],
        assessments=[
            create_assessment(correct=1),
            create_assessment(correct=1),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert any(
        "Duplicate reported assessment" in warning
        for warning in data.warnings
    )


def test_supported_learning_priority(validator):
    result = create_result(
        mistakes=[create_mistake()],
        priorities=[create_priority()],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.eligible_priority_topic_ids == [
        TOPIC_ID
    ]


def test_unsupported_learning_priority(validator):
    result = create_result(
        priorities=[create_priority()]
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.eligible_priority_topic_ids == []

    assert any(
        "Unsupported learning priority" in warning
        for warning in data.warnings
    )


def test_uncertain_error_cannot_support_priority(
    validator,
):
    result = create_result(
        mistakes=[
            create_mistake(
                transcription_error=True
            )
        ],
        priorities=[create_priority()],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.eligible_priority_topic_ids == []


def test_suggestion_cannot_support_error_priority(
    validator,
):
    result = create_result(
        mistakes=[
            create_mistake(
                severity=Severity.SUGGESTION
            )
        ],
        priorities=[create_priority()],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.eligible_priority_topic_ids == []


def test_duplicate_learning_priority(validator):
    result = create_result(
        mistakes=[create_mistake()],
        priorities=[
            create_priority(),
            create_priority(),
        ],
    )

    data = validator.validate(
        "session_1",
        result,
    )

    assert data.eligible_priority_topic_ids == [
        TOPIC_ID
    ]

    assert any(
        "Duplicate learning priority" in warning
        for warning in data.warnings
    )


def test_empty_analysis(validator):
    data = validator.validate(
        "session_1",
        create_result(),
    )

    assert data.attempts == []
    assert data.topic_statistics == []
    assert data.eligible_priority_topic_ids == []
    assert data.warnings == []


def test_original_analysis_not_modified(validator):
    result = create_result(
        mistakes=[create_mistake()],
        assessments=[
            create_assessment(
                correct=10,
                incorrect=1,
            )
        ],
        priorities=[create_priority()],
    )

    original = result.topic_assessments[0].model_dump()

    validator.validate(
        "session_1",
        result,
    )

    assert (
        result.topic_assessments[0].model_dump()
        == original
    )

    assert len(result.mistakes) == 1
    assert len(result.learning_priorities) == 1