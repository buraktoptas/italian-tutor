from unittest.mock import MagicMock

import pytest

from google.genai import errors

from backend.services.analysis_retry import AnalysisRetry
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
)
from backend.services.analysis_usage import (
    AnalysisQuotaError,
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
                "message": "Test error",
            }
        },
    )


@pytest.fixture
def record():
    return MagicMock()


@pytest.fixture
def analyzer(record):
    instance = MagicMock()

    instance.analyze.return_value = record

    return instance


@pytest.fixture
def retry(analyzer):
    service = AnalysisRetry(
        analyzer_factory=MagicMock(
            return_value=analyzer
        ),
        sleep=MagicMock(),
        usage=MagicMock(),
    )

    service.models = [
        "primary-model",
        "fallback-model",
    ]

    service.max_attempts = 2
    service.initial_delay = 2
    service.max_delay = 30
    service.backoff_factor = 2

    return service


def test_success_on_first_attempt(
    retry,
    analyzer,
    record,
):
    result = retry.analyze("session-1")

    assert result == record

    retry.analyzer_factory.assert_called_once_with(
        model="primary-model"
    )

    analyzer.analyze.assert_called_once_with(
        "session-1"
    )

    retry.sleep.assert_not_called()


def test_retry_after_server_error(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(500),
        record,
    ]

    result = retry.analyze("session-1")

    assert result == record

    assert analyzer.analyze.call_count == 2

    retry.sleep.assert_called_once_with(2)

    assert retry.model == "primary-model"


def test_fallback_model(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(503),
        record,
    ]

    result = retry.analyze("session-1")

    assert result == record

    assert retry.model == "fallback-model"

    assert analyzer.analyze.call_count == 2

    assert [
        item["model"]
        for item in retry.attempts
    ] == [
        "primary-model",
        "fallback-model",
    ]

    retry.sleep.assert_not_called()


def test_all_attempts_fail(
    retry,
    analyzer,
):
    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    with pytest.raises(errors.ServerError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 2

    assert len(retry.attempts) == 2

    assert all(
        item["status"] == "failed"
        for item in retry.attempts
    )

    assert all(
        item["error_code"] == 503
        for item in retry.attempts
    )

    retry.sleep.assert_not_called()


@pytest.mark.parametrize(
    "code",
    [400, 401, 403, 404],
)
def test_non_retryable_api_errors(
    retry,
    analyzer,
    code,
):
    analyzer.analyze.side_effect = (
        create_api_error(code)
    )

    with pytest.raises(errors.APIError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 1

    assert len(retry.attempts) == 1

    retry.sleep.assert_not_called()


@pytest.mark.parametrize(
    "code",
    [500, 502, 503, 504],
)
def test_retryable_api_errors(
    retry,
    code,
):
    assert retry.is_retryable(
        create_api_error(code)
    )


def test_timeout_retry(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        TimeoutError(),
        record,
    ]

    assert retry.analyze("session-1") == record

    assert analyzer.analyze.call_count == 2


def test_connection_error_retry(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        ConnectionError(),
        record,
    ]

    assert retry.analyze("session-1") == record

    assert analyzer.analyze.call_count == 2


def test_validation_error_retry(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        AnalysisValidationError("Invalid evidence"),
        record,
    ]

    assert retry.analyze("session-1") == record

    assert analyzer.analyze.call_count == 2


def test_storage_error_not_retried(
    retry,
    analyzer,
):
    analyzer.analyze.side_effect = (
        OSError("Disk error")
    )

    with pytest.raises(OSError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 1


def test_exponential_backoff(retry):
    assert retry.get_delay(1) == 2
    assert retry.get_delay(2) == 4
    assert retry.get_delay(3) == 8
    assert retry.get_delay(4) == 16


def test_maximum_delay(retry):
    assert retry.get_delay(10) == 30


def test_without_fallback(
    retry,
    analyzer,
):
    retry.models = ["primary-model"]

    analyzer.analyze.side_effect = (
        create_api_error(503)
    )

    with pytest.raises(errors.ServerError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 1

    assert len(retry.attempts) == 1

    retry.sleep.assert_not_called()


def test_client_closed_after_every_attempt(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(500),
        create_api_error(503),
        record,
    ]

    result = retry.analyze("session-1")

    assert result == record

    assert analyzer.analyze.call_count == 3

    assert analyzer.close.call_count == 3


def test_attempt_history(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(500),
        create_api_error(503),
        record,
    ]

    retry.analyze("session-1")

    assert len(retry.attempts) == 3

    assert retry.attempts[0] == {
        "model": "primary-model",
        "attempt": 1,
        "status": "failed",
        "error_type": "ServerError",
        "error_code": 500,
    }

    assert retry.attempts[1] == {
        "model": "primary-model",
        "attempt": 2,
        "status": "failed",
        "error_type": "ServerError",
        "error_code": 503,
    }

    assert retry.attempts[2] == {
        "model": "fallback-model",
        "attempt": 1,
        "status": "completed",
    }


def test_attempt_history_reset(retry):
    retry.analyze("session-1")
    retry.analyze("session-2")

    assert len(retry.attempts) == 1


def test_close_failure_does_not_discard_result(
    retry,
    analyzer,
    record,
):
    analyzer.close.side_effect = RuntimeError(
        "Close failed"
    )

    assert retry.analyze("session-1") == record


def test_unexpected_error_not_retried(
    retry,
    analyzer,
):
    analyzer.analyze.side_effect = RuntimeError(
        "Unexpected error"
    )

    with pytest.raises(RuntimeError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 1


def test_request_registered_before_analysis(
    retry,
    analyzer,
):
    def analyze(session_id):
        retry.usage.register_request.assert_called_once_with(
            "primary-model"
        )

        return MagicMock()

    analyzer.analyze.side_effect = analyze

    retry.analyze("session-1")


def test_retry_requests_counted(
    retry,
    analyzer,
    record,
):
    analyzer.analyze.side_effect = [
        create_api_error(503),
        record,
    ]

    retry.analyze("session-1")

    assert retry.usage.register_request.call_count == 2

    assert retry.usage.finish_request.call_count == 2


def test_primary_quota_exhausted(
    retry,
    analyzer,
    record,
):
    retry.usage.register_request.side_effect = [
        AnalysisQuotaError("Quota exceeded"),
        "request-1",
    ]

    result = retry.analyze("session-1")

    assert result == record

    assert retry.model == "fallback-model"

    assert analyzer.analyze.call_count == 1


def test_all_models_quota_exhausted(
    retry,
    analyzer,
):
    retry.usage.register_request.side_effect = (
        AnalysisQuotaError("Quota exceeded")
    )

    with pytest.raises(AnalysisQuotaError):
        retry.analyze("session-1")

    analyzer.analyze.assert_not_called()


def test_all_models_return_429(
    retry,
    analyzer,
):
    analyzer.analyze.side_effect = (
        create_api_error(429)
    )

    with pytest.raises(errors.APIError):
        retry.analyze("session-1")

    assert analyzer.analyze.call_count == 2

    assert len(retry.attempts) == 2

    assert all(
        item["error_code"] == 429
        for item in retry.attempts
    )

    assert retry.model == "fallback-model"

    retry.sleep.assert_not_called()


def test_successful_usage_registered(
    retry,
    record,
):
    retry.usage.register_request.return_value = (
        "request-1"
    )

    retry.analyze("session-1")

    retry.usage.finish_request.assert_called_once_with(
        "request-1",
        usage=record.usage,
        success=True,
    )