from unittest.mock import MagicMock

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import sessions as routes
from backend.services.analysis_queue import AnalysisQueue
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def client(monkeypatch, storage):
    monkeypatch.setattr(
        routes,
        "session_storage",
        storage,
    )

    monkeypatch.setattr(
        routes,
        "analysis_queue",
        AnalysisQueue(storage=storage),
    )

    monkeypatch.setattr(
        routes.settings,
        "analysis_auto_enabled",
        True,
    )

    app = FastAPI()

    app.include_router(routes.router)

    return TestClient(app)


def create_session(
    storage,
    analysis_status="pending",
):
    session_id = storage.create_session()

    storage.save_transcript(
        session_id,
        [
            {
                "message_id": "user-1",
                "speaker": "user",
                "text": "Sto bene.",
            },
            {
                "message_id": "user-2",
                "speaker": "user",
                "text": "Oggi ho lavorato.",
            },
        ],
    )

    storage.finish_session(
        session_id,
        duration_seconds=120,
        status="completed",
    )

    storage.update_metadata(
        session_id,
        {
            "analysis_status": analysis_status,
            "recording_finalized": True,
        },
    )

    return session_id


def test_analysis_not_available(client, storage):
    session_id = create_session(storage)

    response = client.get(
        f"/api/sessions/{session_id}/analysis"
    )

    assert response.status_code == 404


def test_get_saved_analysis(
    client,
    storage,
    monkeypatch,
):
    session_id = create_session(
        storage,
        analysis_status="completed",
    )

    storage.update_metadata(
        session_id,
        {
            "analysis_version": 1,
        },
    )

    record = MagicMock()

    record.session_id = session_id

    record.model_dump.return_value = {
        "session_id": session_id,
        "model": "test-model",
        "result": {},
    }

    analyses = MagicMock()

    analyses.get_analysis.return_value = record

    monkeypatch.setattr(
        routes,
        "analysis_storage",
        analyses,
    )

    response = client.get(
        f"/api/sessions/{session_id}/analysis"
    )

    assert response.status_code == 200

    assert response.json()["version"] == 1

    assert response.json()["record"]["model"] == (
        "test-model"
    )


def test_retry_failed_analysis(client, storage):
    session_id = create_session(
        storage,
        analysis_status="failed",
    )

    storage.update_metadata(
        session_id,
        {
            "analysis_attempts": 3,
            "analysis_error": {
                "type": "server_unavailable",
                "retryable": True,
            },
        },
    )

    response = client.post(
        f"/api/sessions/{session_id}/analysis/retry"
    )

    assert response.status_code == 202

    metadata = storage.get_metadata(
        session_id
    )

    assert metadata["analysis_status"] == "pending"

    assert metadata["analysis_attempts"] == 3

    assert metadata["analysis_error"] is None


@pytest.mark.parametrize(
    "status",
    [
        "pending",
        "completed",
        "processing",
    ],
)
def test_retry_other_status_rejected(
    client,
    storage,
    status,
):
    session_id = create_session(
        storage,
        analysis_status=status,
    )

    response = client.post(
        f"/api/sessions/{session_id}/analysis/retry"
    )

    assert response.status_code == 409


def test_retry_short_session_rejected(
    client,
    storage,
):
    session_id = create_session(
        storage,
        analysis_status="failed",
    )

    storage.update_metadata(
        session_id,
        {
            "duration_seconds": 10,
        },
    )

    response = client.post(
        f"/api/sessions/{session_id}/analysis/retry"
    )

    assert response.status_code == 409


def test_retry_disabled(
    client,
    storage,
    monkeypatch,
):
    session_id = create_session(
        storage,
        analysis_status="failed",
    )

    monkeypatch.setattr(
        routes.settings,
        "analysis_auto_enabled",
        False,
    )

    response = client.post(
        f"/api/sessions/{session_id}/analysis/retry"
    )

    assert response.status_code == 409


def test_duplicate_retry_rejected(
    client,
    storage,
):
    session_id = create_session(
        storage,
        analysis_status="failed",
    )

    url = (
        f"/api/sessions/{session_id}/analysis/retry"
    )

    assert client.post(url).status_code == 202

    assert client.post(url).status_code == 409