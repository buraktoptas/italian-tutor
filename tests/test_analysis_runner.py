from datetime import datetime, timezone
from unittest.mock import MagicMock

import httpx
import pytest

from google.genai import errors
from pydantic import ValidationError

from backend.models.analysis import (
    AnalysisRecord,
    Evidence,
)
from backend.services.analysis_runner import (
    AnalysisRunner,
    analysis_lock,
)
from backend.services.analysis_storage import AnalysisStorage
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
)
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def analysis_storage(storage):
    return AnalysisStorage(storage)


@pytest.fixture
def session_id(storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=120,
    )

    return session_id


@pytest.fixture
def record(session_id):
    skill = {
        "confidence": 0.5,
        "explanation_tr": "Test değerlendirmesi.",
    }

    return AnalysisRecord(
        session_id=session_id,
        model="test-model",
        created_at=datetime.now(
            timezone.utc
        ).isoformat(),
        prompt_version="1.0",
        usage={
            "prompt_token_count": 2000,
            "candidates_token_count": 1000,
            "total_token_count": 3000,
        },
        result={
            "title_it": "Conversazione di prova",
            "summary_it": "Conversazione quotidiana.",
            "summary_tr": "Günlük konuşma.",
            "assessment": {
                "confidence": 0.5,
                "grammar": skill.copy(),
                "vocabulary": skill.copy(),
                "naturalness": skill.copy(),
                "fluency": skill.copy(),
                "comprehension": skill.copy(),
                "pronunciation": {
                    "confidence": 0,
                    "explanation_tr": "Ses mevcut değil.",
                },
                "fluency_metrics": {},
                "overall_feedback_tr": "Test.",
            },
            "next_conversation_guidance_it": (
                "Continua la conversazione."
            ),
        },
    )


@pytest.fixture
def analyzer(record):
    instance = MagicMock()

    instance.model = record.model

    instance.analyze.return_value = record

    return instance


@pytest.fixture
def runner(analysis_storage, analyzer):
    return AnalysisRunner(
        storage=analysis_storage,
        analyzer_factory=MagicMock(
            return_value=analyzer
        ),
    )


def create_api_error(code):
    error_class = (
        errors.ServerError
        if code >= 500
        else errors.ClientError
    )

    return error_class(
        code,
        {
            "error": {
                "code": code,
                "message": "Test API error",
            }
        },
    )


def test_successful_analysis(
    runner,
    session_id,
    record,
):
    result = runner.run(session_id)

    assert result["status"] == "completed"
    assert result["version"] == 1
    assert result["model"] == record.model
    assert result["usage"] == record.usage
    assert result["error"] is None


def test_successful_analysis_saved(
    runner,
    analysis_storage,
    session_id,
    record,
):
    runner.run(session_id)

    assert analysis_storage.get_analysis(
        session_id
    ) == record


def test_successful_analysis_metadata(
    runner,
    storage,
    session_id,
):
    runner.run(session_id)

    metadata = storage.get_metadata(
        session_id
    )

    assert metadata["analysis_status"] == "completed"
    assert metadata["analysis_version"] == 1
    assert metadata["analysis_attempts"] == 1


def test_analyzer_called_once(
    runner,
    analyzer,
    session_id,
):
    runner.run(session_id)

    analyzer.analyze.assert_called_once_with(
        session_id
    )


def test_client_closed_after_success(
    runner,
    analyzer,
    session_id,
):
    runner.run(session_id)

    analyzer.close.assert_called_once()


@pytest.mark.parametrize(
    "code,error_type,retryable",
    [
        (400, "invalid_request", False),
        (401, "authentication_error", False),
        (403, "permission_denied", False),
        (404, "resource_not_found", False),
        (429, "quota_exceeded", True),
        (500, "server_error", True),
        (502, "server_error", True),
        (503, "server_unavailable", True),
        (504, "server_error", True),
    ],
)
def test_api_error_classification(
    runner,
    code,
    error_type,
    retryable,
):
    result = runner.classify_error(
        create_api_error(code)
    )

    assert result[0] == error_type
    assert result[2] == retryable


@pytest.mark.parametrize(
    "error,error_type,retryable",
    [
        (
            TimeoutError(),
            "timeout",
            True,
        ),
        (
            httpx.ReadTimeout("Timeout"),
            "timeout",
            True,
        ),
        (
            ConnectionError(),
            "connection_error",
            True,
        ),
        (
            httpx.ConnectError("Connection failed"),
            "connection_error",
            True,
        ),
        (
            AnalysisValidationError("Invalid evidence"),
            "analysis_validation_error",
            True,
        ),
        (
            OSError("Disk error"),
            "storage_error",
            False,
        ),
        (
            ValueError("Invalid input"),
            "invalid_input",
            False,
        ),
        (
            RuntimeError("Unknown error"),
            "unexpected_error",
            False,
        ),
    ],
)
def test_other_error_classification(
    runner,
    error,
    error_type,
    retryable,
):
    result = runner.classify_error(error)

    assert result[0] == error_type
    assert result[2] == retryable


