from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.services.daily_plan import DailyPlanService


NOW = datetime(
    2026,
    12,
    28,
    18,
    0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def service():
    sessions = MagicMock()
    sessions.list_sessions.return_value = []

    spoken = MagicMock()
    spoken.list_attempts.return_value = []

    vocabulary = MagicMock()

    vocabulary.memory.build_memory.return_value = (
        SimpleNamespace(cards=[])
    )

    vocabulary.get_summary.return_value = {
        "new_cards": 0,
        "due_cards": 0,
        "available_cards": 0,
        "warnings": [],
    }

    pronunciation = MagicMock()

    pronunciation.get_summary.return_value = {
        "topics": [],
        "warnings": [],
    }

    priorities = MagicMock()

    priorities.build_plan.return_value = (
        SimpleNamespace(
            learner_level=None,
            conversation_level="A2",
            lesson_topic_ids=[],
            conversation_topic_ids=[],
            warnings=[],
        )
    )

    lessons = MagicMock()
    lessons.get_lesson.return_value = None

    exercises = MagicMock()
    exercises.get_attempts.return_value = []

    return DailyPlanService(
        sessions=sessions,
        spoken=spoken,
        vocabulary=vocabulary,
        pronunciation=pronunciation,
        priorities=priorities,
        lessons=lessons,
        exercises=exercises,
        clock=lambda: NOW,
    )


def get_task(plan, task_id):
    return next(
        task
        for task in plan["tasks"]
        if task["task_id"] == task_id
    )


def create_spoken_attempt(
    exercise_type,
    reference=None,
    created_at=NOW.isoformat(),
):
    return SimpleNamespace(
        created_at=created_at,
        task=SimpleNamespace(
            exercise_type=exercise_type,
            reference_text_it=reference,
        ),
    )


def test_empty_daily_plan(service):
    plan = service.build_plan()

    assert plan["date"] == "2026-12-28"

    assert plan["completed_tasks"] == 0

    assert plan["total_tasks"] == 4

    assert get_task(
        plan,
        "vocabulary",
    )["status"] == "not_needed"

    assert get_task(
        plan,
        "grammar",
    )["status"] == "not_needed"


def test_conversation_progress(service):
    service.sessions.list_sessions.return_value = [
        {
            "status": "completed",
            "ended_at": NOW.isoformat(),
            "duration_seconds": 300,
        }
    ]

    task = get_task(
        service.build_plan(),
        "conversation",
    )

    assert task["completed"] == 300
    assert task["target"] == 900
    assert task["remaining"] == 600

    assert task["status"] == "in_progress"


def test_conversation_goal_completed(service):
    service.sessions.list_sessions.return_value = [
        {
            "status": "completed",
            "ended_at": NOW.isoformat(),
            "duration_seconds": 1000,
        }
    ]

    task = get_task(
        service.build_plan(),
        "conversation",
    )

    assert task["status"] == "completed"

    assert task["remaining"] == 0


def test_previous_day_excluded(service):
    service.sessions.list_sessions.return_value = [
        {
            "status": "completed",
            "ended_at": (
                "2026-12-27T15:00:00+00:00"
            ),
            "duration_seconds": 900,
        }
    ]

    assert get_task(
        service.build_plan(),
        "conversation",
    )["completed"] == 0


def test_active_session_excluded(service):
    service.sessions.list_sessions.return_value = [
        {
            "status": "in_progress",
            "ended_at": None,
            "duration_seconds": 900,
        }
    ]

    assert get_task(
        service.build_plan(),
        "conversation",
    )["completed"] == 0


def test_italian_local_date(service):
    value = datetime(
        2026,
        12,
        27,
        23,
        30,
        tzinfo=timezone.utc,
    )

    assert (
        service.get_date(value).isoformat()
        == "2026-12-28"
    )


def test_vocabulary_available(service):
    service.vocabulary.get_summary.return_value = {
        "new_cards": 9,
        "due_cards": 3,
        "available_cards": 12,
        "warnings": [],
    }

    task = get_task(
        service.build_plan(),
        "vocabulary",
    )

    assert task["target"] == 12

    assert task["status"] == "pending"


def test_vocabulary_limit(service):
    service.vocabulary.get_summary.return_value = {
        "new_cards": 100,
        "due_cards": 100,
        "available_cards": 200,
        "warnings": [],
    }

    task = get_task(
        service.build_plan(),
        "vocabulary",
    )

    assert task["target"] == 20


def test_completed_vocabulary_reviews(service):
    card = SimpleNamespace(
        card_id="card-1"
    )

    service.vocabulary.memory.build_memory.return_value = (
        SimpleNamespace(cards=[card])
    )

    service.vocabulary.get_state.return_value = (
        SimpleNamespace(
            reviews=[
                SimpleNamespace(
                    reviewed_at=NOW
                )
            ]
        )
    )

    task = get_task(
        service.build_plan(),
        "vocabulary",
    )

    assert task["completed"] == 1
    assert task["target"] == 1

    assert task["status"] == "completed"


def test_pronunciation_unique_words(service):
    service.spoken.list_attempts.return_value = [
        create_spoken_attempt(
            "pronunciation",
            "famiglia",
        ),
        create_spoken_attempt(
            "pronunciation",
            "famiglia",
        ),
        create_spoken_attempt(
            "pronunciation",
            "figlio",
        ),
    ]

    task = get_task(
        service.build_plan(),
        "pronunciation",
    )

    assert task["completed"] == 2

    assert task["target"] == 5


def test_shadowing_completed(service):
    service.spoken.list_attempts.return_value = [
        create_spoken_attempt(
            "shadowing",
            "Mi piace viaggiare.",
        )
    ]

    task = get_task(
        service.build_plan(),
        "shadowing",
    )

    assert task["status"] == "completed"

    assert get_task(
        service.build_plan(),
        "oral_response",
    )["completed"] == 0


def test_oral_response_completed(service):
    service.spoken.list_attempts.return_value = [
        create_spoken_attempt(
            "oral_response",
        )
    ]

    task = get_task(
        service.build_plan(),
        "oral_response",
    )

    assert task["status"] == "completed"


def test_old_spoken_attempts_excluded(service):
    service.spoken.list_attempts.return_value = [
        create_spoken_attempt(
            "oral_response",
            created_at=(
                "2026-12-27T10:00:00+00:00"
            ),
        )
    ]

    task = get_task(
        service.build_plan(),
        "oral_response",
    )

    assert task["completed"] == 0


def test_grammar_priority(service):
    priority = SimpleNamespace(
        topic_id="adverbial_constructions",
        topic_name="Costruzioni avverbiali",
    )

    priority_plan = (
        service.priorities.build_plan.return_value
    )

    priority_plan.lesson_topic_ids = [
        priority.topic_id
    ]

    priority_plan.get_topic = MagicMock(
        return_value=priority
    )

    task = get_task(
        service.build_plan(),
        "grammar",
    )

    assert task["target"] == 3

    assert task["details"]["topic_id"] == (
        "adverbial_constructions"
    )

    assert not task["details"]["lesson_available"]


def test_grammar_repeated_attempts(service):
    priority = SimpleNamespace(
        topic_id="adverbial_constructions",
        topic_name="Costruzioni avverbiali",
    )

    priority_plan = (
        service.priorities.build_plan.return_value
    )

    priority_plan.lesson_topic_ids = [
        priority.topic_id
    ]

    priority_plan.get_topic = MagicMock(
        return_value=priority
    )

    service.lessons.get_lesson.return_value = (
        SimpleNamespace(
            lesson_id="lesson-1",
            content=SimpleNamespace(
                exercises=[1, 2, 3, 4]
            ),
        )
    )

    service.exercises.get_attempts.return_value = [
        SimpleNamespace(
            exercise_index=index,
            submitted_at=NOW.isoformat(),
        )
        for index in [0, 0, 1]
    ]

    task = get_task(
        service.build_plan(),
        "grammar",
    )

    assert task["completed"] == 2

    assert task["status"] == "in_progress"


def test_personalized_pronunciation_words(service):
    service.pronunciation.get_summary.return_value = {
        "topics": [
            {
                "topic_id": (
                    "pronunciation_palatal_consonants"
                ),
                "words": [
                    "aglio",
                    "famiglia",
                    "figlio",
                ],
            }
        ],
        "warnings": [],
    }

    task = get_task(
        service.build_plan(),
        "pronunciation",
    )

    assert task["details"]["suggested_words"][:3] == [
        "aglio",
        "famiglia",
        "figlio",
    ]

    assert len(
        task["details"]["suggested_words"]
    ) == 5