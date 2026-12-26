import pytest

from pydantic import ValidationError

from backend.models.analysis import (
    CEFRLevel,
    CorrectedMessage,
    ErrorCategory,
    Evidence,
    EvidenceSource,
    FluencyMetrics,
    LearningPriority,
    Mistake,
    Severity,
    SkillAssessment,
    TopicAssessment,
)


def create_evidence(**updates):
    data = {
        "message_id": "message-1",
        "source": "transcript",
        "quote": "devo essere farlo",
        "confidence": 0.95,
    }

    data.update(updates)

    return Evidence(**data)


def create_mistake(**updates):
    data = {
        "category": "grammar",
        "severity": "high",
        "topic_id": "modal_verbs_infinitive",
        "topic_name": "Verbi modali",
        "original": "devo essere farlo",
        "corrected": "devo farlo",
        "explanation_tr": (
            "Modal fiilden sonra mastar kullanılır."
        ),
        "evidence": create_evidence(),
    }

    data.update(updates)

    return Mistake(**data)


def test_create_evidence():
    evidence = create_evidence()

    assert evidence.message_id == "message-1"
    assert evidence.source == EvidenceSource.TRANSCRIPT
    assert evidence.confidence == 0.95


def test_invalid_confidence():
    with pytest.raises(ValidationError):
        create_evidence(confidence=1.5)


def test_negative_confidence():
    with pytest.raises(ValidationError):
        create_evidence(confidence=-0.1)


def test_valid_audio_range():
    evidence = create_evidence(
        source="audio",
        audio_start_seconds=10,
        audio_end_seconds=15,
    )

    assert evidence.audio_start_seconds == 10
    assert evidence.audio_end_seconds == 15


def test_invalid_audio_range():
    with pytest.raises(ValidationError):
        create_evidence(
            source="audio",
            audio_start_seconds=15,
            audio_end_seconds=10,
        )


def test_incomplete_audio_range():
    with pytest.raises(ValidationError):
        create_evidence(
            source="audio",
            audio_start_seconds=10,
        )


def test_negative_audio_timestamp():
    with pytest.raises(ValidationError):
        create_evidence(
            source="audio",
            audio_start_seconds=-1,
            audio_end_seconds=10,
        )


def test_create_mistake():
    mistake = create_mistake()

    assert mistake.category == ErrorCategory.GRAMMAR
    assert mistake.severity == Severity.HIGH
    assert mistake.corrected == "devo farlo"

    assert not mistake.possible_transcription_error


def test_invalid_error_category():
    with pytest.raises(ValidationError):
        create_mistake(
            category="unknown",
        )


def test_pronunciation_requires_audio():
    with pytest.raises(ValidationError):
        create_mistake(
            category="pronunciation",
        )


def test_pronunciation_with_audio():
    mistake = create_mistake(
        category="pronunciation",
        evidence=create_evidence(
            source="audio",
            audio_start_seconds=10,
            audio_end_seconds=12,
        ),
    )

    assert mistake.category == (
        ErrorCategory.PRONUNCIATION
    )


def test_possible_transcription_error():
    mistake = create_mistake(
        possible_transcription_error=True,
    )

    assert mistake.possible_transcription_error


def test_corrected_message():
    message = CorrectedMessage(
        message_id="message-1",
        original="Ieri ho andato al supermercato.",
        corrected="Ieri sono andato al supermercato.",
        natural="Ieri sono andato al supermercato.",
        meaning_preserved=True,
        confidence=0.98,
    )

    assert message.meaning_preserved

    assert message.original != message.corrected


def test_topic_assessment():
    assessment = TopicAssessment(
        topic_id="modal_verbs_infinitive",
        topic_name="Verbi modali",
        opportunities=5,
        correct_uses=3,
        incorrect_uses=1,
        uncertain_uses=1,
        explanation_tr="Üç doğru kullanım var.",
    )

    assert assessment.opportunities == 5
    assert assessment.correct_uses == 3


def test_invalid_topic_assessment():
    with pytest.raises(ValidationError):
        TopicAssessment(
            topic_id="modal_verbs_infinitive",
            topic_name="Verbi modali",
            opportunities=3,
            correct_uses=3,
            incorrect_uses=2,
            explanation_tr="Test",
        )


def test_skill_assessment():
    assessment = SkillAssessment(
        score=65,
        estimated_level="B1",
        confidence=0.7,
        explanation_tr="Temel yapılar kullanılabiliyor.",
    )

    assert assessment.score == 65

    assert assessment.estimated_level == CEFRLevel.B1


def test_invalid_skill_score():
    with pytest.raises(ValidationError):
        SkillAssessment(
            score=110,
            confidence=0.7,
            explanation_tr="Test",
        )


def test_unavailable_skill_assessment():
    assessment = SkillAssessment(
        confidence=0,
        explanation_tr="Ses verisi mevcut değil.",
    )

    assert assessment.score is None
    assert assessment.estimated_level is None


def test_empty_fluency_metrics():
    metrics = FluencyMetrics()

    assert metrics.words_per_minute is None
    assert metrics.user_speaking_seconds is None


def test_negative_fluency_metrics():
    with pytest.raises(ValidationError):
        FluencyMetrics(
            words_per_minute=-10,
        )


def test_learning_priority():
    priority = LearningPriority(
        topic_id="modal_verbs_infinitive",
        topic_name="Verbi modali",
        priority=1,
        reason_tr="Tekrarlanan hata.",
        learning_objective_tr=(
            "Modal fiillerden sonra mastar kullanmak."
        ),
        practice_examples_it=[
            "Devo studiare.",
            "Posso parlare.",
        ],
    )

    assert priority.priority == 1
    assert len(priority.practice_examples_it) == 2


def test_invalid_learning_priority():
    with pytest.raises(ValidationError):
        LearningPriority(
            topic_id="test",
            topic_name="Test",
            priority=6,
            reason_tr="Test",
            learning_objective_tr="Test",
        )