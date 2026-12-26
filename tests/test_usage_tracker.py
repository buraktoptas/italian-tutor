from backend.services.usage_tracker import UsageTracker


def test_initial_usage(tmp_path):
    tracker = UsageTracker(
        tmp_path / "usage.json"
    )

    usage = tracker.snapshot()

    assert usage["requests_today"] == 0
    assert usage["estimated_audio_tpm"] == 0
    assert usage["sessions_today"] == 0


def test_register_request(tmp_path):
    tracker = UsageTracker(
        tmp_path / "usage.json"
    )

    tracker.register_request()

    usage = tracker.snapshot()

    assert usage["requests_today"] == 1
    assert usage["requests_last_minute"] == 1


def test_audio_token_estimation(tmp_path):
    tracker = UsageTracker(
        tmp_path / "usage.json"
    )

    tracker.start_session()
    tracker.register_audio(32000)

    usage = tracker.snapshot()

    assert usage["estimated_audio_tpm"] == 25
    assert usage["session_audio_seconds"] == 1


def test_usage_persistence(tmp_path):
    path = tmp_path / "usage.json"

    tracker = UsageTracker(path)
    tracker.register_request()

    restored_tracker = UsageTracker(path)

    assert (
        restored_tracker.snapshot()["requests_today"]
        == 1
    )


def test_session_duration(tmp_path, monkeypatch):
    tracker = UsageTracker(
        tmp_path / "usage.json"
    )

    monkeypatch.setattr(
        "backend.services.usage_tracker.time.time",
        lambda: 1000,
    )

    tracker.start_session()

    monkeypatch.setattr(
        "backend.services.usage_tracker.time.time",
        lambda: 1060,
    )

    tracker.finish_session()

    assert (
        tracker.snapshot()["daily_conversation_seconds"]
        == 60
    )


def test_expired_audio_events(tmp_path, monkeypatch):
    tracker = UsageTracker(
        tmp_path / "usage.json"
    )

    monkeypatch.setattr(
        "backend.services.usage_tracker.time.time",
        lambda: 1000,
    )

    tracker.register_audio(32000)

    monkeypatch.setattr(
        "backend.services.usage_tracker.time.time",
        lambda: 1061,
    )

    assert tracker.snapshot()["estimated_audio_tpm"] == 0