import re

from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4

from ..models.vocabulary_review import (
    ReviewRating,
    VocabularyReviewEvent,
    VocabularyStudyState,
)
from .vocabulary_memory import vocabulary_memory


BASE_DIR = Path(__file__).resolve().parents[2]


class VocabularyReviewService:
    MINUTE = 60

    DAY = 86400

    MAX_INTERVAL = 180 * DAY

    DEFAULT_QUEUE_LIMIT = 20

    DEFAULT_NEW_LIMIT = 10

    def __init__(
        self,
        memory=None,
        base_dir=None,
        clock=None,
    ):
        self.memory = (
            memory
            if memory is not None
            else vocabulary_memory
        )

        self.base_dir = Path(
            base_dir
            if base_dir is not None
            else BASE_DIR / "data" / "vocabulary_reviews"
        )

        self.clock = (
            clock
            if clock is not None
            else lambda: datetime.now(timezone.utc)
        )

        self.lock = RLock()

    def now(self):
        value = self.clock()

        if value.utcoffset() is None:
            raise ValueError(
                "Review clock must include timezone"
            )

        return value.astimezone(
            timezone.utc
        )

    def get_path(self, card_id):
        if (
            not isinstance(card_id, str)
            or re.fullmatch(
                r"[a-f0-9]{64}",
                card_id,
            ) is None
        ):
            raise ValueError(
                "Invalid vocabulary card ID"
            )

        return (
            self.base_dir
            / f"{card_id}.json"
        )

    def get_state(self, card_id):
        path = self.get_path(card_id)

        if not path.exists():
            return None

        state = (
            VocabularyStudyState.model_validate_json(
                path.read_text(
                    encoding="utf-8"
                )
            )
        )

        if state.card_id != card_id:
            raise ValueError(
                "Stored vocabulary card mismatch"
            )

        return state

    def save_state(self, state):
        path = self.get_path(
            state.card_id
        )

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = path.with_suffix(
            f".{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                state.model_dump_json(indent=2),
                encoding="utf-8",
            )

            temporary_path.replace(path)

        finally:
            temporary_path.unlink(
                missing_ok=True
            )

        return state

    def calculate_interval(
        self,
        rating,
        previous=None,
    ):
        rating = ReviewRating(rating)

        if rating == ReviewRating.AGAIN:
            return 10 * self.MINUTE

        if previous is None:
            intervals = {
                ReviewRating.HARD: self.DAY,
                ReviewRating.GOOD: 3 * self.DAY,
                ReviewRating.EASY: 7 * self.DAY,
            }

            return intervals[rating]

        if previous.rating == ReviewRating.AGAIN:
            intervals = {
                ReviewRating.HARD: 12 * 60 * self.MINUTE,
                ReviewRating.GOOD: self.DAY,
                ReviewRating.EASY: 3 * self.DAY,
            }

            return intervals[rating]

        previous_interval = (
            previous.interval_seconds
        )

        if rating == ReviewRating.HARD:
            interval = max(
                self.DAY,
                round(previous_interval * 1.2),
            )

        elif rating == ReviewRating.GOOD:
            interval = max(
                3 * self.DAY,
                previous_interval * 2,
            )

        else:
            interval = max(
                7 * self.DAY,
                round(previous_interval * 2.5),
            )

        return min(
            interval,
            self.MAX_INTERVAL,
        )

    def is_due(self, state, now=None):
        if now is None:
            now = self.now()

        return (
            state is None
            or state.due_at is None
            or state.due_at <= now
        )

    def submit_review(
        self,
        card_id,
        rating,
        review_id=None,
    ):
        rating = ReviewRating(rating)

        if review_id is None:
            review_id = str(uuid4())

        if str(UUID(review_id)) != review_id:
            raise ValueError(
                "Invalid review ID"
            )

        with self.lock:
            state = self.get_state(
                card_id
            )

            if state is not None:
                existing = next(
                    (
                        item
                        for item in state.reviews
                        if item.review_id == review_id
                    ),
                    None,
                )

                if existing is not None:
                    if existing.rating != rating:
                        raise ValueError(
                            "Conflicting review rating"
                        )

                    return state

            memory = self.memory.build_memory()

            card = memory.get_card(card_id)

            if card is None:
                raise ValueError(
                    "Vocabulary card not found"
                )

            now = self.now()

            if not self.is_due(state, now):
                raise ValueError(
                    "Vocabulary card is not due"
                )

            if state is None:
                state = VocabularyStudyState(
                    card_id=card.card_id,
                    expression=card.expression,
                    meanings_tr=card.meanings_tr,
                )

            interval = self.calculate_interval(
                rating,
                previous=state.latest_review,
            )

            review = VocabularyReviewEvent(
                review_id=review_id,
                rating=rating,
                reviewed_at=now,
                due_at=(
                    now
                    + timedelta(seconds=interval)
                ),
                interval_seconds=interval,
            )

            state.expression = card.expression

            state.meanings_tr = card.meanings_tr

            state.reviews.append(review)

            return self.save_state(
                state
            )

    def get_queue(
        self,
        limit=DEFAULT_QUEUE_LIMIT,
        new_limit=DEFAULT_NEW_LIMIT,
        memory=None,
    ):
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 100
        ):
            raise ValueError(
                "Invalid vocabulary queue limit"
            )

        if (
            isinstance(new_limit, bool)
            or not isinstance(new_limit, int)
            or not 0 <= new_limit <= 100
        ):
            raise ValueError(
                "Invalid new vocabulary limit"
            )

        if memory is None:
            memory = self.memory.build_memory()

        now = self.now()

        due_cards = []

        new_cards = []

        for card in memory.cards:
            state = self.get_state(
                card.card_id
            )

            if (
                state is None
                or state.latest_review is None
            ):
                new_cards.append(
                    (card, state)
                )

            elif self.is_due(state, now):
                due_cards.append(
                    (card, state)
                )

        due_cards.sort(
            key=lambda item: (
                item[1].due_at,
                item[0].normalized_expression,
            )
        )

        queue = (
            due_cards
            + new_cards[:new_limit]
        )[:limit]

        return [
            {
                "card": card,
                "state": state,
                "is_new": (
                    state is None
                    or state.latest_review is None
                ),
            }
            for card, state in queue
        ]

    def get_summary(self, memory=None):
        if memory is None:
            memory = self.memory.build_memory()

        now = self.now()

        new_cards = 0

        due_cards = 0

        scheduled_cards = 0

        total_reviews = 0

        total_lapses = 0

        for card in memory.cards:
            state = self.get_state(
                card.card_id
            )

            if (
                state is None
                or state.latest_review is None
            ):
                new_cards += 1
                continue

            total_reviews += state.review_count

            total_lapses += state.lapse_count

            if self.is_due(state, now):
                due_cards += 1

            else:
                scheduled_cards += 1

        return {
            "total_cards": memory.card_count,
            "new_cards": new_cards,
            "due_cards": due_cards,
            "scheduled_cards": scheduled_cards,
            "studied_cards": (
                due_cards + scheduled_cards
            ),
            "available_cards": (
                new_cards + due_cards
            ),
            "total_reviews": total_reviews,
            "total_lapses": total_lapses,
            "warnings": memory.warnings,
        }


vocabulary_review = VocabularyReviewService()