def test_pydantic_error_classification(runner):
    with pytest.raises(ValidationError) as error:
        Evidence(
            source="transcript",
            quote="Test",
            confidence=2,
        )

    result = runner.classify_error(
        error.value
    )

    assert result[0] == "invalid_response"
    assert result[2] is True


def test_failed_analysis(
    runner,
    analyzer,
    session_id,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    result = runner.run(session_id)

    assert result["status"] == "failed"
    assert result["version"] is None

    assert result["error"]["type"] == (
        "server_unavailable"
    )

    assert result["error"]["retryable"] is True


def test_failed_analysis_metadata(
    runner,
    analyzer,
    storage,
    session_id,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    runner.run(session_id)

    metadata = storage.get_metadata(
        session_id
    )

    assert metadata["analysis_status"] == "failed"
    assert metadata["analysis_attempts"] == 1

    assert metadata["analysis_error"]["type"] == (
        "server_unavailable"
    )


def test_failed_analysis_creates_no_version(
    runner,
    analyzer,
    analysis_storage,
    session_id,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    runner.run(session_id)

    assert analysis_storage.list_versions(
        session_id
    ) == []


def test_client_closed_after_failure(
    runner,
    analyzer,
    session_id,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    runner.run(session_id)

    analyzer.close.assert_called_once()


def test_retry_after_failure(
    runner,
    analyzer,
    storage,
    session_id,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(503),
        record,
    ]

    first_result = runner.run(session_id)

    second_result = runner.run(session_id)

    metadata = storage.get_metadata(
        session_id
    )

    assert first_result["status"] == "failed"
    assert second_result["status"] == "completed"
    assert second_result["version"] == 1
    assert metadata["analysis_attempts"] == 2


def test_failed_reanalysis_preserves_result(
    runner,
    analyzer,
    analysis_storage,
    session_id,
    record,
):
    runner.run(session_id)

    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    result = runner.run(session_id)

    assert result["status"] == "failed"

    assert analysis_storage.get_analysis(
        session_id
    ) == record


def test_successful_reanalysis(
    runner,
    session_id,
):
    first_result = runner.run(session_id)

    second_result = runner.run(session_id)

    assert first_result["version"] == 1
    assert second_result["version"] == 2


def test_active_session_rejected(
    runner,
    storage,
):
    session_id = storage.create_session()

    with pytest.raises(
        ValueError,
        match="active conversation",
    ):
        runner.run(session_id)

    runner.analyzer_factory.assert_not_called()


def test_processing_session_rejected(
    runner,
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(
        session_id
    )

    with pytest.raises(
        ValueError,
        match="already in progress",
    ):
        runner.run(session_id)

    runner.analyzer_factory.assert_not_called()


def test_concurrent_analysis_rejected(
    runner,
    session_id,
):
    analysis_lock.acquire()

    try:
        with pytest.raises(
            RuntimeError,
            match="Another analysis",
        ):
            runner.run(session_id)

    finally:
        analysis_lock.release()


def test_lock_released_after_failure(
    runner,
    analyzer,
    session_id,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    runner.run(session_id)

    assert not analysis_lock.locked()


def test_lock_released_after_invalid_session(
    runner,
    storage,
):
    session_id = storage.create_session()

    with pytest.raises(ValueError):
        runner.run(session_id)

    assert not analysis_lock.locked()


def test_sensitive_error_not_exposed(
    runner,
    analyzer,
    session_id,
):
    analyzer.analyze.side_effect = RuntimeError(
        "Sensitive information: secret-api-key"
    )

    result = runner.run(session_id)

    assert "secret-api-key" not in str(result)


def test_analyzer_initialization_failure(
    runner,
    storage,
    session_id,
):
    runner.analyzer_factory.side_effect = (
        RuntimeError("Initialization failed")
    )

    result = runner.run(session_id)

    metadata = storage.get_metadata(
        session_id
    )

    assert result["status"] == "failed"
    assert result["model"] is None
    assert metadata["analysis_status"] == "failed"

    assert not analysis_lock.locked()


def test_client_close_failure(
    runner,
    analyzer,
    session_id,
):
    analyzer.close.side_effect = RuntimeError(
        "Close failed"
    )

    result = runner.run(session_id)

    assert result["status"] == "completed"

    assert not analysis_lock.locked()