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
from backend.models.spoken_batch_review import (
    SpokenBatchReviewItem,
    SpokenBatchReviewResult,
)
from backend.models.spoken_review import (
    SpokenReviewStatus,
)
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
)
from backend.services.spoken_batch_reviewer import (
    SpokenBatchReviewer,
)


@pytest.fixture
def audio_path(tmp_path):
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

    return path


@pytest.fixture
def attempts(audio_path):
    return [
        SpokenExerciseAttempt(
            attempt_id=str(uuid4()),
            created_at=(
                "2026-12-28T12:00:00+00:00"
            ),
            task=SpokenExerciseTask(
                exercise_type="pronunciation",
                prompt_it="Ripeti la parola.",
                instruction_tr="Kelimeyi tekrar et.",
                reference_text_it=word,
            ),
            recording=SpokenRecording(
                duration_seconds=1,
                detected_speech_seconds=1,
                file_size_bytes=(
                    audio_path.stat().st_size
                ),
                segment_count=1,
            ),
        )
        for word in [
            "sbagliare",
            "famiglia",
        ]
    ]


@pytest.fixture
def reviewer(
    attempts,
    audio_path,
):
    storage = MagicMock()

    attempts_by_id = {
        attempt.attempt_id: attempt
        for attempt in attempts
    }

    storage.get_attempt.side_effect = (
        attempts_by_id.__getitem__
    )

    storage.get_audio_path.return_value = (
        audio_path
    )

    return SpokenBatchReviewer(
        attempt_ids=[
            attempt.attempt_id
            for attempt in attempts
        ],
        model="test-model",
        storage=storage,
        client=MagicMock(),
    )


@pytest.fixture
def batch_result(attempts):
    return SpokenBatchReviewResult(
        items=[
            SpokenBatchReviewItem(
                attempt_id=attempt.attempt_id,
                result={
                    "status": "assessed",
                    "confidence": 0.9,
                    "transcription_it": (
                        attempt.task.reference_text_it
                    ),
                    "pronunciation_score": 85,
                    "grammar_score": 90,
                    "task_fulfilled": True,
                    "feedback_tr": (
                        "Telaffuz anlaşılır."
                    ),
                },
            )
            for attempt in attempts
        ]
    )


@pytest.mark.parametrize(
    "count",
    [0, 1, 6],
)
def test_invalid_batch_size(count):
    with pytest.raises(
        ValueError,
        match="Invalid spoken batch size",
    ):
        SpokenBatchReviewer(
            attempt_ids=[
                str(uuid4())
                for _ in range(count)
            ],
            client=MagicMock(),
        )


def test_duplicate_attempt_ids():
    attempt_id = str(uuid4())

    with pytest.raises(
        ValueError,
        match="Duplicate spoken attempt IDs",
    ):
        SpokenBatchReviewer(
            attempt_ids=[
                attempt_id,
                attempt_id,
            ],
            client=MagicMock(),
        )


def test_get_attempts(
    reviewer,
    attempts,
):
    assert (
        reviewer.get_attempts()
        == attempts
    )


def test_non_pronunciation_rejected(
    reviewer,
    attempts,
):
    attempts[0].task = SpokenExerciseTask(
        exercise_type="oral_response",
        prompt_it="Come stai?",
        instruction_tr="Sesli cevapla.",
    )

    with pytest.raises(
        ValueError,
        match="requires pronunciation",
    ):
        reviewer.get_attempts()


def test_batch_contents(
    reviewer,
    attempts,
):
    contents = reviewer.prepare_batch_contents(
        attempts
    )

    assert len(contents) == 4

    for index, attempt in enumerate(
        attempts
    ):
        metadata = json.loads(
            contents[index * 2].text
        )

        audio = contents[
            index * 2 + 1
        ]

        assert (
            metadata["attempt_id"]
            == attempt.attempt_id
        )

        assert (
            metadata["task"]["reference_text_it"]
            == attempt.task.reference_text_it
        )

        assert (
            audio.inline_data.mime_type
            == "audio/wav"
        )


def test_batch_config(reviewer):
    config = reviewer.get_config()

    assert (
        config.response_mime_type
        == "application/json"
    )

    assert (
        "BATCH PRONUNCIATION ASSESSMENT"
        in config.system_instruction
    )


