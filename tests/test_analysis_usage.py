from unittest.mock import MagicMock

import pytest

from backend.config import settings
from backend.services.analysis_usage import (
    AnalysisQuotaError,
    AnalysisUsage,
)


@pytest.fixture
def clock():
    return MagicMock(
        return_value=1800000000.0
    )


@pytest.fixture
def usage(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(
        settings,
        "gemini_analysis_model",
        "primary-model",
    )

    monkeypatch.setattr(
        settings,
        "gemini_analysis_fallback_model",
        "fallback-model",
    )

    monkeypatch.setattr(
        settings,
        "analysis_rpm_limit",
        5,
    )

    monkeypatch.setattr(
        settings,
        "analysis_rpd_limit",
        20,
    )

    monkeypatch.setattr(
        settings,
        "analysis_tpm_limit",
        250000,
    )

    monkeypatch.setattr(
        settings,
        "analysis_quota_cooldown_seconds",
        60,
    )

    return AnalysisUsage(
        path=tmp_path / "usage.json",
        clock=clock,
    )


def test_initial_usage(usage):
    result = usage.snapshot("primary-model")

    assert result["requests_today"] == 0
    assert result["remaining_rpm"] == 5
    assert result["remaining_rpd"] == 20
    assert result["can_request"] is True


def test_register_request(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    assert request_id

    result = usage.snapshot("primary-model")

    assert result["requests_today"] == 1
    assert result["requests_last_minute"] == 1
    assert result["remaining_rpm"] == 4


def test_successful_request(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        usage={
            "prompt_token_count": 2000,
            "candidates_token_count": 1000,
            "thoughts_token_count": 500,
            "total_token_count": 3500,
        },
    )

    result = usage.snapshot("primary-model")

    assert result["successful_requests_today"] == 1

    assert result["daily_usage"] == {
        "prompt_token_count": 2000,
        "candidates_token_count": 1000,
        "thoughts_token_count": 500,
        "total_token_count": 3500,
    }


def test_failed_request_counted(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    result = usage.snapshot("primary-model")

    assert result["requests_today"] == 1
    assert result["failed_requests_today"] == 1
    assert result["successful_requests_today"] == 0


def test_rpm_limit(usage):
    for _ in range(5):
        usage.register_request("primary-model")

    assert not usage.can_request("primary-model")

    with pytest.raises(AnalysisQuotaError):
        usage.register_request("primary-model")


def test_rpm_window_expires(usage, clock):
    for _ in range(5):
        usage.register_request("primary-model")

    clock.return_value += 61

    result = usage.snapshot("primary-model")

    assert result["requests_last_minute"] == 0
    assert result["requests_today"] == 5
    assert result["can_request"] is True


def test_rpd_limit(usage, clock):
    for _ in range(20):
        usage.register_request("primary-model")
        clock.return_value += 61

    result = usage.snapshot("primary-model")

    assert result["remaining_rpd"] == 0
    assert result["can_request"] is False


def test_daily_limit_resets(usage, clock):
    usage.register_request("primary-model")

    clock.return_value += 86400

    result = usage.snapshot("primary-model")

    assert result["requests_today"] == 0
    assert result["remaining_rpd"] == 20


def test_models_tracked_separately(usage):
    usage.register_request("primary-model")

    primary = usage.snapshot("primary-model")
    fallback = usage.snapshot("fallback-model")

    assert primary["requests_today"] == 1
    assert fallback["requests_today"] == 0


def test_tpm_tracking(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        usage={
            "prompt_token_count": 5000,
        },
    )

    result = usage.snapshot("primary-model")

    assert result["input_tokens_last_minute"] == 5000
    assert result["remaining_tpm"] == 245000


def test_tpm_limit(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        usage={
            "prompt_token_count": 250000,
        },
    )

    assert not usage.can_request("primary-model")


def test_tpm_window_expires(usage, clock):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        usage={
            "prompt_token_count": 250000,
        },
    )

    clock.return_value += 61

    assert usage.can_request("primary-model")


def test_429_blocks_model(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        error_code=429,
        success=False,
    )

    result = usage.snapshot("primary-model")

    assert result["cooldown_seconds"] == 60
    assert result["can_request"] is False


def test_429_cooldown_expires(usage, clock):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        error_code=429,
        success=False,
    )

    clock.return_value += 61

    assert usage.can_request("primary-model")


def test_429_does_not_block_other_model(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        error_code=429,
        success=False,
    )

    assert usage.can_request("fallback-model")


def test_503_blocks_model(
    usage,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "analysis_server_cooldown_seconds",
        120,
    )

    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(
        request_id,
        error_code=503,
        success=False,
    )

    assert not usage.can_request("primary-model")

    snapshot = usage.snapshot("primary-model")

    assert snapshot["cooldown_seconds"] == 120


def test_usage_persisted(usage, clock):
    usage.register_request("primary-model")

    loaded = AnalysisUsage(
        path=usage.path,
        clock=clock,
    )

    result = loaded.snapshot("primary-model")

    assert result["requests_today"] == 1


def test_unknown_request(usage):
    with pytest.raises(
        ValueError,
        match="Unknown request",
    ):
        usage.finish_request("invalid-id")


def test_unknown_model(usage):
    with pytest.raises(
        ValueError,
        match="Unknown analysis model",
    ):
        usage.snapshot("invalid-model")


def test_get_all_usage(
    usage,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "gemini_analysis_secondary_fallback_model",
        "secondary-model",
    )

    result = usage.get_all_usage()

    assert len(result) == 3

    assert [
        item["model"]
        for item in result
    ] == [
        "primary-model",
        "fallback-model",
        "secondary-model",
    ]


def test_duplicate_completion_rejected(usage):
    request_id = usage.register_request(
        "primary-model"
    )

    usage.finish_request(request_id)

    with pytest.raises(
        ValueError,
        match="already finished",
    ):
        usage.finish_request(request_id)