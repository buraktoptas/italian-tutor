import json

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from google.genai import errors

from backend.models.spoken_review import (
    SpokenReviewRecord,
    SpokenReviewStatus,
)
from backend.services.analysis_retry import (
    AnalysisRetry,
)
from backend.services.analysis_runner import (
    analysis_lock,
)
from backend.services.spoken_review_service import (
    SpokenReviewService,
)


@pytest.fixture
def attempt_id():
    return str(uuid4())


@pytest.fixture
def storage(
    tmp_path,
    attempt_id,
):
    directory = tmp_path / attempt_id

    directory.mkdir()

    storage = MagicMock()

    storage.get_attempt_path.return_value = (
        directory
    )

    return storage


@pytest.fixture
def record(attempt_id):
    return SpokenReviewRecord(
        attempt_id=attempt_id,
        model="primary-model",
        prompt_version="1.0",
        created_at="2026-12-28T12:00:00+00:00",
        result={
            "status": "assessed",
            "confidence": 0.9,
            "transcription_it": "sbagliare",
            "pronunciation_score": 85,
            "task_fulfilled": True,
            "feedback_tr": (
                "Telaffuz anlaşılır."
            ),
        },
        usage={
            "prompt_token_count": 700,
            "total_token_count": 1000,
        },
    )


@pytest.fixture
def retry(record):
    retry = MagicMock()

    retry.analyze.return_value = record

    return retry


@pytest.fixture
def service(
    storage,
    retry,
):
    return SpokenReviewService(
        storage=storage,
        retry_factory=MagicMock(
            return_value=retry
        ),
        reviewer_factory=MagicMock(),
    )


def test_review_path(
    service,
    attempt_id,
):
    path = service.get_review_path(
        attempt_id
    )

    assert path.name == "review.json"


def test_no_review_available(
    service,
    attempt_id,
):
    assert (
        service.get_review(attempt_id)
        is None
    )


def test_save_review(
    service,
    record,
    attempt_id,
):
    service.save_review(record)

    assert (
        service.get_review_path(
            attempt_id
        ).is_file()
    )


def test_read_saved_review(
    service,
    record,
    attempt_id,
):
    service.save_review(record)

    assert (
        service.get_review(attempt_id)
        == record
    )


def test_duplicate_review_rejected(
    service,
    record,
):
    service.save_review(record)

    with pytest.raises(
        ValueError,
        match="already exists",
    ):
        service.save_review(record)


def test_successful_review(
    service,
    retry,
    record,
    attempt_id,
):
    result = service.review_attempt(
        attempt_id
    )

    assert result == record

    retry.analyze.assert_called_once_with(
        attempt_id
    )

    assert (
        service.get_review(attempt_id)
        == record
    )


def test_cached_review_skips_api(
    service,
    record,
    attempt_id,
):
    service.save_review(record)

    result = service.review_attempt(
        attempt_id
    )

    assert result == record

    service.retry_factory.assert_not_called()


def test_repeated_review_uses_cache(
    service,
    retry,
    attempt_id,
):
    first = service.review_attempt(
        attempt_id
    )

    second = service.review_attempt(
        attempt_id
    )

    assert first == second

    retry.analyze.assert_called_once()


def test_failed_review_not_saved(
    service,
    retry,
    attempt_id,
):
    retry.analyze.side_effect = (
        TimeoutError("API timeout")
    )

    with pytest.raises(TimeoutError):
        service.review_attempt(
            attempt_id
        )

    assert (
        service.get_review(
            attempt_id
        )
        is None
    )


def test_failed_review_can_be_retried(
    service,
    retry,
    record,
    attempt_id,
):
    retry.analyze.side_effect = [
        TimeoutError(),
        record,
    ]

    with pytest.raises(TimeoutError):
        service.review_attempt(
            attempt_id
        )

    result = service.review_attempt(
        attempt_id
    )

    assert result == record


def test_retry_client_closed(
    service,
    retry,
    attempt_id,
):
    service.review_attempt(
        attempt_id
    )

    retry.close.assert_called_once()


def test_retry_closed_after_error(
    service,
    retry,
    attempt_id,
):
    retry.analyze.side_effect = (
        RuntimeError("Unexpected error")
    )

    with pytest.raises(RuntimeError):
        service.review_attempt(
            attempt_id
        )

    retry.close.assert_called_once()


