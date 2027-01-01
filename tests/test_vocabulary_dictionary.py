from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.models.analysis import VocabularySuggestion
from backend.models.vocabulary_memory import (
    VocabularyCard,
    VocabularyObservation,
)
from backend.services.vocabulary_dictionary import (
    VocabularyDictionary,
)
from backend.services.vocabulary_memory import (
    VocabularyMemoryService,
)


@pytest.fixture
def dictionary(tmp_path):
    return VocabularyDictionary(
        tmp_path / "dictionary.json"
    )


@pytest.fixture
def service(dictionary):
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
        dictionary=dictionary,
    )


def create_source_card(
    service,
    version=1,
    meaning="hata yapmak",
):
    return VocabularyCard(
        card_id=service.create_card_id(
            "sbagliare"
        ),
        expression="sbagliare",
        normalized_expression="sbagliare",
        observations=[
            VocabularyObservation(
                session_id="session-1",
                analysis_version=version,
                observed_at=(
                    "2027-01-01T10:00:00+00:00"
                ),
                suggestion=VocabularySuggestion(
                    expression="sbagliare",
                    meaning_tr=meaning,
                    explanation_tr=(
                        "Hata yapmak anlamına gelir."
                    ),
                    language_register="neutral",
                    examples_it=[
                        "Tutti possono sbagliare."
                    ],
                    reason_tr="Faydalı bir fiil.",
                ),
            )
        ],
    )


def test_empty_dictionary(dictionary):
    assert dictionary.load() == {}


def test_sync_saves_card(service, dictionary):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    saved = dictionary.load()

    assert card.card_id in saved

    assert saved[card.card_id] == card


def test_card_survives_missing_source(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    memory = service.build_memory()

    assert memory.card_count == 1

    assert memory.get_card(
        card.card_id
    ) is not None


def test_sync_does_not_duplicate_observations(
    service,
    dictionary,
):
    card = create_source_card(service)

    for _ in range(3):
        dictionary.sync(
            [card],
            service.normalize_expression,
        )

    saved = dictionary.load()[card.card_id]

    assert saved.observation_count == 1


def test_sync_updates_analysis_version(
    service,
    dictionary,
):
    first = create_source_card(
        service,
        version=1,
    )

    second = create_source_card(
        service,
        version=2,
    )

    dictionary.sync(
        [first],
        service.normalize_expression,
    )

    dictionary.sync(
        [second],
        service.normalize_expression,
    )

    saved = dictionary.load()[first.card_id]

    assert saved.observation_count == 1

    assert (
        saved.observations[0].analysis_version
        == 2
    )


def test_manual_card_creation(service):
    card = service.add_card(
        expression="andare d'accordo",
        meanings_tr=["iyi anlaşmak"],
        examples_it=[
            "Andiamo molto d'accordo."
        ],
    )

    assert card.manually_added

    assert card.observation_count == 0

    assert card.meanings_tr == [
        "iyi anlaşmak"
    ]

    assert service.build_memory().card_count == 1


def test_duplicate_manual_card(service):
    service.add_card(
        "sbagliare",
        ["hata yapmak"],
    )

    with pytest.raises(
        ValueError,
        match="already exists",
    ):
        service.add_card(
            "  SBAGLIARE  ",
            ["yanılmak"],
        )


def test_update_manual_meaning(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    updated = service.update_card(
        card.card_id,
        manual_meanings_tr=[
            "yanılmak",
            "hata yapmak",
        ],
        notes="Günlük konuşmada kullan.",
        favorite=True,
    )

    assert updated.meanings_tr == [
        "yanılmak",
        "hata yapmak",
    ]

    assert updated.favorite is True

    assert updated.observation_count == 1

    assert (
        updated.observations[0]
        .suggestion.meaning_tr
        == "hata yapmak"
    )


def test_ai_sync_preserves_manual_changes(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    service.update_card(
        card.card_id,
        manual_meanings_tr=["yanılmak"],
        favorite=True,
    )

    incoming = create_source_card(
        service,
        version=2,
        meaning="yanlış yapmak",
    )

    dictionary.sync(
        [incoming],
        service.normalize_expression,
    )

    saved = dictionary.load()[card.card_id]

    assert saved.meanings_tr == ["yanılmak"]

    assert saved.favorite is True

    assert saved.observation_count == 2


def test_reset_to_automatic_meaning(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    service.update_card(
        card.card_id,
        manual_meanings_tr=["yanılmak"],
    )

    updated = service.update_card(
        card.card_id,
        manual_meanings_tr=None,
    )

    assert updated.meanings_tr == [
        "hata yapmak"
    ]


def test_archive_and_restore(service):
    card = service.add_card(
        "sbagliare",
        ["hata yapmak"],
    )

    service.update_card(
        card.card_id,
        archived=True,
    )

    assert service.build_memory().card_count == 0

    archived = service.build_memory(
        include_archived=True
    )

    assert archived.card_count == 1

    assert archived.cards[0].archived

    service.update_card(
        card.card_id,
        archived=False,
    )

    restored = service.build_memory()

    assert restored.card_count == 1

    assert restored.cards[0].card_id == card.card_id


def test_archive_survives_sync(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    service.update_card(
        card.card_id,
        archived=True,
    )

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    assert service.build_memory().card_count == 0


def test_empty_expression_rejected(service):
    with pytest.raises(ValueError):
        service.add_card(
            "   ",
            ["test"],
        )


def test_empty_meaning_rejected(service):
    with pytest.raises(ValueError):
        service.add_card(
            "casa",
            [""],
        )


def test_cannot_remove_only_meaning(service):
    card = service.add_card(
        "casa",
        ["ev"],
    )

    with pytest.raises(ValueError):
        service.update_card(
            card.card_id,
            manual_meanings_tr=None,
        )


def test_card_id_cannot_be_modified(service):
    card = service.add_card(
        "casa",
        ["ev"],
    )

    with pytest.raises(ValueError):
        service.update_card(
            card.card_id,
            card_id="different-id",
        )


def test_persistence_after_restart(
    service,
    dictionary,
):
    card = service.add_card(
        "casa",
        ["ev"],
        notes="Kişisel not.",
        favorite=True,
    )

    reopened = VocabularyDictionary(
        dictionary.path
    )

    saved = reopened.load()[card.card_id]

    assert saved.notes == "Kişisel not."

    assert saved.favorite is True

    assert saved.meanings_tr == ["ev"]


def test_unchanged_sync_does_not_rewrite(
    service,
    dictionary,
):
    card = create_source_card(service)

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    dictionary.save = MagicMock()

    dictionary.sync(
        [card],
        service.normalize_expression,
    )

    dictionary.save.assert_not_called()