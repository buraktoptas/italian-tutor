import base64

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.spoken_exercise import (
    SpokenExerciseAttempt,
    SpokenExerciseTask,
    SpokenRecording,
)
from backend.models.spoken_review import (
    SpokenReviewRecord,
)
from backend.routes import spoken
from backend.services.analysis_usage import (
    AnalysisQuotaError,
)
from backend.services.spoken_audio import (
    SpokenAudioError,
)


PREFIX = "/api/spoken"


@pytest.fixture
def attempt():
    return SpokenExerciseAttempt(
        attempt_id=str(uuid4()),
        created_at="2026-12-28T12:00:00+00:00",
        task=SpokenExerciseTask(
            exercise_type="pronunciation",
            prompt_it="Ripeti.",
            instruction_tr="Tekrar et.",
            reference_text_it="famiglia",
        ),
        recording=SpokenRecording(
            duration_seconds=2,
            detected_speech_seconds=1,
            file_size_bytes=64044,
            segment_count=1,
        ),
    )


@pytest.fixture
def record(attempt):
    return SpokenReviewRecord(
        attempt_id=attempt.attempt_id,
        model="test-model",
        prompt_version="1.0",
        created_at="2026-12-28T12:00:00+00:00",
        result={
            "status": "assessed",
            "confidence": 0.9,
            "pronunciation_score": 85,
            "feedback_tr": "Başarılı.",
        },
    )


@pytest.fixture
def storage(
    monkeypatch,
    attempt,
):
    storage = MagicMock()

    storage.list_attempts.return_value = [
        attempt
    ]

    storage.get_attempt.return_value = attempt

    storage.create_attempt.return_value = attempt

    monkeypatch.setattr(
        spoken,
        "spoken_exercise_storage",
        storage,
    )

    return storage


@pytest.fixture
def reviews(
    monkeypatch,
    record,
):
    service = MagicMock()

    service.get_review.return_value = record

    service.review_attempt.return_value = record

    monkeypatch.setattr(
        spoken,
        "spoken_review_service",
        service,
    )

    return service


@pytest.fixture
def batch(monkeypatch):
    service = MagicMock()

    service.review_attempts.return_value = {
        "requested_count": 2,
        "cached_count": 0,
        "new_review_count": 2,
        "usage": {},
        "reviews": [],
    }

    monkeypatch.setattr(
        spoken,
        "spoken_batch_service",
        service,
    )

    return service


@pytest.fixture
def memory(monkeypatch):
    service = MagicMock()

    service.get_summary.return_value = {
        "practice_attempt_count": 1,
        "finding_count": 0,
        "topics": [],
        "warnings": [],
    }

    monkeypatch.setattr(
        spoken,
        "pronunciation_memory",
        service,
    )

    return service


@pytest.fixture
def client(
    storage,
    reviews,
    batch,
    memory,
):
    app = FastAPI()

    app.include_router(
        spoken.router
    )

    return TestClient(app)


@pytest.fixture
def upload_payload(attempt):
    return {
        "task": attempt.task.model_dump(
            mode="json"
        ),
        "audio_base64": (
            base64.b64encode(
                b"test-audio"
            ).decode("ascii")
        ),
    }


def test_memory_endpoint(
    client,
    memory,
):
    response = client.get(
        f"{PREFIX}/memory"
    )

    assert response.status_code == 200

    assert (
        response.json()["practice_attempt_count"]
        == 1
    )

    memory.get_summary.assert_called_once()


def test_list_attempts(
    client,
    attempt,
):
    response = client.get(
        f"{PREFIX}/attempts"
    )

    assert response.status_code == 200

    assert len(response.json()) == 1

    assert (
        response.json()[0]["attempt_id"]
        == attempt.attempt_id
    )


def test_attempt_filter(
    client,
    storage,
):
    response = client.get(
        f"{PREFIX}/attempts",
        params={
            "exercise_type": "pronunciation"
        },
    )

    assert response.status_code == 200

    storage.list_attempts.assert_called_once_with(
        exercise_type="pronunciation"
    )


def test_invalid_filter(client):
    response = client.get(
        f"{PREFIX}/attempts",
        params={
            "exercise_type": "invalid"
        },
    )

    assert response.status_code == 422


