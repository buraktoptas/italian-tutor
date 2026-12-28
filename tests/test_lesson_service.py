from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.analysis import CEFRLevel

from backend.models.lesson import (
    ExerciseType,
    LessonContent,
    LessonContext,
    LessonExercise,
    LessonRecord,
)
from backend.models.error_memory import ErrorMemory

from backend.services.lesson_service import (
    LessonService,
)
from backend.services.lesson_storage import (
    LessonStorage,
)


TOPIC_ID = "adverbial_constructions"


@pytest.fixture
def storage(tmp_path):
    return LessonStorage(
        base_dir=tmp_path
    )


@pytest.fixture
def context():
    return LessonContext(
        topic_id=TOPIC_ID,
        topic_name="Costruzioni avverbiali",
        conversation_level=CEFRLevel.A2,
    )


@pytest.fixture
def exercise():
    return {
        "exercise_type": "multiple_choice",
        "instruction_tr": "Doğru cevabı seç.",
        "question": "Lo faccio ___ automatico.",
        "options": [
            "in",
            "di",
            "da",
            "su",
        ],
        "answers": ["in"],
        "explanation_tr": (
            "'In automatico' doğru kalıptır."
        ),
    }


@pytest.fixture
def record(context, exercise):
    content = LessonContent(
        title_it="Costruzioni avverbiali",
        title_tr="Zarf yapıları",
        introduction_tr="Zarf yapılarını öğrenelim.",
        explanation_tr="Eylemin nasıl yapıldığını anlatır.",
        rules_tr=[
            "Kalıpları birlikte öğren."
        ],
        daily_usage_tr="Günlük dilde sık kullanılır.",
        examples=[
            {
                "italian": sentence,
                "translation_tr": translation,
                "explanation_tr": explanation,
            }
            for sentence, translation, explanation in [
                (
                    "Lo faccio in automatico.",
                    "Otomatik olarak yapıyorum.",
                    "Kalıplaşmış ifade.",
                ),
                (
                    "Parla con calma.",
                    "Sakin konuş.",
                    "Eylemin biçimini belirtir.",
                ),
                (
                    "Miglioro a poco a poco.",
                    "Yavaş yavaş gelişiyorum.",
                    "Aşamalı ilerleme.",
                ),
            ]
        ],
        exercises=[
            LessonExercise(**exercise)
            for _ in range(3)
        ],
        speaking_tasks_it=[
            "Descrivi la tua routine."
        ],
        summary_tr="Zarf yapılarını pratik et.",
    )

    return LessonRecord(
        lesson_id=str(uuid4()),
        created_at=datetime.now(
            timezone.utc
        ).isoformat(),
        prompt_version="1.0",
        model="test-model",
        context=context,
        content=content,
        usage={
            "total_token_count": 1000
        },
    )


@pytest.fixture
def service(storage, record, monkeypatch):
    retry = MagicMock()

    retry.analyze.return_value = record

    instance = LessonService(
        storage=storage,
        retry_factory=MagicMock(
            return_value=retry
        ),
    )

    monkeypatch.setattr(
        instance,
        "build_context",
        MagicMock(
            return_value=record.context
        ),
    )

    return instance


def test_valid_multiple_choice(exercise):
    result = LessonExercise(**exercise)

    assert result.exercise_type == (
        ExerciseType.MULTIPLE_CHOICE
    )


def test_duplicate_options_rejected(exercise):
    exercise["options"] = [
        "in", "in", "da", "su"
    ]

    with pytest.raises(ValueError):
        LessonExercise(**exercise)


def test_answer_not_in_options_rejected(exercise):
    exercise["answers"] = ["con"]

    with pytest.raises(ValueError):
        LessonExercise(**exercise)


def test_non_multiple_choice_rejects_options(
    exercise,
):
    exercise["exercise_type"] = (
        "fill_in_the_blank"
    )

    with pytest.raises(ValueError):
        LessonExercise(**exercise)


