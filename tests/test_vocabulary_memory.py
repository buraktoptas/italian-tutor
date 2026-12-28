from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.analysis import VocabularySuggestion
from backend.services.vocabulary_memory import (
    VocabularyMemoryService,
)


@pytest.fixture
def service():
    analyses = MagicMock()

    profiles = MagicMock()

    profiles.build_profile.return_value = (
        SimpleNamespace(
            sessions=[],
            warnings=[],
        )
    )

    return VocabularyMemoryService(
        analyses=analyses,
        profiles=profiles,
    )


def create_suggestion(
    expression="staccare la spina",
    meaning_tr="Kafa dağıtmak",
):
    return VocabularySuggestion(
        expression=expression,
        meaning_tr=meaning_tr,
        explanation_tr="Günlük konuşmada kullanılır.",
        language_register="informal",
        estimated_level="B1",
        examples_it=[
            "Ho bisogno di staccare la spina."
        ],
        related_expressions=[
            "rilassarsi",
            "prendersi una pausa",
        ],
        reason_tr="Doğal konuşma için yararlıdır.",
    )


def create_session(
    started_at="2026-12-28T12:00:00+00:00",
    version=1,
):
    return SimpleNamespace(
        session_id=str(uuid4()),
        analysis_version=version,
        started_at=started_at,
    )


def create_record(session, suggestions):
    return SimpleNamespace(
        session_id=session.session_id,
        result=SimpleNamespace(
            vocabulary_suggestions=suggestions,
        ),
    )


def set_sources(service, sources):
    sessions = [
        session
        for session, _ in sources
    ]

    records = {
        session.session_id: record
        for session, record in sources
    }

    service.profiles.build_profile.return_value = (
        SimpleNamespace(
            sessions=sessions,
            warnings=[],
        )
    )

    service.analyses.get_analysis.side_effect = (
        lambda session_id, version: (
            records[session_id]
        )
    )


def test_empty_memory(service):
    summary = service.get_summary()

    assert summary["total_cards"] == 0
    assert summary["total_observations"] == 0
    assert summary["source_sessions"] == 0
    assert summary["warnings"] == []


@pytest.mark.parametrize(
    "expression",
    [
        "staccare la spina",
        "Staccare la Spina",
        "  staccare la spina  ",
        "staccare    la spina",
    ],
)
def test_normalization(
    service,
    expression,
):
    assert (
        service.normalize_expression(expression)
        == "staccare la spina"
    )


def test_apostrophe_normalization(service):
    assert service.normalize_expression(
        "l’italiano"
    ) == service.normalize_expression(
        "l'italiano"
    )


def test_accents_preserved(service):
    assert service.normalize_expression(
        "e"
    ) != service.normalize_expression(
        "è"
    )


def test_stable_card_id(service):
    assert service.create_card_id(
        "Staccare la spina"
    ) == service.create_card_id(
        " staccare la spina "
    )


def test_different_card_ids(service):
    assert service.create_card_id(
        "rilassarsi"
    ) != service.create_card_id(
        "ripassare"
    )


def test_extract_vocabulary(service):
    session = create_session()

    record = create_record(
        session,
        [create_suggestion()],
    )

    set_sources(
        service,
        [(session, record)],
    )

    memory = service.build_memory()

    assert memory.card_count == 1

    assert memory.observation_count == 1

    assert memory.source_session_count == 1

    assert (
        memory.cards[0].expression
        == "staccare la spina"
    )

    assert memory.cards[0].meanings_tr == [
        "Kafa dağıtmak"
    ]


def test_duplicate_in_same_session(
    service,
):
    session = create_session()

    record = create_record(
        session,
        [
            create_suggestion(),
            create_suggestion(),
        ],
    )

    set_sources(
        service,
        [(session, record)],
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 1

    assert summary["total_observations"] == 1


def test_same_expression_in_multiple_sessions(
    service,
):
    first = create_session(
        "2026-12-25T12:00:00+00:00"
    )

    second = create_session(
        "2026-12-28T12:00:00+00:00"
    )

    first_record = create_record(
        first,
        [create_suggestion()],
    )

    second_record = create_record(
        second,
        [
            create_suggestion(
                expression="Staccare la spina"
            )
        ],
    )

    set_sources(
        service,
        [
            (first, first_record),
            (second, second_record),
        ],
    )

    memory = service.build_memory()

    assert memory.card_count == 1

    card = memory.cards[0]

    assert card.session_count == 2

    assert card.observation_count == 2

    assert (
        card.first_observed_at
        == first.started_at
    )

    assert (
        card.last_observed_at
        == second.started_at
    )


def test_multiple_meanings_preserved(
    service,
):
    session = create_session()

    record = create_record(
        session,
        [
            create_suggestion(
                expression="pianta",
                meaning_tr="Bitki",
            ),
            create_suggestion(
                expression="pianta",
                meaning_tr="Kat planı",
            ),
        ],
    )

    set_sources(
        service,
        [(session, record)],
    )

    memory = service.build_memory()

    assert memory.card_count == 1

    assert set(
        memory.cards[0].meanings_tr
    ) == {
        "Bitki",
        "Kat planı",
    }

    assert (
        memory.cards[0].observation_count
        == 2
    )


def test_analysis_version_preserved(
    service,
):
    session = create_session(
        version=3
    )

    record = create_record(
        session,
        [create_suggestion()],
    )

    set_sources(
        service,
        [(session, record)],
    )

    memory = service.build_memory()

    assert (
        memory.cards[0]
            .observations[0]
            .analysis_version
        == 3
    )

    service.analyses.get_analysis.assert_called_once_with(
        session.session_id,
        version=3,
    )


def test_missing_analysis(
    service,
):
    session = create_session()

    set_sources(
        service,
        [(session, None)],
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 0

    assert len(summary["warnings"]) == 1


def test_invalid_analysis_session(
    service,
):
    session = create_session()

    record = create_record(
        create_session(),
        [create_suggestion()],
    )

    set_sources(
        service,
        [(session, record)],
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 0

    assert len(summary["warnings"]) == 1


def test_unavailable_analysis(
    service,
):
    session = create_session()

    service.profiles.build_profile.return_value = (
        SimpleNamespace(
            sessions=[session],
            warnings=[],
        )
    )

    service.analyses.get_analysis.side_effect = (
        OSError("File unavailable")
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 0

    assert len(summary["warnings"]) == 1


def test_empty_expression_ignored(
    service,
):
    session = create_session()

    record = create_record(
        session,
        [
            create_suggestion(
                expression=" "
            )
        ],
    )

    set_sources(
        service,
        [(session, record)],
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 0

    assert len(summary["warnings"]) == 1


def test_examples_not_duplicated(
    service,
):
    first = create_session()

    second = create_session()

    set_sources(
        service,
        [
            (
                first,
                create_record(
                    first,
                    [create_suggestion()],
                ),
            ),
            (
                second,
                create_record(
                    second,
                    [create_suggestion()],
                ),
            ),
        ],
    )

    memory = service.build_memory()

    assert memory.cards[0].examples_it == [
        "Ho bisogno di staccare la spina."
    ]


def test_get_card(service):
    session = create_session()

    set_sources(
        service,
        [
            (
                session,
                create_record(
                    session,
                    [create_suggestion()],
                ),
            )
        ],
    )

    memory = service.build_memory()

    card_id = service.create_card_id(
        "staccare la spina"
    )

    card = memory.get_card(card_id)

    assert card is not None

    assert (
        card.expression
        == "staccare la spina"
    )

    assert memory.get_card("unknown") is None