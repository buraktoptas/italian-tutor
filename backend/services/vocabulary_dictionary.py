import json

from pathlib import Path
from threading import RLock
from uuid import uuid4

from ..models.vocabulary_memory import VocabularyCard


class VocabularyDictionary:
    EDITABLE_FIELDS = {
        "manual_meanings_tr",
        "manual_examples_it",
        "notes",
        "favorite",
        "archived",
    }

    def __init__(self, path):
        self.path = Path(path)
        self.lock = RLock()

    def load(self):
        if not self.path.exists():
            return {}

        data = json.loads(
            self.path.read_text(
                encoding="utf-8"
            )
        )

        if data.get("version") != "1.0":
            raise ValueError(
                "Unsupported vocabulary dictionary version"
            )

        cards = {}

        for item in data["cards"]:
            card = VocabularyCard.model_validate(
                item
            )

            if card.card_id in cards:
                raise ValueError(
                    "Duplicate vocabulary card ID"
                )

            cards[card.card_id] = card

        return cards

    def save(self, cards):
        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        data = {
            "version": "1.0",
            "cards": [
                card.model_dump(mode="json")
                for card in sorted(
                    cards.values(),
                    key=lambda card: card.card_id,
                )
            ],
        }

        temporary_path = self.path.with_name(
            f".{self.path.name}.{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                json.dumps(
                    data,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(
                self.path
            )

        finally:
            temporary_path.unlink(
                missing_ok=True
            )

    @staticmethod
    def observation_key(observation, normalize):
        return (
            observation.session_id,
            normalize(
                observation.suggestion.meaning_tr
            ),
        )

    def merge_card(
        self,
        existing,
        incoming,
        normalize,
    ):
        observations = {
            self.observation_key(
                item,
                normalize,
            ): item

            for item in existing.observations
        }

        for item in incoming.observations:
            key = self.observation_key(
                item,
                normalize,
            )

            previous = observations.get(key)

            if (
                previous is None
                or item.analysis_version
                > previous.analysis_version
            ):
                observations[key] = item

        existing.observations = sorted(
            observations.values(),
            key=lambda item: (
                item.observed_at,
                item.session_id,
                item.analysis_version,
            ),
            reverse=True,
        )

        return existing

    def sync(self, incoming_cards, normalize):
        with self.lock:
            cards = self.load()

            before = {
                card_id: card.model_dump(
                    mode="json"
                )
                for card_id, card in cards.items()
            }

            for incoming in incoming_cards:
                existing = cards.get(
                    incoming.card_id
                )

                if existing is None:
                    cards[incoming.card_id] = (
                        incoming.model_copy(
                            deep=True
                        )
                    )

                else:
                    cards[incoming.card_id] = (
                        self.merge_card(
                            existing,
                            incoming,
                            normalize,
                        )
                    )

            after = {
                card_id: card.model_dump(
                    mode="json"
                )
                for card_id, card in cards.items()
            }

            if before != after:
                self.save(cards)

            return list(cards.values())

    def add(self, card):
        with self.lock:
            cards = self.load()

            if card.card_id in cards:
                raise ValueError(
                    "Vocabulary card already exists"
                )

            if not card.meanings_tr:
                raise ValueError(
                    "Vocabulary card requires a meaning"
                )

            cards[card.card_id] = card

            self.save(cards)

            return card

    def update(self, card_id, changes):
        if not set(changes).issubset(
            self.EDITABLE_FIELDS
        ):
            raise ValueError(
                "Unsupported vocabulary card field"
            )

        with self.lock:
            cards = self.load()

            existing = cards.get(card_id)

            if existing is None:
                raise ValueError(
                    "Vocabulary card not found"
                )

            updated = VocabularyCard.model_validate({
                **existing.model_dump(),
                **changes,
            })

            if not updated.meanings_tr:
                raise ValueError(
                    "Vocabulary card requires a meaning"
                )

            if updated != existing:
                cards[card_id] = updated

                self.save(cards)

            return updated