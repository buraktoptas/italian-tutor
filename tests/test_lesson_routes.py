from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.lesson import (
    LessonRecord,
    LessonContent,
    LessonContext,
    LessonExample,
    LessonExercise,
)
from backend.routes import lessons as routes
from backend.services.analysis_usage import (
    AnalysisQuotaError,
)


TOPIC_ID = "adverbial_constructions"

LESSON_ID = str(uuid4())

ATTEMPT_ID = str(uuid4())

BASE_URL = f"/api/lessons/topics/{TOPIC_ID}"

LESSON_URL = f"{BASE_URL}/{LESSON_ID}"


@pytest.fixture
def lesson():
    return LessonRecord(
        lesson_id=LESSON_ID,
        prompt_version="1.0",
        created_at="2026-12-28T15:00:00+00:00",
        model="test-model",
        context=LessonContext(
            topic_id=TOPIC_ID,
            topic_name="Costruzioni avverbiali",
        ),
        content=LessonContent(
            title_it="Costruzioni avverbiali",
            title_tr="Zarf işlevli yapılar",
            introduction_tr="Konuya giriş.",
            explanation_tr="Konu açıklaması.",
            rules_tr=[
                "Fiili nitelemek için zarf kullanılır.",
            ],
            daily_usage_tr="Günlük kullanım.",
            examples=[
                LessonExample(
                    italian="Parlo lentamente.",
                    translation_tr="Yavaş konuşuyorum.",
                    explanation_tr="Zarf kullanımı.",
                )
                for _ in range(3)
            ],
            exercises=[
                LessonExercise(
                    exercise_type="multiple_choice",
                    instruction_tr="Doğru cevabı seç.",
                    question="Lo faccio ___ automatico.",
                    options=[
                        "in",
                        "da",
                        "con",
                        "su",
                    ],
                    answers=["in"],
                    explanation_tr=(
                        "In automatico doğru kalıptır."
                    ),
                )
                for _ in range(3)
            ],
            speaking_tasks_it=[
                "Descrivi la tua giornata."
            ],
            summary_tr="Konu özeti.",
        ),
    )


@pytest.fixture
def attempt():
    item = MagicMock()

    item.model_dump.return_value = {
        "attempt_id": ATTEMPT_ID,
        "topic_id": TOPIC_ID,
        "lesson_id": LESSON_ID,
        "exercise_index": 0,
        "answer": "in",
        "status": "correct",
        "expected_answers": ["in"],
        "evaluation_method": "local",
        "review": None,
    }

    return item


@pytest.fixture
def services(
    monkeypatch,
    lesson,
    attempt,
):
    lessons = MagicMock()

    lessons.get_lesson.return_value = lesson

    lessons.generate.return_value = lesson

    lessons.storage.list_lessons.return_value = [
        lesson
    ]

    lessons.get_summary.return_value = {
        "topic_id": TOPIC_ID,
        "available": True,
        "lesson_count": 1,
        "latest_lesson_id": LESSON_ID,
        "personalized": False,
    }

    exercises = MagicMock()

    exercises.submit_answer.return_value = (
        attempt
    )

    exercises.review_attempt.return_value = (
        attempt
    )

    exercises.get_attempt.return_value = (
        attempt
    )

    exercises.get_attempts.return_value = [
        attempt
    ]

    exercises.get_progress.return_value = {
        "total_exercises": 3,
        "correct_exercises": 1,
        "attempted_exercises": 1,
        "accuracy": 100,
    }

    priorities = MagicMock()

    priorities.build_plan.return_value.model_dump.return_value = {
        "priorities": [],
        "conversation_topic_ids": [],
        "lesson_topic_ids": [],
    }

    monkeypatch.setattr(
        routes,
        "lesson_service",
        lessons,
    )

    monkeypatch.setattr(
        routes,
        "exercise_service",
        exercises,
    )

    monkeypatch.setattr(
        routes,
        "learning_priority",
        priorities,
    )

    return lessons, exercises, priorities


@pytest.fixture
def client(services):
    app = FastAPI()

    app.include_router(routes.router)

    with TestClient(app) as client:
        yield client


def test_list_topics(client):
    response = client.get(
        "/api/lessons/topics"
    )

    assert response.status_code == 200

    topics = response.json()

    assert any(
        topic["topic_id"] == TOPIC_ID
        for topic in topics
    )

    assert all(
        "lesson" in topic
        for topic in topics
    )


def test_recommendations(client):
    response = client.get(
        "/api/lessons/recommendations"
    )

    assert response.status_code == 200

    assert "priorities" in response.json()


def test_topic_summary(client):
    response = client.get(
        f"{BASE_URL}/summary"
    )

    assert response.status_code == 200

    assert response.json()["available"] is True


def test_unknown_topic(client):
    response = client.get(
        "/api/lessons/topics/unknown/summary"
    )

    assert response.status_code == 404


def test_lesson_history(client):
    response = client.get(
        f"{BASE_URL}/history"
    )

    assert response.status_code == 200

    assert (
        response.json()[0]["lesson_id"]
        == LESSON_ID
    )


def test_latest_lesson(client):
    response = client.get(
        f"{BASE_URL}/latest"
    )

    assert response.status_code == 200

    assert (
        response.json()["lesson_id"]
        == LESSON_ID
    )


def test_answers_hidden(client):
    response = client.get(
        f"{BASE_URL}/latest"
    )

    assert response.status_code == 200

    exercises = (
        response.json()["content"]["exercises"]
    )

    for exercise in exercises:
        assert "answers" not in exercise

        assert "explanation_tr" not in exercise

        assert "question" in exercise

        assert "options" in exercise


