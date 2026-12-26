from backend.config import settings
from backend.services.quota_manager import QuotaManager


def create_usage():
    return {
        "requests_last_minute": 0,
        "requests_today": 0,
        "sessions_today": 0,
        "estimated_audio_tpm": 0,
        "session_seconds": 0,
        "daily_conversation_seconds": 0,
        "session_audio_seconds": 0,
        "latest_usage": {},
    }


def test_normal_usage():
    manager = QuotaManager()

    result = manager.evaluate(create_usage())

    assert result["status"] == "normal"
    assert result["can_start_session"] is True


def test_remaining_requests():
    manager = QuotaManager()

    usage = create_usage()
    usage["requests_today"] = 3

    result = manager.evaluate(usage)

    assert (
        result["remaining_requests"]
        == settings.live_rpd_limit - 3
    )


def test_daily_request_limit():
    manager = QuotaManager()

    usage = create_usage()
    usage["requests_today"] = settings.live_rpd_limit

    assert manager.can_start_session(usage) is False


def test_minute_request_limit():
    manager = QuotaManager()

    usage = create_usage()
    usage["requests_last_minute"] = settings.live_rpm_limit

    assert manager.can_start_session(usage) is False


def test_remaining_session():
    manager = QuotaManager()

    usage = create_usage()
    usage["session_seconds"] = 180

    result = manager.evaluate(usage)

    assert (
        result["remaining_session_seconds"]
        == settings.max_session_minutes * 60 - 180
    )


def test_quota_status():
    manager = QuotaManager()

    assert manager.get_status(0.10) == "normal"

    assert manager.get_status(
        settings.quota_warning_ratio
    ) == "warning"

    assert manager.get_status(
        settings.quota_critical_ratio
    ) == "critical"

    assert manager.get_status(
        settings.quota_protection_ratio
    ) == "protection"