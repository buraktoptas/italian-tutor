import asyncio
import json
import wave

from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.services import live_conversation
from backend.services.session_storage import SessionStorage
from backend.services.usage_tracker import UsageTracker


@pytest.fixture
def service(tmp_path, monkeypatch):
    storage = SessionStorage(tmp_path / "sessions")

    tracker = UsageTracker(
        tmp_path / "api_usage.json"
    )

    monkeypatch.setattr(
        live_conversation,
        "session_storage",
        storage,
    )

    monkeypatch.setattr(
        live_conversation,
        "usage_tracker",
        tracker,
    )

    monkeypatch.setattr(
        live_conversation.genai,
        "Client",
        MagicMock(),
    )

    instance = live_conversation.LiveConversationService()

    yield instance

    if instance.recorder is not None:
        instance.recorder.stop()


def get_events(service):
    path = (
        live_conversation.session_storage.get_session_path(
            service.session_id
        )
        / "events.jsonl"
    )

    return [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]


def test_start_recording(service):
    service.start_recording()

    storage = live_conversation.session_storage

    metadata = storage.get_metadata(
        service.session_id
    )

    assert service.session_id is not None
    assert service.recorder is not None
    assert metadata["status"] == "in_progress"

    events = get_events(service)

    assert events[0]["type"] == "session_started"


def test_record_user_audio(service):
    service.start_recording()

    audio = b"\x01\x00" * 320

    service.record_user_audio(audio)

    assert service.recorder.user_bytes == 640

    events = get_events(service)

    event = events[-1]

    assert event["type"] == "audio_chunk"
    assert event["speaker"] == "user"
    assert event["byte_offset"] == 0
    assert event["byte_length"] == 640
    assert event["audio_start_seconds"] == 0
    assert event["audio_duration_seconds"] == 0.02


def test_record_tutor_audio(service):
    service.start_recording()

    audio = b"\x01\x00" * 480

    service.record_tutor_audio(audio)

    assert service.recorder.tutor_bytes == 960

    events = get_events(service)

    event = events[-1]

    assert event["speaker"] == "assistant"
    assert event["byte_length"] == 960
    assert event["audio_duration_seconds"] == 0.02


def test_audio_offsets(service):
    service.start_recording()

    audio = b"\x00\x00" * 320

    service.record_user_audio(audio)
    service.record_user_audio(audio)
    service.record_user_audio(audio)

    events = [
        event
        for event in get_events(service)
        if event["type"] == "audio_chunk"
    ]

    assert len(events) == 3

    assert [
        event["byte_offset"]
        for event in events
    ] == [0, 640, 1280]

    assert [
        event["audio_start_seconds"]
        for event in events
    ] == [0.0, 0.02, 0.04]


def test_transcription_persistence(service):
    service.start_recording()

    service.record_transcription(
        "user",
        "Ieri ho ",
    )

    service.record_transcription(
        "user",
        "andato al supermercato.",
    )

    messages = (
        live_conversation.session_storage.get_transcript(
            service.session_id
        )
    )

    assert len(messages) == 1

    assert messages[0]["text"] == (
        "Ieri ho andato al supermercato."
    )

    events = [
        event
        for event in get_events(service)
        if event["type"] == "transcription"
    ]

    assert len(events) == 2

    assert (
        events[0]["message_id"]
        == events[1]["message_id"]
    )


def test_completed_recording(service):
    service.start_recording()

    service.record_user_audio(
        b"\x00\x00" * 16000
    )

    service.record_tutor_audio(
        b"\x00\x00" * 24000
    )

    service.record_transcription(
        "user",
        "Ciao!",
    )

    service.record_transcription(
        "assistant",
        "Come stai?",
    )

    service.transcript.finish_turn()

    service.status = "completed"
    service.end_reason = "user_stopped"

    service.finish_recording()

    storage = live_conversation.session_storage

    metadata = storage.get_metadata(
        service.session_id
    )

    assert metadata["status"] == "completed"
    assert metadata["end_reason"] == "user_stopped"

    assert metadata["message_count"] == 2
    assert metadata["user_message_count"] == 1
    assert metadata["tutor_message_count"] == 1

    assert metadata["audio"]["user_audio_seconds"] == 1.0
    assert metadata["audio"]["tutor_audio_seconds"] == 1.0

    assert metadata["analysis_status"] == "pending"

    assert metadata["ended_at"] is not None

    events = get_events(service)

    assert events[-1]["type"] == "session_ended"


def test_interrupted_recording(service):
    service.start_recording()

    service.record_transcription(
        "assistant",
        "Secondo me questa situazione",
    )

    service.transcript.interrupt()

    service.record_event("interrupted")

    service.status = "interrupted"
    service.end_reason = "browser_disconnected"

    service.finish_recording()

    storage = live_conversation.session_storage

    metadata = storage.get_metadata(
        service.session_id
    )

    messages = storage.get_transcript(
        service.session_id
    )

    assert metadata["status"] == "interrupted"

    assert metadata["end_reason"] == (
        "browser_disconnected"
    )

    assert messages[0]["status"] == "interrupted"


def test_incomplete_message_saved(service):
    service.start_recording()

    service.record_transcription(
        "user",
        "Vorrei dire qualcosa",
    )

    service.finish_recording()

    messages = (
        live_conversation.session_storage.get_transcript(
            service.session_id
        )
    )

    assert len(messages) == 1
    assert messages[0]["status"] == "incomplete"

    assert messages[0]["text"] == (
        "Vorrei dire qualcosa"
    )


def test_saved_audio_content(service):
    service.start_recording()

    user_audio = b"\x01\x00" * 320
    tutor_audio = b"\x02\x00" * 480

    service.record_user_audio(user_audio)
    service.record_tutor_audio(tutor_audio)

    service.finish_recording()

    path = (
        live_conversation.session_storage.get_session_path(
            service.session_id
        )
    )

    with wave.open(
        str(path / "user_audio.wav"),
        "rb",
    ) as audio:
        assert audio.readframes(
            audio.getnframes()
        ) == user_audio

    with wave.open(
        str(path / "tutor_audio.wav"),
        "rb",
    ) as audio:
        assert audio.readframes(
            audio.getnframes()
        ) == tutor_audio


def test_receive_from_browser(service):
    service.start_recording()

    audio = b"\x00\x00" * 320

    websocket = AsyncMock()
    session = AsyncMock()

    websocket.receive.side_effect = [
        {
            "type": "websocket.receive",
            "bytes": audio,
        },
        {
            "type": "websocket.receive",
            "text": "stop",
        },
    ]

    asyncio.run(
        service.receive_from_browser(
            websocket,
            session,
        )
    )

    assert service.status == "completed"
    assert service.end_reason == "user_stopped"

    assert service.recorder.user_bytes == 640

    session.send_realtime_input.assert_awaited_once()

    events = get_events(service)

    assert events[-1]["type"] == "user_stop_requested"

    service.finish_recording()


def test_browser_disconnect(service):
    service.start_recording()

    websocket = AsyncMock()
    session = AsyncMock()

    websocket.receive.return_value = {
        "type": "websocket.disconnect",
    }

    asyncio.run(
        service.receive_from_browser(
            websocket,
            session,
        )
    )

    assert service.status == "interrupted"

    assert service.end_reason == (
        "browser_disconnected"
    )

    service.finish_recording()


def test_finish_without_recording(service):
    service.finish_recording()

    assert service.session_id is None