import hashlib

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.vocabulary_memory import (
    VocabularyCard,
    VocabularyMemory,
)
from backend.models.vocabulary_review import (
    ReviewRating,
    VocabularyReviewEvent,
)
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


def create_card(expression):
    normalized = expression.casefold()

    return VocabularyCard(
        card_id=hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest(),
        expression=expression,
        normalized_expression=normalized,
    )


@pytest.fixture
def cards():
    return [
        create_card("staccare la spina"),
        create_card("mettere in pratica"),
        create_card("dare la carica"),
    ]


@pytest.fixture
def clock():
    return MagicMock(
        return_value=NOW
    )


@pytest.fixture
def service(tmp_path, cards, clock):
    memory = MagicMock()

    memory.build_memory.return_value = (
        VocabularyMemory(
            generated_at=NOW.isoformat(),
            cards=cards,
        )
    )

    return VocabularyReviewService(
        memory=memory,
        base_dir=tmp_path,
        clock=clock,
    )


@pytest.mark.parametrize(
    "rating,seconds",
    [
        ("again", 600),
        ("hard", 86400),
        ("good", 259200),
        ("easy", 604800),
    ],
)
def test_initial_intervals(
    service,
    rating,
    seconds,
):
    assert (
        service.calculate_interval(rating)
        == seconds
    )


def test_new_cards_summary(service):
    summary = service.get_summary()

    assert summary["total_cards"] == 3

    assert summary["new_cards"] == 3

    assert summary["due_cards"] == 0

    assert summary["total_reviews"] == 0


def test_new_cards_queue(service):
    queue = service.get_queue()

    assert len(queue) == 3

    assert all(
        item["is_new"]
        for item in queue
    )


def test_new_card_limit(service):
    queue = service.get_queue(
        new_limit=1
    )

    assert len(queue) == 1


def test_total_queue_limit(service):
    queue = service.get_queue(
        limit=2
    )

    assert len(queue) == 2


def test_no_new_cards(service):
    assert service.get_queue(
        new_limit=0
    ) == []


def test_submit_review(
    service,
    cards,
):
    state = service.submit_review(
        cards[0].card_id,
        "good",
    )

    assert state.review_count == 1

    assert state.interval_seconds == (
        3 * 86400
    )

    assert state.due_at == (
        NOW + timedelta(days=3)
    )


def test_review_persisted(
    service,
    cards,
):
    card_id = cards[0].card_id

    state = service.submit_review(
        card_id,
        "easy",
    )

    fresh_service = VocabularyReviewService(
        memory=service.memory,
        base_dir=service.base_dir,
        clock=service.clock,
    )

    loaded = fresh_service.get_state(
        card_id
    )

    assert loaded == state


def test_review_not_due(
    service,
    cards,
):
    card_id = cards[0].card_id

    service.submit_review(
        card_id,
        "good",
    )

    with pytest.raises(
        ValueError,
        match="not due",
    ):
        service.submit_review(
            card_id,
            "good",
        )


def test_future_card_excluded(
    service,
    cards,
):
    service.submit_review(
        cards[0].card_id,
        "good",
    )

    queue = service.get_queue()

    assert len(queue) == 2

    assert all(
        item["card"].card_id != cards[0].card_id
        for item in queue
    )


def test_again_reschedules_card(
    service,
    cards,
):
    state = service.submit_review(
        cards[0].card_id,
        "again",
    )

    assert state.due_at == (
        NOW + timedelta(minutes=10)
    )

    assert state.lapse_count == 1


def test_due_card_returns(
    service,
    cards,
    clock,
):
    service.submit_review(
        cards[0].card_id,
        "again",
    )

    clock.return_value = (
        NOW + timedelta(minutes=10)
    )

    queue = service.get_queue()

    assert (
        queue[0]["card"].card_id
        == cards[0].card_id
    )

    assert queue[0]["is_new"] is False


