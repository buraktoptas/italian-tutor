from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes.progress import (
    router,
    progress_dashboard,
)


def test_get_progress(monkeypatch):
    expected = {
        "version": "1.0",
        "date": "2027-01-01",
        "overview": {
            "conversation_sessions": 2,
            "observed_topics": 15,
        },
        "warnings": [],
    }

    monkeypatch.setattr(
        progress_dashboard,
        "build_dashboard",
        lambda: expected,
    )

    app = FastAPI()

    app.include_router(router)

    client = TestClient(app)

    response = client.get("/api/progress")

    assert response.status_code == 200

    assert response.json() == expected