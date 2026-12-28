import hashlib

from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.vocabulary_memory import (
    VocabularyCard,
    VocabularyMemory,
)
from backend.routes import vocabulary as routes
from backend.services.vocabulary_review import (
    VocabularyReviewService,
)


NOW = datetime(
    2026,
    12,
    28,
    12,
    0,
    tzinfo=timezone.utc,
)

CARD_ID = hashlib.sha256(
    b"staccare la spina"
).hexdigest()

BASE_URL = "/api/vocabulary"

CARD_URL = f"{BASE_URL}/cards/{CARD_ID}"


@pytest.fixture
def client(monkeypatch, tmp_path):
    memory = MagicMock()

    memory.build_memory.return_value = (
        VocabularyMemory(
            generated_at=NOW.isoformat(),
            cards=[
                VocabularyCard(
                    card_id=CARD_ID,
                    expression="staccare la spina",
                    normalized_expression=(
                        "staccare la spina"
                    ),
                )
            ],
        )
    )

    reviews = VocabularyReviewService(
        memory=memory,
        base_dir=tmp_path,
        clock=lambda: NOW,
    )

    monkeypatch.setattr(
        routes,
        "vocabulary_memory",
        memory,
    )

    monkeypatch.setattr(
        routes,
        "vocabulary_review",
        reviews,
    )

    app = FastAPI()

    app.include_router(routes.router)

    with TestClient(app) as client:
        yield client


def test_summary(client):
    response = client.get(
        f"{BASE_URL}/summary"
    )

    assert response.status_code == 200

    assert (
        response.json()["total_cards"]
        == 1
    )

    assert response.json()["new_cards"] == 1


def test_list_cards(client):
    response = client.get(
        f"{BASE_URL}/cards"
    )

    assert response.status_code == 200

    card = response.json()[0]

    assert card["card_id"] == CARD_ID

    assert card["status"] == "new"


def test_get_card(client):
    response = client.get(CARD_URL)

    assert response.status_code == 200

    assert (
        response.json()["expression"]
        == "staccare la spina"
    )


def test_unknown_card(client):
    response = client.get(
        f"{BASE_URL}/cards/{'a' * 64}"
    )

    assert response.status_code == 404


def test_invalid_card_id(client):
    response = client.get(
        f"{BASE_URL}/cards/invalid"
    )

    assert response.status_code == 422


def test_queue(client):
    response = client.get(
        f"{BASE_URL}/queue"
    )

    assert response.status_code == 200

    assert len(response.json()) == 1


def test_queue_without_new_cards(client):
    response = client.get(
        f"{BASE_URL}/queue?new_limit=0"
    )

    assert response.status_code == 200

    assert response.json() == []


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=101",
        "new_limit=-1",
        "new_limit=101",
    ],
)
def test_invalid_queue_limits(
    client,
    query,
):
    response = client.get(
        f"{BASE_URL}/queue?{query}"
    )

    assert response.status_code == 422


def test_submit_review(client):
    response = client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "good",
            "review_id": str(uuid4()),
        },
    )

    assert response.status_code == 200

    assert (
        response.json()["review_count"]
        == 1
    )

    assert (
        response.json()["interval_seconds"]
        == 259200
    )


def test_duplicate_review(client):
    payload = {
        "rating": "good",
        "review_id": str(uuid4()),
    }

    first = client.post(
        f"{CARD_URL}/review",
        json=payload,
    )

    second = client.post(
        f"{CARD_URL}/review",
        json=payload,
    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert second.json()["review_count"] == 1


def test_card_no_longer_due(client):
    client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "good",
            "review_id": str(uuid4()),
        },
    )

    response = client.get(
        f"{BASE_URL}/queue"
    )

    assert response.json() == []


def test_review_too_early(client):
    client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "good",
            "review_id": str(uuid4()),
        },
    )

    response = client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "easy",
            "review_id": str(uuid4()),
        },
    )

    assert response.status_code == 409


def test_invalid_rating(client):
    response = client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "unknown",
            "review_id": str(uuid4()),
        },
    )

    assert response.status_code == 422


def test_review_history(client):
    client.post(
        f"{CARD_URL}/review",
        json={
            "rating": "easy",
            "review_id": str(uuid4()),
        },
    )

    response = client.get(
        CARD_URL
    )

    state = response.json()["study"]

    assert state["review_count"] == 1

    assert len(state["reviews"]) == 1

    assert (
        state["reviews"][0]["rating"]
        == "easy"
    )