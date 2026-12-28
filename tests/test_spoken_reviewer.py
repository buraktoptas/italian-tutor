import json
import wave

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.spoken_exercise import (
    SpokenExerciseAttempt,
    SpokenExerciseTask,
    SpokenRecording,
)
from backend.models.spoken_review import (
    PronunciationFinding,
    SpokenReviewResult,
    SpokenReviewStatus,
)
from backend.prompts.spoken_review import (
    SPOKEN_REVIEW_PROMPT,
)
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
)
from backend.services.spoken_audio import (
    SpokenAudioError,
)
from backend.services.spoken_reviewer import (
    SpokenReviewer,
)


@pytest.fixture
def pronunciation_task():
    return SpokenExerciseTask(
        exercise_type="pronunciation",
        prompt_it="Ripeti la parola.",
        instruction_tr="Kelimeyi tekrar et.",
        reference_text_it="sbagliare",
    )


@pytest.fixture
def shadowing_task():
    return SpokenExerciseTask(
        exercise_type="shadowing",
        prompt_it="Ascolta e ripeti.",
        instruction_tr="Dinle ve tekrar et.",
        reference_text_it=(
            "Non avere paura di sbagliare."
        ),
    )


@pytest.fixture
def oral_task():
    return SpokenExerciseTask(
        exercise_type="oral_response",
        prompt_it="Cosa fai nel tempo libero?",
        instruction_tr="Sesli cevapla.",
    )


@pytest.fixture
def result():
    return SpokenReviewResult(
        status="assessed",
        confidence=0.95,
        transcription_it="sbagliare",
        pronunciation_score=80,
        rhythm_score=75,
        fluency_score=70,
        grammar_score=85,
        vocabulary_score=80,
        task_fulfilled=True,
        corrected_answer_it="sbagliare",
        natural_alternative_it="fare un errore",
        feedback_tr="Genel olarak anlaşılır.",
        pronunciation_findings=[
            PronunciationFinding(
                word_it="sbagliare",
                issue_tr="Sesletim çalışılabilir.",
                practice_it="sbagliare",
                confidence=0.9,
            )
        ],
    )


@pytest.fixture
def reviewer(
    tmp_path,
    pronunciation_task,
):
    path = tmp_path / "answer.wav"

    with wave.open(
        str(path),
        "wb",
    ) as audio:
        audio.setnchannels(1)

        audio.setsampwidth(2)

        audio.setframerate(16000)

        audio.writeframes(
            b"\x01\x00" * 16000
        )

    attempt = SpokenExerciseAttempt(
        attempt_id=str(uuid4()),
        created_at="2026-12-28T12:00:00+00:00",
        task=pronunciation_task,
        recording=SpokenRecording(
            duration_seconds=1,
            detected_speech_seconds=1,
            file_size_bytes=(
                path.stat().st_size
            ),
            segment_count=1,
        ),
    )

    storage = MagicMock()

    storage.get_attempt.return_value = attempt

    storage.get_audio_path.return_value = path

    return SpokenReviewer(
        model="test-model",
        storage=storage,
        client=MagicMock(),
    )


def test_review_config(reviewer):
    config = reviewer.get_config()

    assert (
        config.system_instruction
        == SPOKEN_REVIEW_PROMPT
    )

    assert (
        config.response_mime_type
        == "application/json"
    )


def test_prepare_input(reviewer):
    attempt = (
        reviewer.storage.get_attempt.return_value
    )

    data = reviewer.prepare_input(
        attempt
    )

    assert (
        data["task"]["exercise_type"]
        == "pronunciation"
    )

    assert (
        data["task"]["reference_text_it"]
        == "sbagliare"
    )

    assert (
        data["recording"]["duration_seconds"]
        == 1
    )


def test_prepare_audio_contents(reviewer):
    attempt = (
        reviewer.storage.get_attempt.return_value
    )

    contents = reviewer.prepare_contents(
        attempt
    )

    assert len(contents) == 2

    assert (
        contents[1].inline_data.mime_type
        == "audio/wav"
    )

    assert (
        json.loads(contents[0].text)
        ["task"]["reference_text_it"]
        == "sbagliare"
    )


def test_audio_size_mismatch(reviewer):
    attempt = (
        reviewer.storage.get_attempt.return_value
    )

    attempt.recording.file_size_bytes += 1

    with pytest.raises(
        SpokenAudioError,
        match="size mismatch",
    ):
        reviewer.prepare_contents(
            attempt
        )


