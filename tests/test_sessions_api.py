from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from backend.main import app
from backend.routes import sessions
from backend.services.session_recorder import SessionRecorder
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path, monkeypatch):
    instance = SessionStorage(
        tmp_path / "sessions"
    )

    monkeypatch.setattr(
        sessions,
        "session_storage",
        instance,
    )

    return instance


@pytest.fixture
def client(storage):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def completed_session(storage):
    session_id = storage.create_session(
        model="gemini-live-1"
    )

    storage.save_transcript(
        session_id,
        [
            {
                "speaker": "user",
                "text": "Ieri ho andato al supermercato.",
                "start_seconds": 1.0,
                "end_seconds": 4.0,
                "status": "completed",
            },
            {
                "speaker": "assistant",
                "text": "Che cosa hai comprato?",
                "start_seconds": 5.0,
                "end_seconds": 7.0,
                "status": "completed",
            },
        ],
    )

    recorder = SessionRecorder(
        storage.get_session_path(session_id)
    )

    recorder.start()

    recorder.write_user_audio(
        b"\x00\x00" * 16000
    )

    recorder.write_tutor_audio(
        b"\x00\x00" * 24000
    )

    recorder.stop()

    storage.finish_session(
        session_id,
        duration_seconds=10,
    )

    return session_id


def test_empty_sessions(client):
    response = client.get("/api/sessions")

    assert response.status_code == 200

    assert response.json() == {
        "total": 0,
        "sessions": [],
    }


def test_list_sessions(client, storage):
    first = storage.create_session()
    second = storage.create_session()

    response = client.get("/api/sessions")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2

    assert {
        session["session_id"]
        for session in data["sessions"]
    } == {first, second}


def test_get_session(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["session_id"] == completed_session
    assert data["status"] == "completed"
    assert data["duration_seconds"] == 10


def test_session_not_found(client):
    response = client.get(
        f"/api/sessions/{uuid4()}"
    )

    assert response.status_code == 404


def test_invalid_session_id(client):
    response = client.get(
        "/api/sessions/invalid-session"
    )

    assert response.status_code == 422


def test_get_transcript(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}/transcript"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["session_id"] == completed_session
    assert data["message_count"] == 2

    assert data["messages"][0]["text"] == (
        "Ieri ho andato al supermercato."
    )


def test_empty_transcript(client, storage):
    session_id = storage.create_session()

    response = client.get(
        f"/api/sessions/{session_id}/transcript"
    )

    assert response.status_code == 200
    assert response.json()["messages"] == []
    assert response.json()["message_count"] == 0


def test_get_user_audio(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}/audio/user"
    )

    assert response.status_code == 200

    assert response.headers["content-type"] == (
        "audio/wav"
    )

    assert response.content.startswith(b"RIFF")
    assert len(response.content) == 32044


def test_get_tutor_audio(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}/audio/tutor"
    )

    assert response.status_code == 200

    assert response.headers["content-type"] == (
        "audio/wav"
    )

    assert response.content.startswith(b"RIFF")
    assert len(response.content) == 48044


def test_invalid_speaker(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}/audio/unknown"
    )

    assert response.status_code == 400


def test_audio_not_found(client, storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=10,
    )

    response = client.get(
        f"/api/sessions/{session_id}/audio/user"
    )

    assert response.status_code == 404


def test_audio_during_active_session(client, storage):
    session_id = storage.create_session()

    response = client.get(
        f"/api/sessions/{session_id}/audio/user"
    )

    assert response.status_code == 409


def test_audio_range_request(client, completed_session):
    response = client.get(
        f"/api/sessions/{completed_session}/audio/user",
        headers={"Range": "bytes=0-43"},
    )

    assert response.status_code == 206
    assert len(response.content) == 44
    assert response.content.startswith(b"RIFF")