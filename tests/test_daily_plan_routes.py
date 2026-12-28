from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes.daily_plan import (
    router,
    daily_plan,
)


def test_get_daily_plan(monkeypatch):
    expected = {
        "version": "1.0",
        "date": "2026-12-28",
        "timezone": "Europe/Rome",
        "total_tasks": 6,
        "completed_tasks": 5,
        "progress_percentage": 83.33,
        "tasks": [],
        "warnings": [],
    }

    monkeypatch.setattr(
        daily_plan,
        "build_plan",
        lambda: expected,
    )

    app = FastAPI()

    app.include_router(router)

    client = TestClient(app)

    response = client.get(
        "/api/daily-plan"
    )

    assert response.status_code == 200

    assert response.json() == expected