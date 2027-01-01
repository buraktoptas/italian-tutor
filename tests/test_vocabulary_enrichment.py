from threading import Lock
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.models.vocabulary_enrichment import (
    VocabularyEnrichmentRecord,
)

from backend.services.vocabulary_dictionary import (
    VocabularyDictionary,
)

from backend.services.vocabulary_memory import (
    VocabularyMemoryService,
)

from backend.services.vocabulary_enrichment_service import (
    VocabularyEnrichmentService,
    VocabularyEnrichmentBusyError,
    VocabularyEnrichmentInputError,
)


@pytest.fixture
def memory(tmp_path):
    profiles = MagicMock()

    profiles.build_profile.return_value = (
        SimpleNamespace(
            sessions=[],
            warnings=[],
        )
    )

    return VocabularyMemoryService(
        profiles=profiles,
        analyses=MagicMock(),
        dictionary=VocabularyDictionary(
            tmp_path / "dictionary.json"
        ),
    )


@pytest.fixture
def record():
    return VocabularyEnrichmentRecord(
        prompt_version="1.0",
        expression="cavarsela",
        model="test-model",
        created_at="2027-01-01T10:00:00+00:00",
        content={
            "valid_expression": True,
            "meanings_tr": [
                "başının çaresine bakmak",
                "idare etmek",
            ],
            "part_of_speech_it": (
                "verbo pronominale"
            ),
            "estimated_level": "B1",
            "explanation_tr": (
                "Bir durumun üstesinden gelmek."
            ),
            "examples": [
                {
                    "italian": (
                        "Me la cavo bene."
                    ),
                    "translation_tr": (
                        "İyi idare ediyorum."
                    ),
                },
                {
                    "italian": (
                        "Non preoccuparti, me la caverò."
                    ),
                    "translation_tr": (
                        "Merak etme, başımın "
                        "çaresine bakarım."
                    ),
                },
            ],
            "related_expressions": [
                "farcela",
                "arrangiarsi",
            ],
        },
        usage={
            "total_token_count": 500,
        },
    )


@pytest.fixture
def service(memory, record):
    retry_factory = MagicMock()

    retry_factory.return_value.analyze.return_value = (
        record
    )

    return VocabularyEnrichmentService(
        memory=memory,
        retry_factory=retry_factory,
        lock=Lock(),
    )


def test_generate_and_save(service):
    card, created = service.enrich(
        "cavarsela"
    )

    assert created is True

    assert card.expression == "cavarsela"

    assert card.enrichment is not None

    assert card.meanings_tr == [
        "başının çaresine bakmak",
        "idare etmek",
    ]

    assert len(card.examples_it) == 2

    assert service.memory.build_memory().card_count == 1

    service.retry_factory.assert_called_once()


def test_existing_word_uses_cache(service):
    first, created = service.enrich(
        "cavarsela"
    )

    assert created is True

    second, created = service.enrich(
        "  CAVARSELA  "
    )

    assert created is False

    assert first.card_id == second.card_id

    service.retry_factory.assert_called_once()


def test_existing_manual_card_no_ai(service):
    original = service.memory.add_card(
        "cavarsela",
        ["idare etmek"],
    )

    card, created = service.enrich(
        "cavarsela"
    )

    assert created is False

    assert card.card_id == original.card_id

    service.retry_factory.assert_not_called()


def test_archived_card_no_ai(service):
    original = service.memory.add_card(
        "cavarsela",
        ["idare etmek"],
    )

    service.memory.update_card(
        original.card_id,
        archived=True,
    )

    card, created = service.enrich(
        "cavarsela"
    )

    assert created is False

    assert card.archived is True

    service.retry_factory.assert_not_called()


def test_invalid_expression_not_saved(service):
    invalid_record = (
        VocabularyEnrichmentRecord(
            prompt_version="1.0",
            expression="cavarsela",
            model="test-model",
            created_at=(
                "2027-01-01T10:00:00+00:00"
            ),
            content={
                "valid_expression": False,
                "feedback_tr": (
                    "Geçersiz ifade."
                ),
            },
        )
    )

    service.retry_factory.return_value.analyze.return_value = (
        invalid_record
    )

    with pytest.raises(
        VocabularyEnrichmentInputError
    ):
        service.enrich("cavarsela")

    assert service.memory.build_memory().card_count == 0

    assert not service.lock.locked()


def test_empty_expression(service):
    with pytest.raises(
        VocabularyEnrichmentInputError
    ):
        service.enrich("    ")

    service.retry_factory.assert_not_called()


def test_ai_operation_already_running(service):
    service.lock.acquire()

    try:
        with pytest.raises(
            VocabularyEnrichmentBusyError
        ):
            service.enrich("cavarsela")

    finally:
        service.lock.release()

    service.retry_factory.assert_not_called()


def test_failure_releases_lock(service):
    service.retry_factory.return_value.analyze.side_effect = (
        RuntimeError("AI test failure")
    )

    with pytest.raises(
        RuntimeError,
        match="AI test failure",
    ):
        service.enrich("cavarsela")

    assert not service.lock.locked()

    service.retry_factory.return_value.close.assert_called_once()

    assert service.memory.build_memory().card_count == 0


def test_manual_override_preserves_ai_data(service):
    card, _ = service.enrich(
        "cavarsela"
    )

    updated = service.memory.update_card(
        card.card_id,
        manual_meanings_tr=[
            "bir şekilde üstesinden gelmek"
        ],
    )

    assert updated.meanings_tr == [
        "bir şekilde üstesinden gelmek"
    ]

    assert updated.enrichment.content.meanings_tr == [
        "başının çaresine bakmak",
        "idare etmek",
    ]

    restored = service.memory.update_card(
        card.card_id,
        manual_meanings_tr=None,
    )

    assert restored.meanings_tr == [
        "başının çaresine bakmak",
        "idare etmek",
    ]