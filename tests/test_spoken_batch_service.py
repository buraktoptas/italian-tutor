from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.spoken_exercise import (
    SpokenExerciseAttempt,
    SpokenExerciseTask,
    SpokenRecording,
)
from backend.models.spoken_batch_review import (
    SpokenBatchReviewRecord,
    SpokenBatchReviewResult,
    SpokenBatchReviewItem,
)
from backend.models.spoken_review import (
    SpokenReviewRecord,
    SpokenReviewResult,
)
from backend.services.analysis_runner import (
    analysis_lock,
)
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
)
from backend.services.spoken_review_service import (
    SpokenReviewService,
)
from backend.services.spoken_batch_service import (
    SpokenBatchService,
)


@pytest.fixture
def attempts(tmp_path):
    attempts = []

    for word in [
        "sbagliare",
        "famiglia",
        "aglio",
        "scegliere",
        "figlio",
    ]:
        attempt_id = str(uuid4())

        (tmp_path / attempt_id).mkdir()

        attempts.append(
            SpokenExerciseAttempt(
                attempt_id=attempt_id,
                created_at=(
                    "2026-12-28T12:00:00+00:00"
                ),
                task=SpokenExerciseTask(
                    exercise_type="pronunciation",
                    prompt_it="Ripeti.",
                    instruction_tr="Tekrar et.",
                    reference_text_it=word,
                ),
                recording=SpokenRecording(
                    duration_seconds=2,
                    detected_speech_seconds=1,
                    file_size_bytes=64044,
                    segment_count=1,
                ),
            )
        )

    return attempts


@pytest.fixture
def attempt_ids(attempts):
    return [
        attempt.attempt_id
        for attempt in attempts
    ]


@pytest.fixture
def storage(
    tmp_path,
    attempts,
):
    storage = MagicMock()

    attempts_by_id = {
        attempt.attempt_id: attempt
        for attempt in attempts
    }

    storage.get_attempt.side_effect = (
        attempts_by_id.__getitem__
    )

    storage.get_attempt_path.side_effect = (
        lambda attempt_id:
        tmp_path / attempt_id
    )

    return storage


@pytest.fixture
def reviews(storage):
    return SpokenReviewService(
        storage=storage,
    )


def create_review(attempt_id):
    return SpokenReviewRecord(
        attempt_id=attempt_id,
        model="test-model",
        prompt_version="1.0",
        created_at=(
            "2026-12-28T12:00:00+00:00"
        ),
        result=SpokenReviewResult(
            status="assessed",
            confidence=0.9,
            pronunciation_score=85,
            task_fulfilled=True,
            feedback_tr="Başarılı.",
        ),
        usage={
            "total_token_count": 1000,
        },
    )


def create_batch(
    batch_id,
    attempt_ids,
):
    return SpokenBatchReviewRecord(
        batch_id=batch_id,
        model="test-model",
        prompt_version="1.0+batch-1.0",
        created_at=(
            "2026-12-28T12:00:00+00:00"
        ),
        result=SpokenBatchReviewResult(
            items=[
                SpokenBatchReviewItem(
                    attempt_id=attempt_id,
                    result=create_review(
                        attempt_id
                    ).result,
                )
                for attempt_id in attempt_ids
            ]
        ),
        usage={
            "total_token_count": 2000,
        },
    )


@pytest.fixture
def retry(attempt_ids):
    retry = MagicMock()

    retry.analyze.side_effect = (
        lambda batch_id: create_batch(
            batch_id,
            attempt_ids,
        )
    )

    return retry


@pytest.fixture
def service(
    storage,
    reviews,
    retry,
):
    return SpokenBatchService(
        storage=storage,
        reviews=reviews,
        retry_factory=MagicMock(
            return_value=retry
        ),
        reviewer_factory=MagicMock(),
    )


def test_successful_batch(
    service,
    attempt_ids,
):
    result = service.review_attempts(
        attempt_ids
    )

    assert result["requested_count"] == 5

    assert result["new_review_count"] == 5

    assert result["cached_count"] == 0

    assert result["batch_id"]

    assert len(result["reviews"]) == 5


def test_single_api_request(
    service,
    retry,
    attempt_ids,
):
    service.review_attempts(
        attempt_ids
    )

    retry.analyze.assert_called_once()


def test_batch_file_saved(
    service,
    tmp_path,
    attempt_ids,
):
    result = service.review_attempts(
        attempt_ids
    )

    path = (
        tmp_path
        / "_batches"
        / f'{result["batch_id"]}.json'
    )

    assert path.is_file()


def test_individual_review_available(
    service,
    reviews,
    attempt_ids,
):
    result = service.review_attempts(
        attempt_ids
    )

    for attempt_id in attempt_ids:
        record = reviews.get_review(
            attempt_id
        )

        assert record is not None

        assert (
            record.batch_id
            == result["batch_id"]
        )


def test_batch_usage_not_duplicated(
    service,
    attempt_ids,
):
    result = service.review_attempts(
        attempt_ids
    )

    assert (
        result["usage"]["total_token_count"]
        == 2000
    )

    assert all(
        item["usage"] == {}
        for item in result["reviews"]
    )