def test_missing_lesson(storage):
    assert storage.get_latest(TOPIC_ID) is None


def test_save_and_read_lesson(storage, record):
    storage.save(record)

    result = storage.get_lesson(
        TOPIC_ID,
        record.lesson_id,
    )

    assert result == record


def test_duplicate_lesson_id_rejected(
    storage,
    record,
):
    storage.save(record)

    with pytest.raises(ValueError):
        storage.save(record)


def test_unknown_topic_rejected(storage):
    with pytest.raises(ValueError):
        storage.get_latest(
            "unknown_topic"
        )


def test_invalid_lesson_id_rejected(storage):
    with pytest.raises(ValueError):
        storage.get_lesson(
            TOPIC_ID,
            "../invalid",
        )


def test_multiple_lesson_versions(
    storage,
    record,
):
    storage.save(record)

    updated = record.model_copy(
        update={
            "lesson_id": str(uuid4()),
            "created_at": (
                "2099-01-01T00:00:00+00:00"
            ),
        }
    )

    storage.save(updated)

    assert len(
        storage.list_lessons(TOPIC_ID)
    ) == 2

    assert storage.get_latest(
        TOPIC_ID
    ) == updated


def test_list_saved_topics(storage, record):
    storage.save(record)

    assert storage.list_saved_topics() == [
        TOPIC_ID
    ]


def test_generate_lesson(service, storage, record):
    result = service.generate(
        TOPIC_ID
    )

    assert result == record

    assert storage.get_latest(
        TOPIC_ID
    ) == record

    retry = service.retry_factory.return_value

    retry.analyze.assert_called_once_with(
        TOPIC_ID
    )

    retry.close.assert_called_once()


def test_existing_lesson_skips_api(
    service,
    storage,
    record,
):
    storage.save(record)

    assert service.generate(
        TOPIC_ID
    ) == record

    service.retry_factory.assert_not_called()

    service.build_context.assert_not_called()


def test_force_generates_new_version(
    service,
    storage,
    record,
):
    storage.save(record)

    updated = record.model_copy(
        update={
            "lesson_id": str(uuid4()),
            "created_at": (
                "2099-01-01T00:00:00+00:00"
            ),
        }
    )

    retry = service.retry_factory.return_value

    retry.analyze.return_value = updated

    result = service.generate(
        TOPIC_ID,
        force=True,
    )

    assert result == updated

    assert len(
        storage.list_lessons(TOPIC_ID)
    ) == 2


def test_failed_generation_preserves_old_lesson(
    service,
    storage,
    record,
):
    storage.save(record)

    retry = service.retry_factory.return_value

    retry.analyze.side_effect = (
        RuntimeError("Model unavailable")
    )

    with pytest.raises(RuntimeError):
        service.generate(
            TOPIC_ID,
            force=True,
        )

    assert storage.get_latest(
        TOPIC_ID
    ) == record

    retry.close.assert_called_once()


def test_lesson_summary_without_record(service):
    summary = service.get_summary(
        TOPIC_ID
    )

    assert not summary["available"]
    assert summary["lesson_count"] == 0


def test_lesson_summary_with_record(
    service,
    storage,
    record,
):
    storage.save(record)

    summary = service.get_summary(
        TOPIC_ID
    )

    assert summary["available"]
    assert summary["lesson_count"] == 1

    assert (
        summary["latest_lesson_id"]
        == record.lesson_id
    )


def test_general_lesson_context(storage):
    service = LessonService(
        storage=storage
    )

    memory = ErrorMemory(
        generated_at="2026-01-01T00:00:00+00:00"
    )

    cefr = SimpleNamespace(
        overall=SimpleNamespace(
            estimated_level=None,
            provisional_level=CEFRLevel.A2,
            observations=[],
        )
    )

    context = service.build_context(
        TOPIC_ID,
        memory=memory,
        cefr=cefr,
    )

    assert context.source_errors == []
    assert not context.personalized

    assert context.conversation_level == (
        CEFRLevel.A2
    )