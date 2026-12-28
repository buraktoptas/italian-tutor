import hashlib
import unicodedata

from datetime import datetime, timezone

from ..models.vocabulary_memory import (
    VocabularyCard,
    VocabularyMemory,
    VocabularyObservation,
)
from .analysis_storage import analysis_storage
from .learner_profile import learner_profile


class VocabularyMemoryService:
    def __init__(
        self,
        analyses=None,
        profiles=None,
    ):
        self.analyses = (
            analyses
            if analyses is not None
            else analysis_storage
        )

        self.profiles = (
            profiles
            if profiles is not None
            else learner_profile
        )

    @staticmethod
    def normalize_expression(expression):
        expression = unicodedata.normalize(
            "NFC",
            expression,
        )

        expression = expression.replace(
            "\u2019",
            "'",
        )

        return " ".join(
            expression.split()
        ).casefold()

    def create_card_id(self, expression):
        normalized = (
            self.normalize_expression(
                expression
            )
        )

        return hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

    def extract_observations(
        self,
        record,
        session,
        warnings,
    ):
        observations = []

        seen = set()

        for suggestion in (
            record.result.vocabulary_suggestions
        ):
            expression = self.normalize_expression(
                suggestion.expression
            )

            meaning = self.normalize_expression(
                suggestion.meaning_tr
            )

            if not expression or not meaning:
                warnings.append(
                    f"Empty vocabulary suggestion: "
                    f"{session.session_id}"
                )

                continue

            key = (
                expression,
                meaning,
            )

            if key in seen:
                continue

            seen.add(key)

            observations.append(
                VocabularyObservation(
                    session_id=session.session_id,
                    analysis_version=(
                        session.analysis_version
                    ),
                    observed_at=session.started_at,
                    suggestion=suggestion,
                )
            )

        return observations

    def build_memory(self, profile=None):
        if profile is None:
            profile = self.profiles.build_profile()

        warnings = list(profile.warnings)

        cards = {}

        seen = set()

        for session in profile.sessions:
            try:
                record = self.analyses.get_analysis(
                    session.session_id,
                    version=session.analysis_version,
                )

            except (OSError, ValueError):
                warnings.append(
                    f"Vocabulary source unavailable: "
                    f"{session.session_id}"
                )

                continue

            if (
                record is None
                or record.session_id
                != session.session_id
            ):
                warnings.append(
                    f"Invalid vocabulary source: "
                    f"{session.session_id}"
                )

                continue

            observations = self.extract_observations(
                record,
                session,
                warnings,
            )

            for observation in observations:
                suggestion = observation.suggestion

                normalized = (
                    self.normalize_expression(
                        suggestion.expression
                    )
                )

                meaning = (
                    self.normalize_expression(
                        suggestion.meaning_tr
                    )
                )

                observation_key = (
                    observation.session_id,
                    normalized,
                    meaning,
                )

                if observation_key in seen:
                    continue

                seen.add(observation_key)

                card_id = self.create_card_id(
                    normalized
                )

                if card_id not in cards:
                    cards[card_id] = VocabularyCard(
                        card_id=card_id,
                        expression=(
                            suggestion.expression.strip()
                        ),
                        normalized_expression=normalized,
                    )

                cards[card_id].observations.append(
                    observation
                )

        for card in cards.values():
            card.observations.sort(
                key=lambda observation: (
                    observation.observed_at,
                    observation.session_id,
                    observation.analysis_version,
                ),
                reverse=True,
            )

            card.expression = (
                card.observations[0]
                    .suggestion.expression.strip()
            )

        return VocabularyMemory(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            cards=sorted(
                cards.values(),
                key=lambda card: (
                    -card.session_count,
                    card.normalized_expression,
                ),
            ),
            warnings=list(
                dict.fromkeys(warnings)
            ),
        )

    def get_summary(self, memory=None):
        if memory is None:
            memory = self.build_memory()

        return {
            "total_cards": memory.card_count,
            "total_observations": (
                memory.observation_count
            ),
            "source_sessions": (
                memory.source_session_count
            ),
            "cards": [
                {
                    "card_id": card.card_id,
                    "expression": card.expression,
                    "meanings_tr": card.meanings_tr,
                    "examples_it": card.examples_it,
                    "related_expressions": (
                        card.related_expressions
                    ),
                    "observation_count": (
                        card.observation_count
                    ),
                    "session_count": (
                        card.session_count
                    ),
                    "first_observed_at": (
                        card.first_observed_at
                    ),
                    "last_observed_at": (
                        card.last_observed_at
                    ),
                }
                for card in memory.cards
            ],
            "warnings": memory.warnings,
        }


vocabulary_memory = VocabularyMemoryService()