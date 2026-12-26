import json

from backend.services.session_storage import SessionStorage


def test_create_session(tmp_path):
    storage = SessionStorage(tmp_path)

    session_id = storage.create_session(
        model="gemini-live-1"
    )

    session_path = storage.get_session_path(session_id)

    assert session_path.exists()
    assert (session_path / "metadata.json").exists()
    assert (session_path / "transcript.json").exists()
    assert (session_path / "events.jsonl").exists()

    metadata = storage.get_metadata(session_id)

    assert metadata["session_id"] == session_id
    assert metadata["status"] == "in_progress"
    assert metadata["language"] == "it"
    assert metadata["model"] == "gemini-live-1"
    assert metadata["analysis_status"] == "pending"
    assert metadata["ended_at"] is None


def test_unique_session_ids(tmp_path):
    storage = SessionStorage(tmp_path)

    first = storage.create_session()
    second = storage.create_session()

    assert first != second


def test_update_metadata(tmp_path):
    storage = SessionStorage(tmp_path)
    session_id = storage.create_session()

    storage.update_metadata(
        session_id,
        {"analysis_status": "completed"},
    )

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "completed"
    assert metadata["status"] == "in_progress"


def test_save_transcript(tmp_path):
    storage = SessionStorage(tmp_path)
    session_id = storage.create_session()

    messages = [
        {
            "speaker": "user",
            "text": "Ieri ho andato al supermercato.",
        },
        {
            "speaker": "assistant",
            "text": "Che cosa hai comprato?",
        },
    ]

    storage.save_transcript(session_id, messages)

    assert storage.get_transcript(session_id) == messages


def test_append_event(tmp_path):
    storage = SessionStorage(tmp_path)
    session_id = storage.create_session()

    events = [
        {
            "type": "session_started",
            "timestamp": 0.0,
        },
        {
            "type": "turn_complete",
            "timestamp": 12.5,
        },
    ]

    for event in events:
        storage.append_event(session_id, event)

    path = (
        storage.get_session_path(session_id)
        / "events.jsonl"
    )

    saved_events = [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert saved_events == events


def test_finish_session(tmp_path):
    storage = SessionStorage(tmp_path)
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=120.4567,
        status="completed",
        end_reason="user_stopped",
        usage={"total_token_count": 2500},
    )

    metadata = storage.get_metadata(session_id)

    assert metadata["status"] == "completed"
    assert metadata["duration_seconds"] == 120.457
    assert metadata["end_reason"] == "user_stopped"
    assert metadata["ended_at"] is not None
    assert metadata["usage"]["total_token_count"] == 2500


def test_list_sessions(tmp_path):
    storage = SessionStorage(tmp_path)

    first = storage.create_session()
    second = storage.create_session()

    sessions = storage.list_sessions()

    assert len(sessions) == 2

    assert {
        session["session_id"]
        for session in sessions
    } == {first, second}

    assert sessions[0]["started_at"] >= sessions[1]["started_at"]


def test_session_persistence(tmp_path):
    storage = SessionStorage(tmp_path)
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=60,
    )

    new_storage = SessionStorage(tmp_path)

    metadata = new_storage.get_metadata(session_id)

    assert metadata["status"] == "completed"
    assert metadata["duration_seconds"] == 60