def test_cache_skips_batch_api(
    service,
    retry,
    attempt_ids,
):
    service.review_attempts(
        attempt_ids
    )

    result = service.review_attempts(
        attempt_ids
    )

    assert result["cached_count"] == 5

    assert result["new_review_count"] == 0

    assert result["usage"] == {}

    retry.analyze.assert_called_once()


def test_individual_review_skips_api_after_batch(
    service,
    reviews,
    retry,
    attempt_ids,
):
    service.review_attempts(
        attempt_ids
    )

    reviews.retry_factory = MagicMock()

    record = reviews.review_attempt(
        attempt_ids[0]
    )

    assert record.batch_id is not None

    reviews.retry_factory.assert_not_called()

    retry.analyze.assert_called_once()


def test_partial_cache(
    service,
    reviews,
    retry,
    attempt_ids,
):
    for attempt_id in attempt_ids[:2]:
        reviews.save_review(
            create_review(attempt_id)
        )

    retry.analyze.side_effect = (
        lambda batch_id: create_batch(
            batch_id,
            attempt_ids[2:],
        )
    )

    result = service.review_attempts(
        attempt_ids
    )

    assert result["cached_count"] == 2

    assert result["new_review_count"] == 3

    assert len(result["reviews"]) == 5

    retry.analyze.assert_called_once()


def test_one_pending_uses_single_review(
    service,
    reviews,
    retry,
    attempt_ids,
):
    for attempt_id in attempt_ids[:4]:
        reviews.save_review(
            create_review(attempt_id)
        )

    retry.analyze.side_effect = None

    retry.analyze.return_value = create_review(
        attempt_ids[4]
    )

    result = service.review_attempts(
        attempt_ids
    )

    assert result["cached_count"] == 4

    assert result["new_review_count"] == 1

    assert result["batch_id"] is None

    retry.analyze.assert_called_once_with(
        attempt_ids[4]
    )


@pytest.mark.parametrize(
    "count",
    [0, 1, 6],
)
def test_invalid_batch_size(
    service,
    count,
):
    with pytest.raises(
        ValueError,
        match="Invalid spoken batch size",
    ):
        service.review_attempts(
            [
                str(uuid4())
                for _ in range(count)
            ]
        )


def test_duplicate_ids_rejected(
    service,
    attempt_ids,
):
    with pytest.raises(
        ValueError,
        match="Duplicate spoken attempt IDs",
    ):
        service.review_attempts(
            [
                attempt_ids[0],
                attempt_ids[0],
            ]
        )


def test_non_pronunciation_rejected(
    service,
    attempts,
    attempt_ids,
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
        service.review_attempts(
            attempt_ids
        )


def test_failed_batch_not_saved(
    service,
    retry,
    tmp_path,
    attempt_ids,
):
    retry.analyze.side_effect = (
        TimeoutError()
    )

    with pytest.raises(TimeoutError):
        service.review_attempts(
            attempt_ids
        )

    assert not list(
        (tmp_path / "_batches").glob(
            "*.json"
        )
    )


def test_wrong_batch_id_rejected(
    service,
    retry,
    attempt_ids,
):
    retry.analyze.side_effect = (
        lambda _: create_batch(
            str(uuid4()),
            attempt_ids,
        )
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Spoken batch ID mismatch",
    ):
        service.review_attempts(
            attempt_ids
        )


def test_missing_batch_item_rejected(
    service,
    retry,
    attempt_ids,
):
    retry.analyze.side_effect = (
        lambda batch_id: create_batch(
            batch_id,
            attempt_ids[:3],
        )
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Spoken batch result mismatch",
    ):
        service.review_attempts(
            attempt_ids
        )


def test_shared_analysis_lock(
    service,
    attempt_ids,
):
    with analysis_lock:
        with pytest.raises(
            RuntimeError,
            match="Another AI task",
        ):
            service.review_attempts(
                attempt_ids
            )


def test_lock_released_after_failure(
    service,
    retry,
    attempt_ids,
):
    retry.analyze.side_effect = (
        TimeoutError()
    )

    with pytest.raises(TimeoutError):
        service.review_attempts(
            attempt_ids
        )

    assert not analysis_lock.locked()


def test_retry_closed(
    service,
    retry,
    attempt_ids,
):
    service.review_attempts(
        attempt_ids
    )

    retry.close.assert_called_once()


def test_results_preserve_order(
    service,
    attempt_ids,
):
    result = service.review_attempts(
        attempt_ids
    )

    assert [
        item["attempt_id"]
        for item in result["reviews"]
    ] == attempt_ids


def test_single_review_cannot_overwrite_batch(
    service,
    reviews,
    attempt_ids,
):
    service.review_attempts(
        attempt_ids
    )

    with pytest.raises(
        ValueError,
        match="already exists",
    ):
        reviews.save_review(
            create_review(
                attempt_ids[0]
            )
        )