def test_validate_batch(
    reviewer,
    batch_result,
    attempts,
):
    result = reviewer.validate_batch_result(
        batch_result,
        attempts,
    )

    assert len(result.items) == 2

    for item in result.items:
        assert (
            item.result.pronunciation_score
            == 85
        )

        assert (
            item.result.grammar_score
            is None
        )


def test_unknown_attempt_result(
    reviewer,
    batch_result,
    attempts,
):
    batch_result.items[0].attempt_id = (
        str(uuid4())
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Unknown batch attempt ID",
    ):
        reviewer.validate_batch_result(
            batch_result,
            attempts,
        )


def test_duplicate_batch_result(
    reviewer,
    batch_result,
    attempts,
):
    batch_result.items[1].attempt_id = (
        batch_result.items[0].attempt_id
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Duplicate batch result",
    ):
        reviewer.validate_batch_result(
            batch_result,
            attempts,
        )


def test_missing_batch_result(
    reviewer,
    batch_result,
    attempts,
):
    additional_attempt = (
        attempts[0].model_copy(
            update={
                "attempt_id": str(uuid4()),
            }
        )
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Missing batch results",
    ):
        reviewer.validate_batch_result(
            batch_result,
            attempts + [
                additional_attempt
            ],
        )


def test_result_order_preserved(
    reviewer,
    batch_result,
    attempts,
):
    batch_result.items.reverse()

    validated = (
        reviewer.validate_batch_result(
            batch_result,
            attempts,
        )
    )

    assert [
        item.attempt_id
        for item in validated.items
    ] == [
        attempt.attempt_id
        for attempt in attempts
    ]


def test_independent_assessment(
    reviewer,
    batch_result,
    attempts,
):
    batch_result.items[
        0
    ].result.confidence = 0.3

    validated = (
        reviewer.validate_batch_result(
            batch_result,
            attempts,
        )
    )

    assert (
        validated.items[0].result.status
        == SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    assert (
        validated.items[0].result.pronunciation_score
        is None
    )

    assert (
        validated.items[1].result.status
        == SpokenReviewStatus.ASSESSED
    )

    assert (
        validated.items[1].result.pronunciation_score
        == 85
    )


def test_successful_batch_review(
    reviewer,
    batch_result,
):
    response = MagicMock()

    response.text = (
        batch_result.model_dump_json()
    )

    response.usage_metadata.model_dump.return_value = {
        "prompt_token_count": 1400,
        "total_token_count": 2200,
    }

    reviewer.client.models.generate_content.return_value = (
        response
    )

    batch_id = str(uuid4())

    record = reviewer.analyze(
        batch_id
    )

    assert record.batch_id == batch_id

    assert record.model == "test-model"

    assert len(record.result.items) == 2

    assert (
        record.usage["total_token_count"]
        == 2200
    )

    reviewer.client.models.generate_content.assert_called_once()


def test_empty_batch_response(
    reviewer,
):
    response = MagicMock()

    response.text = ""

    reviewer.client.models.generate_content.return_value = (
        response
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Empty spoken batch response",
    ):
        reviewer.analyze(
            str(uuid4())
        )


def test_client_closed(
    reviewer,
):
    reviewer.close()

    reviewer.client.close.assert_called_once()
    
def test_simplified_batch_schema(reviewer):
    schema = (
        reviewer.get_config()
        .response_json_schema
    )

    properties = (
        schema["properties"]
        ["items"]["items"]
        ["properties"]["result"]
        ["properties"]
    )

    assert "pronunciation_score" in properties

    assert "grammar_score" not in properties

    assert "vocabulary_score" not in properties

    assert "fluency_score" not in properties


def test_schema_has_no_complex_constraints(
    reviewer,
):
    schema = (
        reviewer.get_config()
        .response_json_schema
    )

    serialized = json.dumps(schema)

    for constraint in [
        "maxItems",
        "minItems",
        "minimum",
        "maximum",
        "anyOf",
        "$ref",
        "$defs",
    ]:
        assert (
            constraint
            not in serialized
        )
        
