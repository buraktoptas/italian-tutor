from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.services.speaking_practice import (
    SpeakingPracticeService,
)


@pytest.fixture
def service():
    errors = MagicMock()

    errors.build_memory.return_value = (
        SimpleNamespace(topics=[])
    )

    vocabulary = MagicMock()

    vocabulary.build_memory.return_value = (
        SimpleNamespace(cards=[])
    )

    lessons = MagicMock()

    lessons.get_lesson.return_value = None

    storage = MagicMock()

    storage.list_attempts.return_value = []

    return SpeakingPracticeService(
        errors=errors,
        analyses=MagicMock(),
        lessons=lessons,
        vocabulary=vocabulary,
        storage=storage,
    )


def create_card(
    expression="fare freddo",
    examples=None,
    archived=False,
):
    return SimpleNamespace(
        expression=expression,
        examples_it=(
            examples
            if examples is not None
            else [
                "Ieri sera faceva molto freddo."
            ]
        ),
        archived=archived,
    )


def test_empty_suggestions(service):
    assert service.build_suggestions(
        "shadowing"
    ) == []


def test_vocabulary_shadowing(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[create_card()]
        )
    )

    suggestions = service.build_suggestions(
        "shadowing"
    )

    assert len(suggestions) == 1

    suggestion = suggestions[0]

    assert suggestion.source == "vocabulary"

    assert suggestion.task.reference_text_it == (
        "Ieri sera faceva molto freddo."
    )


def test_vocabulary_oral_response(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[create_card()]
        )
    )

    suggestions = service.build_suggestions(
        "oral_response"
    )

    assert len(suggestions) == 1

    assert suggestions[0].task.reference_text_it is None

    assert "fare freddo" in (
        suggestions[0].task.prompt_it
    )


def test_archived_vocabulary_excluded(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[
                create_card(archived=True)
            ]
        )
    )

    assert service.build_suggestions(
        "shadowing"
    ) == []


def test_duplicate_sentences_removed(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[
                create_card(),
                create_card(
                    expression="molto freddo"
                ),
            ]
        )
    )

    suggestions = service.build_suggestions(
        "shadowing"
    )

    assert len(suggestions) == 1


def test_unpracticed_tasks_first(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[
                create_card(
                    examples=[
                        "Oggi fa molto freddo.",
                        "Domani farà molto freddo.",
                    ]
                )
            ]
        )
    )

    service.storage.list_attempts.return_value = [
        SimpleNamespace(
            task=SimpleNamespace(
                reference_text_it=(
                    "Oggi fa molto freddo."
                ),
                prompt_it="Ripeti.",
            )
        )
    ]

    suggestions = service.build_suggestions(
        "shadowing"
    )

    assert suggestions[0].task.reference_text_it == (
        "Domani farà molto freddo."
    )


def test_long_sentences_excluded(service):
    service.vocabulary.build_memory.return_value = (
        SimpleNamespace(
            cards=[
                create_card(
                    examples=[
                        " ".join(
                            ["parola"] * 30
                        )
                    ]
                )
            ]
        )
    )

    assert service.build_suggestions(
        "shadowing"
    ) == []


def test_unsupported_exercise_type(service):
    with pytest.raises(ValueError):
        service.build_suggestions(
            "pronunciation"
        )


def test_conversation_error_shadowing(service):
    occurrence = SimpleNamespace(
        session_id="session-1",
        analysis_version=1,
        attempt_id="attempt-1",
        observed_at="2027-01-01T10:00:00+00:00",
        original="il tempo faceva freddo",
        corrected="faceva freddo",
    )

    topic = SimpleNamespace(
        topic_id="literal_translation",
        occurrences=[occurrence],
    )

    service.errors.build_memory.return_value = (
        SimpleNamespace(topics=[topic])
    )

    service.analyses.get_analysis.return_value = (
        SimpleNamespace(
            result=SimpleNamespace(
                mistakes=[
                    SimpleNamespace(
                        topic_id="literal_translation",
                        original=(
                            "il tempo faceva freddo"
                        ),
                        corrected="faceva freddo",
                        possible_transcription_error=False,
                        examples_it=[
                            "Ieri faceva molto freddo."
                        ],
                    )
                ]
            )
        )
    )

    suggestions = service.build_suggestions(
        "shadowing"
    )

    assert len(suggestions) == 1

    assert suggestions[0].source == (
        "conversation_error"
    )

    assert suggestions[0].task.topic_id == (
        "literal_translation"
    )


def test_lesson_oral_response(service):
    service.errors.build_memory.return_value = (
        SimpleNamespace(
            topics=[
                SimpleNamespace(
                    topic_id="adverbial_constructions",
                    occurrences=[],
                )
            ]
        )
    )

    service.lessons.get_lesson.return_value = (
        SimpleNamespace(
            content=SimpleNamespace(
                speaking_tasks_it=[
                    "Descrivi la tua routine quotidiana."
                ]
            )
        )
    )

    suggestions = service.build_suggestions(
        "oral_response"
    )

    assert len(suggestions) == 1

    assert suggestions[0].source == "lesson"

    assert suggestions[0].task.topic_id == (
        "adverbial_constructions"
    )