def test_lesson_not_found(
    client,
    services,
):
    lessons, _, _ = services

    lessons.get_lesson.return_value = None

    response = client.get(
        f"{BASE_URL}/latest"
    )

    assert response.status_code == 404


def test_generate_lesson(
    client,
    services,
):
    lessons, _, _ = services

    response = client.post(
        f"{BASE_URL}/generate",
        json={},
    )

    assert response.status_code == 200

    lessons.generate.assert_called_once_with(
        TOPIC_ID,
        force=False,
    )


def test_force_generation(
    client,
    services,
):
    lessons, _, _ = services

    response = client.post(
        f"{BASE_URL}/generate",
        json={"force": True},
    )

    assert response.status_code == 200

    lessons.generate.assert_called_once_with(
        TOPIC_ID,
        force=True,
    )


def test_generation_busy(
    client,
    services,
):
    lessons, _, _ = services

    lessons.generate.side_effect = RuntimeError(
        "Another AI analysis or lesson "
        "generation is already running"
    )

    response = client.post(
        f"{BASE_URL}/generate",
        json={},
    )

    assert response.status_code == 409


def test_generation_quota(
    client,
    services,
):
    lessons, _, _ = services

    lessons.generate.side_effect = (
        AnalysisQuotaError("Quota exceeded")
    )

    response = client.post(
        f"{BASE_URL}/generate",
        json={},
    )

    assert response.status_code == 429


def test_get_lesson_by_id(client):
    response = client.get(
        LESSON_URL
    )

    assert response.status_code == 200

    assert (
        response.json()["lesson_id"]
        == LESSON_ID
    )


def test_invalid_lesson_id(client):
    response = client.get(
        f"{BASE_URL}/invalid-id"
    )

    assert response.status_code == 422


def test_get_progress(client):
    response = client.get(
        f"{LESSON_URL}/progress"
    )

    assert response.status_code == 200

    assert (
        response.json()["correct_exercises"]
        == 1
    )


def test_list_attempts(client):
    response = client.get(
        f"{LESSON_URL}/attempts"
    )

    assert response.status_code == 200

    assert (
        response.json()[0]["attempt_id"]
        == ATTEMPT_ID
    )


def test_submit_answer(
    client,
    services,
):
    _, exercises, _ = services

    response = client.post(
        f"{LESSON_URL}/attempts",
        json={
            "exercise_index": 0,
            "answer": "in",
        },
    )

    assert response.status_code == 201

    assert (
        response.json()["status"]
        == "correct"
    )

    assert (
        response.json()["expected_answers"]
        == ["in"]
    )

    exercises.submit_answer.assert_called_once_with(
        TOPIC_ID,
        LESSON_ID,
        0,
        "in",
    )

    exercises.review_attempt.assert_not_called()


@pytest.mark.parametrize(
    "index",
    [-1, 3, 100, True, 1.5],
)
def test_invalid_exercise_index(
    client,
    services,
    index,
):
    _, exercises, _ = services

    response = client.post(
        f"{LESSON_URL}/attempts",
        json={
            "exercise_index": index,
            "answer": "in",
        },
    )

    assert response.status_code == 422

    exercises.submit_answer.assert_not_called()


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "a" * 2001,
    ],
)
def test_invalid_answer(
    client,
    services,
    answer,
):
    _, exercises, _ = services

    response = client.post(
        f"{LESSON_URL}/attempts",
        json={
            "exercise_index": 0,
            "answer": answer,
        },
    )

    assert response.status_code == 422

    exercises.submit_answer.assert_not_called()


def test_answer_validation_error(
    client,
    services,
):
    _, exercises, _ = services

    exercises.evaluate.side_effect = ValueError(
        "Answer must match an available option"
    )

    response = client.post(
        f"{LESSON_URL}/attempts",
        json={
            "exercise_index": 0,
            "answer": "invalid",
        },
    )

    assert response.status_code == 422

    exercises.submit_answer.assert_not_called()


def test_get_attempt(client):
    response = client.get(
        f"{LESSON_URL}/attempts/{ATTEMPT_ID}"
    )

    assert response.status_code == 200

    assert (
        response.json()["attempt_id"]
        == ATTEMPT_ID
    )


def test_attempt_not_found(
    client,
    services,
):
    _, exercises, _ = services

    exercises.get_attempt.side_effect = ValueError(
        "Exercise attempt not found"
    )

    response = client.get(
        f"{LESSON_URL}/attempts/{ATTEMPT_ID}"
    )

    assert response.status_code == 404


def test_review_attempt(
    client,
    services,
):
    _, exercises, _ = services

    response = client.post(
        f"{LESSON_URL}/attempts/{ATTEMPT_ID}/review"
    )

    assert response.status_code == 200

    exercises.review_attempt.assert_called_once_with(
        TOPIC_ID,
        LESSON_ID,
        ATTEMPT_ID,
    )


def test_review_busy(
    client,
    services,
):
    _, exercises, _ = services

    exercises.review_attempt.side_effect = (
        RuntimeError(
            "Another AI task is already running"
        )
    )

    response = client.post(
        f"{LESSON_URL}/attempts/{ATTEMPT_ID}/review"
    )

    assert response.status_code == 409


def test_review_quota(
    client,
    services,
):
    _, exercises, _ = services

    exercises.review_attempt.side_effect = (
        AnalysisQuotaError("Quota exceeded")
    )

    response = client.post(
        f"{LESSON_URL}/attempts/{ATTEMPT_ID}/review"
    )

    assert response.status_code == 429


def test_invalid_attempt_id(client):
    response = client.get(
        f"{LESSON_URL}/attempts/invalid-id"
    )

    assert response.status_code == 422