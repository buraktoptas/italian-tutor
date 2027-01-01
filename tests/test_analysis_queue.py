from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from backend.services.analysis_queue import AnalysisQueue
from backend.services.analysis_runner import analysis_lock
from backend.services.analysis_storage import AnalysisStorage
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def analysis_store(storage):
    return AnalysisStorage(storage)


@pytest.fixture
def clock():
    return MagicMock(
        return_value=datetime(
            2026, 12, 25, 18, 0,
            tzinfo=timezone.utc,
        )
    )


@pytest.fixture
def runner():
    return MagicMock()


@pytest.fixture
def usage():
    instance = MagicMock()

    instance.get_all_usage.return_value = [
        {
            "model": "primary-model",
            "can_request": True,
        }
    ]

    return instance


@pytest.fixture
def queue(
    storage,
    analysis_store,
    runner,
    usage,
    clock,
):
    instance = AnalysisQueue(
        storage=storage,
        analysis_store=analysis_store,
        runner=runner,
        usage=usage,
        clock=clock,
    )

    instance.retry_delay = 900
    instance.max_attempts = 3

    return instance


def create_session(
    storage,
    status="completed",
    analysis_status="pending",
    student_message=True,
    started_at=None,
):
    session_id = storage.create_session()

    messages = [
        {
            "message_id": "tutor-1",
            "speaker": "assistant",
            "text": "Come stai?",
        }
    ]

    if student_message:
        messages.extend(
            [
                {
                    "message_id": "user-1",
                    "speaker": "user",
                    "text": "Sto bene, grazie.",
                },
                {
                    "message_id": "tutor-2",
                    "speaker": "assistant",
                    "text": "Cosa hai fatto oggi?",
                },
                {
                    "message_id": "user-2",
                    "speaker": "user",
                    "text": "Ho fatto una passeggiata.",
                },
            ]
        )

    storage.save_transcript(
        session_id,
        messages,
    )

    if status != "in_progress":
        storage.finish_session(
            session_id,
            duration_seconds=120,
            status=status,
        )

    updates = {
        "analysis_status": analysis_status,
    }

    if started_at:
        updates["started_at"] = started_at

    storage.update_metadata(
        session_id,
        updates,
    )

    return session_id


def mark_failed(
    storage,
    session_id,
    failed_at,
    retryable=True,
    attempts=1,
):
    storage.update_metadata(
        session_id,
        {
            "analysis_status": "failed",
            "analysis_attempts": attempts,
            "analysis_failed_at": failed_at.isoformat(),
            "analysis_error": {
                "type": "server_unavailable",
                "message": "Test error",
                "retryable": retryable,
            },
        },
    )


def test_pending_session_eligible(queue, storage):
    session_id = create_session(storage)

    metadata = storage.get_metadata(session_id)

    assert queue.is_eligible(metadata)