def test_pronunciation_excludes_other_skills(
    reviewer,
    result,
    pronunciation_task,
):
    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert validated.pronunciation_score == 80

    assert validated.grammar_score is None

    assert validated.vocabulary_score is None

    assert validated.fluency_score is None

    assert validated.corrected_answer_it is None

    assert validated.natural_alternative_it is None


def test_shadowing_assessment(
    reviewer,
    result,
    shadowing_task,
):
    validated = reviewer.validate_result(
        result,
        shadowing_task,
    )

    assert validated.pronunciation_score == 80

    assert validated.fluency_score == 70

    assert validated.grammar_score is None

    assert validated.vocabulary_score is None


def test_oral_response_assessment(
    reviewer,
    result,
    oral_task,
):
    validated = reviewer.validate_result(
        result,
        oral_task,
    )

    assert validated.grammar_score == 85

    assert validated.vocabulary_score == 80

    assert validated.fluency_score == 70


def test_low_confidence(
    reviewer,
    result,
    pronunciation_task,
):
    result.confidence = 0.5

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert (
        validated.status
        == SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    assert validated.pronunciation_score is None

    assert validated.pronunciation_findings == []

    assert validated.task_fulfilled is None


def test_insufficient_evidence(
    reviewer,
    result,
    pronunciation_task,
):
    result.status = (
        SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert validated.pronunciation_score is None

    assert validated.rhythm_score is None

    assert validated.task_fulfilled is None


def test_low_confidence_finding_removed(
    reviewer,
    result,
    pronunciation_task,
):
    result.pronunciation_findings[
        0
    ].confidence = 0.4

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert validated.pronunciation_findings == []


def test_unrelated_finding_removed(
    reviewer,
    result,
    pronunciation_task,
):
    result.pronunciation_findings[
        0
    ].word_it = "ragazzo"

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert validated.pronunciation_findings == []


def test_valid_finding_preserved(
    reviewer,
    result,
    pronunciation_task,
):
    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert len(
        validated.pronunciation_findings
    ) == 1


def test_duplicate_findings_removed(
    reviewer,
    result,
    pronunciation_task,
):
    result.pronunciation_findings.append(
        result.pronunciation_findings[0]
    )

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert len(
        validated.pronunciation_findings
    ) == 1


def test_partial_word_not_accepted(
    reviewer,
):
    assert not reviewer.contains_expression(
        "casa",
        "casale",
    )


def test_case_insensitive_expression(
    reviewer,
):
    assert reviewer.contains_expression(
        "SBAGLIARE",
        "Non avere paura di sbagliare.",
    )


def test_apostrophe_normalization(
    reviewer,
):
    assert reviewer.contains_expression(
        "l'italiano",
        "Studio l’italiano.",
    )


def test_no_assessment_available(
    reviewer,
    pronunciation_task,
):
    result = SpokenReviewResult(
        status="assessed",
        confidence=0.9,
        feedback_tr="Sonuç yok.",
    )

    validated = reviewer.validate_result(
        result,
        pronunciation_task,
    )

    assert (
        validated.status
        == SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )


def test_successful_analysis(
    reviewer,
    result,
):
    response = MagicMock()

    response.text = result.model_dump_json()

    response.usage_metadata.model_dump.return_value = {
        "prompt_token_count": 700,
        "candidates_token_count": 200,
    }

    reviewer.client.models.generate_content.return_value = (
        response
    )

    attempt = (
        reviewer.storage.get_attempt.return_value
    )

    record = reviewer.analyze(
        attempt.attempt_id
    )

    assert record.attempt_id == attempt.attempt_id

    assert record.model == "test-model"

    assert record.result.pronunciation_score == 80

    assert record.result.grammar_score is None

    assert record.usage["prompt_token_count"] == 700

    reviewer.client.models.generate_content.assert_called_once()


def test_empty_response(reviewer):
    response = MagicMock()

    response.text = ""

    reviewer.client.models.generate_content.return_value = (
        response
    )

    attempt = (
        reviewer.storage.get_attempt.return_value
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Empty spoken review response",
    ):
        reviewer.analyze(
            attempt.attempt_id
        )


def test_client_closed(reviewer):
    reviewer.close()

    reviewer.client.close.assert_called_once()