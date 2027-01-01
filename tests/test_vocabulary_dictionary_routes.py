from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routes import vocabulary as routes
from backend.services.vocabulary_dictionary import (
    VocabularyDictionary,
)
from backend.services.vocabulary_memory import (
    VocabularyMemoryService,
)
from backend.services.vocabulary_review import (
    VocabularyReviewService,
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    profiles = MagicMock()

    profiles.build_profile.return_value = (
        SimpleNamespace(
            sessions=[],
            warnings=[],
        )
    )

    memory = VocabularyMemoryService(
        profiles=profiles,
        analyses=MagicMock(),
        dictionary=VocabularyDictionary(
            tmp_path / "dictionary.json"
        ),
    )

    reviews = VocabularyReviewService(
        memory=memory,
        base_dir=tmp_path / "reviews",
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

    return TestClient(app)


BASE = "/api/vocabulary"


def create_card(client):
    response = client.post(
        f"{BASE}/cards",
        json={
            "expression": "sbagliare",
            "meanings_tr": ["hata yapmak"],
            "examples_it": [
                "Tutti possono sbagliare."
            ],
        },
    )

    assert response.status_code == 201

    return response.json()


def test_create_manual_card(client):
    card = create_card(client)

    assert card["manually_added"] is True

    assert card["status"] == "new"

    assert card["study"] is None

    assert card["meanings_tr"] == [
        "hata yapmak"
    ]


def test_duplicate_card(client):
    create_card(client)

    response = client.post(
        f"{BASE}/cards",
        json={
            "expression": " SBAGLIARE ",
            "meanings_tr": ["yanılmak"],
        },
    )

    assert response.status_code == 409


def test_invalid_meaning(client):
    response = client.post(
        f"{BASE}/cards",
        json={
            "expression": "casa",
            "meanings_tr": [""],
        },
    )

    assert response.status_code == 422


def test_update_card(client):
    card = create_card(client)

    response = client.patch(
        f"{BASE}/cards/{card['card_id']}",
        json={
            "manual_meanings_tr": [
                "yanılmak",
                "hata yapmak",
            ],
            "manual_examples_it": [
                "Non voglio sbagliare."
            ],
            "notes": "Günlük konuşmada kullan.",
            "favorite": True,
        },
    )

    assert response.status_code == 200

    updated = response.json()

    assert updated["favorite"] is True

    assert updated["notes"] == (
        "Günlük konuşmada kullan."
    )

    assert updated["meanings_tr"] == [
        "yanılmak",
        "hata yapmak",
    ]

    assert updated["examples_it"] == [
        "Non voglio sbagliare."
    ]


def test_unknown_card(client):
    response = client.patch(
        f"{BASE}/cards/{'a' * 64}",
        json={"favorite": True},
    )

    assert response.status_code == 404


def test_empty_update(client):
    card = create_card(client)

    response = client.patch(
        f"{BASE}/cards/{card['card_id']}",
        json={},
    )

    assert response.status_code == 422


def test_id_is_immutable(client):
    card = create_card(client)

    response = client.patch(
        f"{BASE}/cards/{card['card_id']}",
        json={
            "card_id": "different-id"
        },
    )

    assert response.status_code == 422


def test_archive_and_restore(client):
    card = create_card(client)

    card_id = card["card_id"]

    response = client.patch(
        f"{BASE}/cards/{card_id}",
        json={"archived": True},
    )

    assert response.status_code == 200

    assert response.json()["status"] == "archived"

    assert client.get(
        f"{BASE}/cards"
    ).json() == []

    archived = client.get(
        f"{BASE}/cards?include_archived=true"
    ).json()

    assert len(archived) == 1

    assert archived[0]["archived"] is True

    detail = client.get(
        f"{BASE}/cards/{card_id}"
    )

    assert detail.status_code == 200

    response = client.patch(
        f"{BASE}/cards/{card_id}",
        json={"archived": False},
    )

    assert response.status_code == 200

    assert response.json()["status"] == "new"

    active = client.get(
        f"{BASE}/cards"
    ).json()

    assert len(active) == 1


def test_archived_card_excluded_from_queue(client):
    card = create_card(client)

    response = client.patch(
        f"{BASE}/cards/{card['card_id']}",
        json={"archived": True},
    )

    assert response.status_code == 200

    assert client.get(
        f"{BASE}/queue"
    ).json() == []

    summary = client.get(
        f"{BASE}/summary"
    ).json()

    assert summary["available_cards"] == 0


def test_review_history_survives_archive(client):
    card = create_card(client)

    card_id = card["card_id"]

    response = client.post(
        f"{BASE}/cards/{card_id}/review",
        json={
            "rating": "good",
            "review_id": str(uuid4()),
        },
    )

    assert response.status_code == 200

    assert response.json()["review_count"] == 1

    archived = client.patch(
        f"{BASE}/cards/{card_id}",
        json={"archived": True},
    )

    assert archived.status_code == 200

    restored = client.patch(
        f"{BASE}/cards/{card_id}",
        json={"archived": False},
    )

    assert restored.status_code == 200

    detail = client.get(
        f"{BASE}/cards/{card_id}"
    ).json()

    assert detail["study"]["review_count"] == 1

    assert detail["status"] == "scheduled"


def test_invalid_null_favorite(client):
    card = create_card(client)

    response = client.patch(
        f"{BASE}/cards/{card['card_id']}",
        json={"favorite": None},
    )

    assert response.status_code == 422