def test_active_session_not_eligible(queue, storage):
    session_id = create_session(
        storage,
        status="in_progress",
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_completed_analysis_not_eligible(queue, storage):
    session_id = create_session(
        storage,
        analysis_status="completed",
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_processing_analysis_not_eligible(queue, storage):
    session_id = create_session(
        storage,
        analysis_status="processing",
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_empty_student_transcript_not_eligible(
    queue,
    storage,
):
    session_id = create_session(
        storage,
        student_message=False,
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_interrupted_conversation_eligible(queue, storage):
    session_id = create_session(
        storage,
        status="interrupted",
    )

    metadata = storage.get_metadata(session_id)

    assert queue.is_eligible(metadata)


def test_failed_analysis_waits_for_retry(
    queue,
    storage,
    clock,
):
    session_id = create_session(storage)

    mark_failed(
        storage,
        session_id,
        failed_at=clock.return_value,
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_failed_analysis_retry_due(
    queue,
    storage,
    clock,
):
    session_id = create_session(storage)

    mark_failed(
        storage,
        session_id,
        failed_at=(
            clock.return_value
            - timedelta(minutes=16)
        ),
    )

    metadata = storage.get_metadata(session_id)

    assert queue.is_eligible(metadata)


def test_non_retryable_error_not_eligible(
    queue,
    storage,
    clock,
):
    session_id = create_session(storage)

    mark_failed(
        storage,
        session_id,
        failed_at=(
            clock.return_value
            - timedelta(hours=1)
        ),
        retryable=False,
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_maximum_attempts_reached(
    queue,
    storage,
    clock,
):
    session_id = create_session(storage)

    mark_failed(
        storage,
        session_id,
        failed_at=(
            clock.return_value
            - timedelta(hours=1)
        ),
        attempts=3,
    )

    metadata = storage.get_metadata(session_id)

    assert not queue.is_eligible(metadata)


def test_pending_sessions_oldest_first(queue, storage):
    newer = create_session(
        storage,
        started_at="2026-12-25T17:00:00+00:00",
    )

    older = create_session(
        storage,
        started_at="2026-12-24T17:00:00+00:00",
    )

    sessions = queue.get_pending_sessions()

    assert [
        session["session_id"]
        for session in sessions
    ] == [older, newer]


def test_empty_queue(queue):
    assert queue.get_pending_sessions() == []


def test_process_next(queue, storage, runner):
    session_id = create_session(storage)

    runner.run.return_value = {
        "status": "completed",
    }

    result = queue.process_next()

    assert result["status"] == "completed"

    runner.run.assert_called_once_with(
        session_id
    )


def test_process_oldest_session(queue, storage, runner):
    create_session(
        storage,
        started_at="2026-12-25T17:00:00+00:00",
    )

    older = create_session(
        storage,
        started_at="2026-12-24T17:00:00+00:00",
    )

    queue.process_next()

    runner.run.assert_called_once_with(older)


def test_no_processing_when_queue_empty(queue, runner):
    assert queue.process_next() is None

    runner.run.assert_not_called()


def test_no_processing_without_quota(
    queue,
    storage,
    runner,
    usage,
):
    create_session(storage)

    usage.get_all_usage.return_value = [
        {
            "model": "primary-model",
            "can_request": False,
        }
    ]

    assert queue.process_next() is None

    runner.run.assert_not_called()


def test_fallback_quota_available(queue, usage):
    usage.get_all_usage.return_value = [
        {
            "model": "primary-model",
            "can_request": False,
        },
        {
            "model": "fallback-model",
            "can_request": True,
        },
    ]

    assert queue.has_available_quota()


def test_no_processing_while_analysis_running(
    queue,
    storage,
    runner,
):
    create_session(storage)

    analysis_lock.acquire()

    try:
        assert queue.process_next() is None

        runner.run.assert_not_called()

    finally:
        analysis_lock.release()


def test_recover_interrupted_analysis(
    queue,
    storage,
    analysis_store,
):
    session_id = create_session(storage)

    analysis_store.start_analysis(session_id)

    recovered = queue.recover_interrupted_analyses()

    metadata = storage.get_metadata(session_id)

    assert recovered == [session_id]
    assert metadata["analysis_status"] == "failed"

    assert metadata["analysis_error"]["type"] == (
        "analysis_interrupted"
    )

    assert metadata["analysis_error"]["retryable"]


def test_recovery_preserves_attempt_count(
    queue,
    storage,
    analysis_store,
):
    session_id = create_session(storage)

    analysis_store.start_analysis(session_id)

    queue.recover_interrupted_analyses()

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_attempts"] == 1


def test_recovery_ignores_completed_analysis(
    queue,
    storage,
):
    session_id = create_session(
        storage,
        analysis_status="completed",
    )

    assert queue.recover_interrupted_analyses() == []

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "completed"


def test_recovery_ignores_pending_analysis(
    queue,
    storage,
):
    session_id = create_session(storage)

    assert queue.recover_interrupted_analyses() == []

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "pending"


def test_recovery_does_not_interrupt_running_analysis(
    queue,
    storage,
    analysis_store,
):
    session_id = create_session(storage)

    analysis_store.start_analysis(session_id)

    analysis_lock.acquire()

    try:
        assert queue.recover_interrupted_analyses() == []

    finally:
        analysis_lock.release()

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "processing"


def test_recovery_is_idempotent(
    queue,
    storage,
    analysis_store,
):
    session_id = create_session(storage)

    analysis_store.start_analysis(session_id)

    first = queue.recover_interrupted_analyses()
    second = queue.recover_interrupted_analyses()

    assert first == [session_id]
    assert second == []


def test_queue_status(queue, storage):
    pending_id = create_session(storage)

    create_session(
        storage,
        analysis_status="completed",
    )

    create_session(
        storage,
        analysis_status="processing",
    )

    create_session(
        storage,
        analysis_status="failed",
    )

    status = queue.get_status()

    assert status["pending"] == 1
    assert status["completed"] == 1
    assert status["processing"] == 1
    assert status["failed"] == 1
    assert status["eligible"] == 1
    assert status["quota_available"] is True
    assert status["next_session_id"] == pending_id


def test_empty_queue_status(queue):
    status = queue.get_status()

    assert status["pending"] == 0
    assert status["eligible"] == 0
    assert status["next_session_id"] is None
    
def test_short_conversation_not_eligible(
    queue,
    storage,
):
    session_id = create_session(storage)

    metadata = storage.update_metadata(
        session_id,
        {
            "duration_seconds": 30,
        },
    )

    assert not queue.is_eligible(metadata)


def test_one_student_message_not_eligible(
    queue,
    storage,
):
    session_id = create_session(storage)

    storage.save_transcript(
        session_id,
        [
            {
                "message_id": "user-1",
                "speaker": "user",
                "text": "Ciao.",
            }
        ],
    )

    metadata = storage.get_metadata(
        session_id
    )

    assert not queue.is_eligible(metadata)


def test_unfinished_recording_not_eligible(
    queue,
    storage,
):
    session_id = create_session(storage)

    metadata = storage.update_metadata(
        session_id,
        {
            "recording_finalized": False,
        },
    )

    assert not queue.is_eligible(metadata)


def test_finalized_recording_eligible(
    queue,
    storage,
):
    session_id = create_session(storage)

    metadata = storage.update_metadata(
        session_id,
        {
            "recording_finalized": True,
        },
    )

    assert queue.is_eligible(metadata)


def test_failed_conversation_not_eligible(
    queue,
    storage,
):
    session_id = create_session(
        storage,
        status="failed",
    )

    metadata = storage.get_metadata(
        session_id
    )

    assert not queue.is_eligible(metadata)


def test_existing_analysis_version_not_eligible(
    queue,
    storage,
):
    session_id = create_session(storage)

    metadata = storage.update_metadata(
        session_id,
        {
            "analysis_version": 1,
        },
    )

    assert not queue.is_eligible(metadata)