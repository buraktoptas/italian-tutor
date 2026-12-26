from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from google.genai import errors

from backend.config import settings
from backend.services.analysis_retry import AnalysisRetry
from backend.services.analysis_usage import (
    AnalysisQuotaError,
    AnalysisUsage,
)


@pytest.fixture
def usage(tmp_path, monkeypatch):
    monkeypatch.setattr(
        settings,
        "gemini_analysis_model",
        "model-a",
    )

    monkeypatch.setattr(
        settings,
        "gemini_analysis_fallback_model",
        "model-b",
    )

    monkeypatch.setattr(
        settings,
        "gemini_analysis_secondary_fallback_model",
        "model-c",
    )

    monkeypatch.setattr(
        settings,
        "analysis_max_attempts_per_model",
        2,
    )

    monkeypatch.setattr(
        settings,
        "analysis_server_cooldown_seconds",
        120,
    )

    monkeypatch.setattr(
        settings,
        "analysis_quota_cooldown_seconds",
        60,
    )

    for prefix in (
        "analysis",
        "analysis_fallback",
        "analysis_secondary_fallback",
    ):
        monkeypatch.setattr(
            settings,
            f"{prefix}_rpm_limit",
            5,
        )

        monkeypatch.setattr(
            settings,
            f"{prefix}_tpm_limit",
            250000,
        )

        monkeypatch.setattr(
            settings,
            f"{prefix}_rpd_limit",
            20,
        )

    return AnalysisUsage(
        path=tmp_path / "usage.json",
        clock=lambda: 1000,
    )


def make_error(code):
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
        None,
    )


def make_analyzer(error=None):
    analyzer = Mock()

    if error is not None:
        analyzer.analyze.side_effect = error

    else:
        analyzer.analyze.return_value = SimpleNamespace(
            usage={
                "prompt_token_count": 100,
                "total_token_count": 200,
            }
        )

    return analyzer


def test_three_models_configured(usage):
    retry = AnalysisRetry(usage=usage)

    assert retry.models == [
        "model-a",
        "model-b",
        "model-c",
    ]


def test_secondary_model_limits(usage):
    limits = usage.get_limits("model-c")

    assert limits == {
        "rpm": 5,
        "tpm": 250000,
        "rpd": 20,
    }


def test_all_models_in_usage(usage):
    result = usage.get_all_usage()

    assert [
        item["model"]
        for item in result
    ] == [
        "model-a",
        "model-b",
        "model-c",
    ]


def test_503_cooldown(usage):
    request_id = usage.register_request("model-a")

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    snapshot = usage.snapshot("model-a")

    assert snapshot["cooldown_seconds"] == 120
    assert not snapshot["can_request"]


def test_503_cooldown_isolated_by_model(usage):
    request_id = usage.register_request("model-a")

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    assert not usage.can_request("model-a")
    assert usage.can_request("model-b")
    assert usage.can_request("model-c")


def test_cooldown_persistence(usage):
    request_id = usage.register_request("model-a")

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    restored = AnalysisUsage(
        path=usage.path,
        clock=lambda: 1000,
    )

    assert (
        restored.snapshot("model-a")["cooldown_seconds"]
        == 120
    )


def test_cooldown_expires(usage):
    request_id = usage.register_request("model-a")

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    usage.clock = lambda: 1121

    assert usage.can_request("model-a")


def test_immediate_fallback_on_503(usage):
    factory = Mock(
        side_effect=[
            make_analyzer(make_error(503)),
            make_analyzer(),
        ]
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    retry.analyze("session-1")

    assert [
        call.kwargs["model"]
        for call in factory.call_args_list
    ] == [
        "model-a",
        "model-b",
    ]


def test_fallback_on_429(usage):
    factory = Mock(
        side_effect=[
            make_analyzer(make_error(429)),
            make_analyzer(),
        ]
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    retry.analyze("session-1")

    assert retry.model == "model-b"

    assert (
        usage.snapshot("model-a")["cooldown_seconds"]
        == 60
    )


def test_secondary_fallback_used(usage):
    factory = Mock(
        side_effect=[
            make_analyzer(make_error(503)),
            make_analyzer(make_error(503)),
            make_analyzer(),
        ]
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    retry.analyze("session-1")

    assert retry.model == "model-c"

    assert [
        item["model"]
        for item in retry.attempts
    ] == [
        "model-a",
        "model-b",
        "model-c",
    ]


def test_blocked_model_skipped(usage):
    request_id = usage.register_request("model-a")

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    factory = Mock(
        return_value=make_analyzer(),
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    retry.analyze("session-1")

    factory.assert_called_once_with(
        model="model-b"
    )


def test_all_models_blocked(usage):
    for model in ("model-a", "model-b", "model-c"):
        request_id = usage.register_request(model)

        usage.finish_request(
            request_id,
            error_code=503,
            success=False,
        )

    factory = Mock()

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    with pytest.raises(AnalysisQuotaError):
        retry.analyze("session-1")

    factory.assert_not_called()


def test_original_api_failure_preserved(usage):
    for model in ("model-b", "model-c"):
        request_id = usage.register_request(model)

        usage.finish_request(
            request_id,
            error_code=503,
            success=False,
        )

    factory = Mock(
        return_value=make_analyzer(make_error(503)),
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    with pytest.raises(errors.ServerError):
        retry.analyze("session-1")

    assert retry.model == "model-a"


def test_invalid_request_stops_fallback(usage):
    factory = Mock(
        return_value=make_analyzer(make_error(400)),
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    with pytest.raises(errors.ClientError):
        retry.analyze("session-1")

    factory.assert_called_once_with(
        model="model-a"
    )


def test_timeout_still_retried_on_same_model(usage):
    factory = Mock(
        side_effect=[
            make_analyzer(TimeoutError()),
            make_analyzer(),
        ]
    )

    retry = AnalysisRetry(
        analyzer_factory=factory,
        usage=usage,
        sleep=Mock(),
    )

    retry.analyze("session-1")

    assert [
        call.kwargs["model"]
        for call in factory.call_args_list
    ] == [
        "model-a",
        "model-a",
    ]