def test_create_attempt(
    client,
    storage,
    attempt,
    upload_payload,
):
    def save(task, path):
        assert (
            path.read_bytes()
            == b"test-audio"
        )

        assert (
            task.reference_text_it
            == "famiglia"
        )

        return attempt

    storage.create_attempt.side_effect = save

    response = client.post(
        f"{PREFIX}/attempts",
        json=upload_payload,
    )

    assert response.status_code == 201

    assert (
        response.json()["attempt_id"]
        == attempt.attempt_id
    )


def test_invalid_base64(
    client,
    upload_payload,
):
    upload_payload["audio_base64"] = (
        "invalid!!!"
    )

    response = client.post(
        f"{PREFIX}/attempts",
        json=upload_payload,
    )

    assert response.status_code == 422


def test_invalid_request_body(client):
    response = client.post(
        f"{PREFIX}/attempts",
        content=b"invalid json",
    )

    assert response.status_code == 422


def test_request_size_limit(
    client,
    monkeypatch,
    upload_payload,
):
    monkeypatch.setattr(
        spoken,
        "MAX_REQUEST_BYTES",
        10,
    )

    response = client.post(
        f"{PREFIX}/attempts",
        json=upload_payload,
    )

    assert response.status_code == 413


def test_audio_size_limit(
    client,
    upload_payload,
):
    upload_payload["audio_base64"] = (
        base64.b64encode(
            bytes(600000)
        ).decode("ascii")
    )

    response = client.post(
        f"{PREFIX}/attempts",
        json=upload_payload,
    )

    assert response.status_code == 413


def test_insufficient_speech(
    client,
    storage,
    upload_payload,
):
    storage.create_attempt.side_effect = (
        SpokenAudioError(
            "Insufficient speech detected"
        )
    )

    response = client.post(
        f"{PREFIX}/attempts",
        json=upload_payload,
    )

    assert response.status_code == 422


def test_attempt_detail(
    client,
    attempt,
):
    response = client.get(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}"
    )

    assert response.status_code == 200

    assert (
        response.json()["review"]
        ["result"]["pronunciation_score"]
        == 85
    )


def test_attempt_without_review(
    client,
    reviews,
    attempt,
):
    reviews.get_review.return_value = None

    response = client.get(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}"
    )

    assert response.status_code == 200

    assert response.json()["review"] is None


def test_missing_attempt(
    client,
    storage,
):
    storage.get_attempt.side_effect = (
        ValueError(
            "Spoken attempt not found"
        )
    )

    response = client.get(
        f"{PREFIX}/attempts/{uuid4()}"
    )

    assert response.status_code == 404


def test_audio_endpoint(
    client,
    storage,
    attempt,
    tmp_path,
):
    path = tmp_path / "answer.wav"

    path.write_bytes(
        b"test-audio"
    )

    storage.get_audio_path.return_value = (
        path
    )

    response = client.get(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}/audio"
    )

    assert response.status_code == 200

    assert (
        response.headers["content-type"]
        == "audio/wav"
    )

    assert response.content == b"test-audio"


def test_single_review(
    client,
    reviews,
    attempt,
):
    response = client.post(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}/review"
    )

    assert response.status_code == 200

    reviews.review_attempt.assert_called_once_with(
        attempt.attempt_id
    )


def test_busy_ai_task(
    client,
    reviews,
    attempt,
):
    reviews.review_attempt.side_effect = (
        RuntimeError(
            "Another AI task is already running"
        )
    )

    response = client.post(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}/review"
    )

    assert response.status_code == 409


def test_quota_error(
    client,
    reviews,
    attempt,
):
    reviews.review_attempt.side_effect = (
        AnalysisQuotaError(
            "Quota exceeded"
        )
    )

    response = client.post(
        f"{PREFIX}/attempts/"
        f"{attempt.attempt_id}/review"
    )

    assert response.status_code == 429


def test_batch_review(
    client,
    batch,
):
    attempt_ids = [
        str(uuid4()),
        str(uuid4()),
    ]

    response = client.post(
        f"{PREFIX}/batch",
        json={
            "attempt_ids": attempt_ids,
        },
    )

    assert response.status_code == 200

    batch.review_attempts.assert_called_once_with(
        attempt_ids
    )


@pytest.mark.parametrize(
    "count",
    [0, 1, 6],
)
def test_invalid_batch_size(
    client,
    count,
):
    response = client.post(
        f"{PREFIX}/batch",
        json={
            "attempt_ids": [
                str(uuid4())
                for _ in range(count)
            ],
        },
    )

    assert response.status_code == 422