def test_due_cards_have_priority(
    service,
    cards,
    clock,
):
    service.submit_review(
        cards[2].card_id,
        "again",
    )

    clock.return_value = (
        NOW + timedelta(minutes=10)
    )

    queue = service.get_queue(
        limit=1
    )

    assert (
        queue[0]["card"].card_id
        == cards[2].card_id
    )


def test_successful_review_extends_interval(
    service,
    cards,
    clock,
):
    card_id = cards[0].card_id

    first = service.submit_review(
        card_id,
        "good",
    )

    clock.return_value = first.due_at

    second = service.submit_review(
        card_id,
        "good",
    )

    assert second.review_count == 2

    assert second.interval_seconds == (
        6 * 86400
    )


def test_relearning_after_again(
    service,
    cards,
    clock,
):
    card_id = cards[0].card_id

    first = service.submit_review(
        card_id,
        "again",
    )

    clock.return_value = first.due_at

    second = service.submit_review(
        card_id,
        "good",
    )

    assert second.interval_seconds == 86400

    assert second.review_count == 2

    assert second.lapse_count == 1


def test_review_history_kept(
    service,
    cards,
    clock,
):
    card_id = cards[0].card_id

    first = service.submit_review(
        card_id,
        "hard",
    )

    clock.return_value = first.due_at

    second = service.submit_review(
        card_id,
        "easy",
    )

    assert [
        review.rating
        for review in second.reviews
    ] == [
        ReviewRating.HARD,
        ReviewRating.EASY,
    ]


def test_maximum_interval(service):
    previous = VocabularyReviewEvent(
        review_id=str(uuid4()),
        rating="easy",
        reviewed_at=NOW,
        due_at=(
            NOW + timedelta(days=150)
        ),
        interval_seconds=150 * 86400,
    )

    interval = service.calculate_interval(
        "easy",
        previous=previous,
    )

    assert interval == 180 * 86400


def test_duplicate_review_id(
    service,
    cards,
):
    card_id = cards[0].card_id

    review_id = str(uuid4())

    first = service.submit_review(
        card_id,
        "good",
        review_id=review_id,
    )

    second = service.submit_review(
        card_id,
        "good",
        review_id=review_id,
    )

    assert first == second

    assert second.review_count == 1


def test_conflicting_review_id(
    service,
    cards,
):
    card_id = cards[0].card_id

    review_id = str(uuid4())

    service.submit_review(
        card_id,
        "good",
        review_id=review_id,
    )

    with pytest.raises(
        ValueError,
        match="Conflicting",
    ):
        service.submit_review(
            card_id,
            "easy",
            review_id=review_id,
        )


def test_unknown_card(service):
    unknown = "a" * 64

    with pytest.raises(
        ValueError,
        match="not found",
    ):
        service.submit_review(
            unknown,
            "good",
        )


def test_invalid_card_id(service):
    with pytest.raises(ValueError):
        service.get_state(
            "../invalid"
        )


def test_invalid_rating(
    service,
    cards,
):
    with pytest.raises(ValueError):
        service.submit_review(
            cards[0].card_id,
            "unknown",
        )


@pytest.mark.parametrize(
    "limit",
    [0, -1, 101, True, 1.5],
)
def test_invalid_queue_limit(
    service,
    limit,
):
    with pytest.raises(ValueError):
        service.get_queue(
            limit=limit
        )


def test_progress_summary(
    service,
    cards,
    clock,
):
    service.submit_review(
        cards[0].card_id,
        "again",
    )

    service.submit_review(
        cards[1].card_id,
        "good",
    )

    clock.return_value = (
        NOW + timedelta(minutes=10)
    )

    summary = service.get_summary()

    assert summary["total_cards"] == 3

    assert summary["new_cards"] == 1

    assert summary["due_cards"] == 1

    assert summary["scheduled_cards"] == 1

    assert summary["studied_cards"] == 2

    assert summary["available_cards"] == 2

    assert summary["total_reviews"] == 2

    assert summary["total_lapses"] == 1