def test_close_failure_does_not_discard_review(
    service,
    retry,
    record,
    attempt_id,
):
    retry.close.side_effect = (
        RuntimeError("Close failed")
    )

    assert (
        service.review_attempt(attempt_id)
        == record
    )


def test_concurrent_ai_task_rejected(
    service,
    attempt_id,
):
    with analysis_lock:
        with pytest.raises(
            RuntimeError,
            match="Another AI task",
        ):
            service.review_attempt(
                attempt_id
            )

    service.retry_factory.assert_not_called()


def test_lock_released_after_success(
    service,
    attempt_id,
):
    service.review_attempt(
        attempt_id
    )

    assert not analysis_lock.locked()


def test_lock_released_after_failure(
    service,
    retry,
    attempt_id,
):
    retry.analyze.side_effect = (
        ValueError("Invalid response")
    )

    with pytest.raises(ValueError):
        service.review_attempt(
            attempt_id
        )

    assert not analysis_lock.locked()


def test_review_attempt_mismatch(
    service,
    retry,
    record,
    attempt_id,
):
    retry.analyze.return_value = (
        record.model_copy(
            update={
                "attempt_id": str(uuid4()),
            }
        )
    )

    with pytest.raises(
        ValueError,
        match="Spoken review attempt mismatch",
    ):
        service.review_attempt(
            attempt_id
        )

    assert (
        service.get_review(attempt_id)
        is None
    )


def test_stored_review_mismatch(
    service,
    record,
    attempt_id,
):
    service.save_review(record)

    path = service.get_review_path(
        attempt_id
    )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    data["attempt_id"] = str(uuid4())

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Stored spoken review mismatch",
    ):
        service.get_review(attempt_id)


def test_pending_status(
    service,
    attempt_id,
):
    status = service.get_status(
        attempt_id
    )

    assert status["status"] == "pending"

    assert not status["review_available"]

    assert status["model"] is None


def test_assessed_status(
    service,
    record,
    attempt_id,
):
    service.save_review(record)

    status = service.get_status(
        attempt_id
    )

    assert status["status"] == "assessed"

    assert status["review_available"]

    assert status["model"] == record.model

    assert status["usage"] == record.usage


def test_insufficient_evidence_cached(
    service,
    record,
    attempt_id,
):
    record.result.status = (
        SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    record.result.pronunciation_score = None

    record.result.task_fulfilled = None

    service.save_review(record)

    result = service.review_attempt(
        attempt_id
    )

    assert (
        result.result.status
        == SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    service.retry_factory.assert_not_called()


def test_reviewer_factory_arguments(
    service,
    attempt_id,
):
    service.review_attempt(
        attempt_id
    )

    factory = (
        service.retry_factory
        .call_args.kwargs["analyzer_factory"]
    )

    factory("fallback-model")

    service.reviewer_factory.assert_called_once_with(
        model="fallback-model",
        storage=service.storage,
    )


def test_missing_attempt(
    service,
    storage,
    attempt_id,
):
    storage.get_attempt.side_effect = (
        ValueError("Spoken attempt not found")
    )

    with pytest.raises(
        ValueError,
        match="Spoken attempt not found",
    ):
        service.review_attempt(
            attempt_id
        )

    service.retry_factory.assert_not_called()


def test_real_retry_fallback(
    storage,
    record,
    attempt_id,
):
    primary = MagicMock()

    primary.analyze.side_effect = (
        errors.ServerError(
            503,
            {
                "error": {
                    "code": 503,
                    "message": "Unavailable",
                }
            },
        )
    )

    fallback = MagicMock()

    fallback.analyze.return_value = (
        record.model_copy(
            update={
                "model": "fallback-model",
            }
        )
    )

    reviewer_factory = MagicMock(
        side_effect=[
            primary,
            fallback,
        ]
    )

    def retry_factory(analyzer_factory):
        retry = AnalysisRetry(
            analyzer_factory=analyzer_factory,
            sleep=MagicMock(),
            usage=MagicMock(),
        )

        retry.models = [
            "primary-model",
            "fallback-model",
        ]

        return retry

    service = SpokenReviewService(
        storage=storage,
        retry_factory=retry_factory,
        reviewer_factory=reviewer_factory,
    )

    result = service.review_attempt(
        attempt_id
    )

    assert result.model == "fallback-model"

    primary.analyze.assert_called_once_with(
        attempt_id
    )

    fallback.analyze.assert_called_once_with(
        attempt_id
    )

    assert (
        service.get_review(attempt_id)
        == result
    )